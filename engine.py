"""Deterministic reasoning: resolve supersession, evaluate rules, pick minimal evidence."""
from __future__ import annotations
from itertools import product
from typing import Any

OPS = {
    ">=": lambda a, b: a >= b, ">": lambda a, b: a > b,
    "<=": lambda a, b: a <= b, "<": lambda a, b: a < b,
    "==": lambda a, b: a == b, "!=": lambda a, b: a != b,
}


def _norm(s: Any) -> str:
    return str(s or "").strip().lower()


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


def _resolve(cands: list[dict], key_fn):
    """Pick winning candidate(s). Returns (winners, conflict_docs)."""
    if not cands:
        return [], []
    ranked = sorted(cands, key=key_fn, reverse=True)
    top_key = key_fn(ranked[0])
    top = [c for c in ranked if key_fn(c) == top_key]
    values = []
    for c in top:
        if not any(_same_value(c["value"], v["value"]) for v in values):
            values.append(c)
    if len(values) > 1:
        return [], top  # equal authority, different values
    return [top[0]], []


def decide(extraction: dict, doc_ids: list[str]) -> dict:
    docs = extraction.get("documents", [])
    drive = extraction.get("question_drive")
    student = extraction.get("question_student")
    live = _live_ids(docs)
    docs = [d for d in docs if d["id"] in live or d.get("kind") == "policy"]

    # ---- policy rules: final only, per (field, op) the newest final wins
    policies = [d for d in docs if d.get("kind") == "policy"
                and d.get("status") == "final" and d["id"] in live
                and _matches(d.get("drive"), drive)]
    rule_cands = []
    for p in policies:
        for r in p.get("rules") or []:
            rule_cands.append({"doc": p["id"], "date": p.get("date") or "", **r})
    rules, rule_conflicts = [], []
    for field in {r["field"] for r in rule_cands}:
        group = [r for r in rule_cands if r["field"] == field]
        # same field with different (op,value) from different finals: newest wins
        newest = max((r["date"] for r in group), default="")
        group = [r for r in group if r["date"] == newest]
        rules.extend(group)

    # ---- student facts: official records and corrections only
    fact_cands: dict[str, list[dict]] = {}
    for d in docs:
        if d.get("kind") not in ("record", "correction"):
            continue
        if d.get("status") not in ("official", "final"):
            continue
        if d["id"] not in live:
            continue
        if not _matches(d.get("student"), student):
            continue
        for f in d.get("facts") or []:
            fact_cands.setdefault(f["field"], []).append(
                {"doc": d["id"], "value": f["value"], "date": d.get("date") or "",
                 "corr": d.get("kind") == "correction"})

    def key(c):
        return (c["date"], c["corr"])

    resolved: dict[str, Any] = {}
    conflicts: dict[str, list[dict]] = {}
    for field, cands in fact_cands.items():
        w, c = _resolve(cands, key)
        if w:
            resolved[field] = w[0]
        elif c:
            conflicts[field] = c

    # ---- evaluate
    fails, unknowns, passes = [], [], []
    for r in rules:
        field = r["field"]
        if field in conflicts:
            unknowns.append((r, "conflict", conflicts[field]))
        elif field not in resolved:
            unknowns.append((r, "missing", []))
        else:
            ok = _compare(resolved[field]["value"], r["op"], r["value"])
            if ok is None:
                unknowns.append((r, "missing", []))
            elif ok:
                passes.append((r, resolved[field]))
            else:
                fails.append((r, resolved[field]))

    if fails:
        r, f = min(fails, key=lambda x: len({x[0]["doc"], x[1]["doc"]}))
        return {"decision": "ineligible", "evidence": _uniq([r["doc"], f["doc"]])}

    if unknowns:
        ev = [policies[0]["id"]] if policies else []
        for _, kind, cs in unknowns:
            if kind == "conflict":
                ev += [c["doc"] for c in cs]
        if not ev:
            ev = [d["id"] for d in docs[:1]] or doc_ids[:1]
        return {"decision": "insufficient_info", "evidence": _uniq(ev)[:5]}

    if not rules:
        return {"decision": "insufficient_info", "evidence": _uniq(doc_ids[:1])}

    ev = []
    for r, f in passes:
        ev += [r["doc"], f["doc"]]
    return {"decision": "eligible", "evidence": _uniq(ev)[:5]}


def _uniq(xs):
    seen, out = set(), []
    for x in xs:
        if x not in seen:
            seen.add(x)
            out.append(x)
    return out
