"""Deterministic reasoning: resolve supersession, evaluate rules, pick minimal evidence."""
from __future__ import annotations
from typing import Any

OPS = {
    ">=": lambda a, b: a >= b, ">": lambda a, b: a > b,
    "<=": lambda a, b: a <= b, "<": lambda a, b: a < b,
    "==": lambda a, b: a == b, "!=": lambda a, b: a != b,
}


def _norm(s: Any) -> str:
    return str(s if s is not None else "").strip().lower()


def _num(v: Any):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def _compare(actual: Any, op: str, expected: Any) -> bool | None:
    if op == "in":
        opts = expected if isinstance(expected, list) else [expected]
        return _norm(actual) in {_norm(o) for o in opts}
    if op == "not_in":
        opts = expected if isinstance(expected, list) else [expected]
        return _norm(actual) not in {_norm(o) for o in opts}
    fn = OPS.get(op)
    if fn is None:
        return None
    a, b = _num(actual), _num(expected)
    if a is not None and b is not None:
        return fn(a, b)
    if isinstance(actual, bool) or isinstance(expected, bool):
        return fn(_norm(actual), _norm(expected))
    if op in ("==", "!="):
        return fn(_norm(actual), _norm(expected))
    return None


def _same_value(a: Any, b: Any) -> bool:
    na, nb = _num(a), _num(b)
    if na is not None and nb is not None:
        return na == nb
    return _norm(a) == _norm(b)


def _matches(doc_val: Any, target: Any) -> bool:
    """Null on either side counts as a match; otherwise names must overlap."""
    if not _norm(doc_val) or not _norm(target):
        return True
    a, b = _norm(doc_val), _norm(target)
    return a == b or a in b or b in a


def _live_ids(docs: list[dict]) -> set[str]:
    """Ids not explicitly superseded by another document."""
    dead = set()
    for d in docs:
        for s in d.get("supersedes") or []:
            dead.add(s)
    return {d["id"] for d in docs} - dead


def _rank(c: dict):
    # A correction outranks plain records. Among corrections the newer date wins.
    # Plain official records are all equal authority, so dates do not break ties.
    return (c["corr"], c["date"] if c["corr"] else "")


def _resolve(cands: list[dict]):
    """Returns (winners, conflicting_representatives)."""
    ranked = sorted(cands, key=_rank, reverse=True)
    top_key = _rank(ranked[0])
    top = [c for c in ranked if _rank(c) == top_key]
    reps = []
    for c in top:
        if not any(_same_value(c["value"], r["value"]) for r in reps):
            reps.append(c)
    if len(reps) == 1:
        return reps, []
    return [], reps


def _uniq(xs):
    seen, out = set(), []
    for x in xs:
        if x not in seen:
            seen.add(x)
            out.append(x)
    return out


def decide(extraction: dict, doc_ids: list[str]) -> dict:
    docs = [d for d in extraction.get("documents", [])
            if isinstance(d, dict) and d.get("id") in doc_ids]
    drive = extraction.get("question_drive")
    student = extraction.get("question_student")
    live = _live_ids(docs)

    # ---- policies: finals (or official notices) decide; a draft never decides
    policies = [d for d in docs if d.get("kind") == "policy" and _matches(d.get("drive"), drive)]
    finals = [d for d in policies if d.get("status") in ("final", "official") and d["id"] in live]
    drafts = [d for d in policies if d.get("status") == "draft"]

    if not finals:
        if drafts:
            latest = max(drafts, key=lambda d: d.get("date") or "")
            return {"decision": "insufficient_info", "evidence": [latest["id"]]}
        return {"decision": "insufficient_info", "evidence": doc_ids[:1]}

    # A notice that amends a policy overrides only the clauses it restates
    overridden: dict[str, set] = {}
    for p in finals:
        for target in p.get("amends") or []:
            overridden.setdefault(target, set()).update(
                r.get("field") for r in p.get("rules") or [])

    rule_cands = []
    for p in finals:
        for r in p.get("rules") or []:
            if not r.get("field") or "op" not in r or "value" not in r:
                continue
            if r["field"] in overridden.get(p["id"], set()):
                continue
            rule_cands.append({"doc": p["id"], "date": p.get("date") or "", **r})
    rules = []
    for field in sorted({r["field"] for r in rule_cands}):
        group = [r for r in rule_cands if r["field"] == field]
        newest = max(r["date"] for r in group)
        rules.extend(r for r in group if r["date"] == newest)

    if not rules:
        return {"decision": "insufficient_info", "evidence": [finals[0]["id"]]}

    # ---- student facts: official records and corrections only
    fact_cands: dict[str, list[dict]] = {}
    pending: dict[str, list[str]] = {}
    for d in docs:
        if d["id"] not in live or not _matches(d.get("student"), student):
            continue
        if d.get("kind") != "message" and d.get("status") != "unofficial":
            for f in d.get("pending_fields") or []:
                pending.setdefault(f, []).append(d["id"])
        if d.get("kind") not in ("record", "correction") or d.get("status") not in ("official", "final"):
            continue
        for f in d.get("facts") or []:
            if "field" in f and "value" in f:
                fact_cands.setdefault(f["field"], []).append(
                    {"doc": d["id"], "value": f["value"], "date": d.get("date") or "",
                     "corr": d.get("kind") == "correction"})

    resolved: dict[str, dict] = {}
    conflicts: dict[str, list[dict]] = {}
    for field, cands in fact_cands.items():
        winners, conf = _resolve(cands)
        if winners:
            resolved[field] = winners[0]
        else:
            conflicts[field] = conf

    # ---- evaluate each rule
    fails, unknowns, passes = [], [], []
    for r in rules:
        field = r["field"]
        if field in resolved:
            ok = _compare(resolved[field]["value"], r["op"], r["value"])
            if ok is None:
                unknowns.append((r, "missing", []))
            elif ok:
                passes.append((r, resolved[field]))
            else:
                fails.append((r, resolved[field]))
        elif field in conflicts:
            cs = conflicts[field]
            outs = [_compare(c["value"], r["op"], r["value"]) for c in cs]
            if None in outs:
                unknowns.append((r, "missing", []))
            elif all(outs):            # conflicting records that agree: requirement met
                passes.append((r, cs[0]))
            elif not any(outs):        # conflicting records that agree: requirement failed
                fails.append((r, cs[0]))
            else:
                unknowns.append((r, "conflict", cs))
        else:
            unknowns.append((r, "missing", []))

    if fails:
        r, f = min(fails, key=lambda x: len({x[0]["doc"], x[1]["doc"]}))
        return {"decision": "ineligible", "evidence": _uniq([r["doc"], f["doc"]])}

    if unknowns:
        # One reason is enough. Prefer a conflict (policy plus both records).
        conflict_u = [u for u in unknowns if u[1] == "conflict"]
        if conflict_u:
            r, _, cs = min(conflict_u, key=lambda u: len(u[2]))
            ev = [r["doc"]] + [c["doc"] for c in cs]
        else:
            with_pending = [u for u in unknowns if pending.get(u[0]["field"])]
            r = (with_pending or unknowns)[0][0]
            ev = [r["doc"]] + pending.get(r["field"], [])[:1]
        return {"decision": "insufficient_info", "evidence": _uniq(ev)[:5]}

    ev = []
    for r, f in passes:
        ev += [r["doc"], f["doc"]]
    return {"decision": "eligible", "evidence": _uniq(ev)[:5]}