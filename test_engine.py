import sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).parent.parent))
from engine import decide

IDS = ["D1", "D2", "D3", "D4", "D5", "D6", "D7"]


def policy():
    return {"id": "D1", "kind": "policy", "status": "final", "drive": "Nexa", "date": "2025-08-01",
            "supersedes": ["D2"],
            "rules": [{"field": "cgpa", "op": ">=", "value": 7.0},
                      {"field": "active_backlogs", "op": "==", "value": 0}]}


def draft():
    return {"id": "D2", "kind": "policy", "status": "draft", "drive": "Nexa", "date": "2025-07-01",
            "rules": [{"field": "cgpa", "op": ">=", "value": 7.5}]}


def rec(i, field, value, **kw):
    d = {"id": i, "kind": "record", "status": "official", "student": "Asha", "date": "2025-06-01",
         "facts": [{"field": field, "value": value}]}
    d.update(kw)
    return d


def ex(*docs):
    return {"question_drive": "Nexa", "question_student": "Asha", "documents": list(docs)}


def base():
    return ex(policy(), draft(), rec("D3", "cgpa", 7.2),
              {"id": "D4", "kind": "message", "status": "unofficial", "student": "Asha",
               "facts": [{"field": "cgpa", "value": 8.0}]},
              rec("D5", "active_backlogs", 0))


def test_demo_eligible():
    r = decide(base(), IDS)
    assert r["decision"] == "eligible" and set(r["evidence"]) == {"D1", "D3", "D5"}


def test_correction_flips_to_ineligible():
    e = base()
    e["documents"].append({"id": "D6", "kind": "correction", "status": "official", "student": "Asha",
                           "date": "2025-09-01", "supersedes": ["D3"],
                           "facts": [{"field": "cgpa", "value": 6.8}]})
    r = decide(e, IDS)
    assert r["decision"] == "ineligible" and set(r["evidence"]) == {"D1", "D6"}


def test_missing_fact_is_insufficient_policy_only():
    e = ex(policy(), rec("D3", "cgpa", 7.2))
    r = decide(e, IDS)
    assert r["decision"] == "insufficient_info" and r["evidence"] == ["D1"]


def test_pending_notice_is_cited_with_policy():
    e = ex(policy(), rec("D3", "cgpa", 7.2),
           {"id": "D4", "kind": "record", "status": "official", "student": "Asha",
            "pending_fields": ["active_backlogs"]})
    r = decide(e, IDS)
    assert r["decision"] == "insufficient_info" and set(r["evidence"]) == {"D1", "D4"}


def test_disqualifier_beats_missing():
    r = decide(ex(policy(), rec("D3", "cgpa", 6.5)), IDS)
    assert r["decision"] == "ineligible" and set(r["evidence"]) == {"D1", "D3"}


def test_equal_authority_conflict_cites_policy_and_both():
    e = ex(policy(), rec("D3", "cgpa", 7.2), rec("D4", "cgpa", 6.5), rec("D5", "active_backlogs", 0))
    r = decide(e, IDS)
    assert r["decision"] == "insufficient_info" and set(r["evidence"]) == {"D1", "D3", "D4"}


def test_conflict_with_different_dates_is_still_a_conflict():
    e = ex(policy(), rec("D3", "cgpa", 7.2, date="2025-05-01"), rec("D4", "cgpa", 6.5, date="2025-09-01"),
           rec("D5", "active_backlogs", 0))
    assert decide(e, IDS)["decision"] == "insufficient_info"


def test_conflict_that_agrees_pass_is_eligible():
    e = ex(policy(), rec("D3", "cgpa", 7.2), rec("D4", "cgpa", 7.4), rec("D5", "active_backlogs", 0))
    r = decide(e, IDS)
    assert r["decision"] == "eligible" and len(r["evidence"]) == 3
    assert "D1" in r["evidence"] and "D5" in r["evidence"]
    assert ("D3" in r["evidence"]) != ("D4" in r["evidence"])   # either record, not both


def test_conflict_that_agrees_fail_is_ineligible():
    e = ex(policy(), rec("D3", "cgpa", 6.2), rec("D4", "cgpa", 6.5))
    r = decide(e, IDS)
    assert r["decision"] == "ineligible" and len(r["evidence"]) == 2 and "D1" in r["evidence"]


def test_draft_only_is_insufficient_and_cites_draft():
    e = ex(draft(), rec("D3", "cgpa", 7.2), rec("D5", "active_backlogs", 0))
    r = decide(e, IDS)
    assert r["decision"] == "insufficient_info" and r["evidence"] == ["D2"]


def notice():
    return {"id": "D6", "kind": "policy", "status": "final", "drive": "Nexa", "date": "2025-10-01",
            "amends": ["D1"], "rules": [{"field": "cgpa", "op": ">=", "value": 6.5}]}


def test_amendment_cited_when_it_decides():
    e = ex(policy(), notice(), rec("D3", "cgpa", 6.8), rec("D5", "active_backlogs", 0))
    r = decide(e, IDS)
    assert r["decision"] == "eligible" and set(r["evidence"]) == {"D1", "D6", "D3", "D5"}


def test_amendment_not_cited_when_it_does_not_decide():
    e = ex(policy(), notice(), rec("D3", "cgpa", 8.0), rec("D5", "active_backlogs", 2))
    r = decide(e, IDS)
    assert r["decision"] == "ineligible" and set(r["evidence"]) == {"D1", "D5"}


def test_one_reason_is_enough_when_several_gaps():
    e = ex(policy(), rec("D3", "cgpa", 7.2), rec("D4", "cgpa", 6.5))   # conflict + missing backlogs
    r = decide(e, IDS)
    assert r["decision"] == "insufficient_info" and set(r["evidence"]) == {"D1", "D3", "D4"}


def test_unofficial_claim_ignored():
    e = ex(policy(), rec("D3", "cgpa", 6.9),
           {"id": "D4", "kind": "message", "status": "unofficial", "student": "Asha",
            "facts": [{"field": "cgpa", "value": 7.4}]})
    r = decide(e, IDS)
    assert r["decision"] == "ineligible" and set(r["evidence"]) == {"D1", "D3"}