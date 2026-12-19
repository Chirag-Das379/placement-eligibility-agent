import sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).parent.parent))
from engine import decide


def base():
    return {
        "question_drive": "Nexa", "question_student": "Asha",
        "documents": [
            {"id": "D1", "kind": "policy", "status": "final", "drive": "Nexa", "date": "2025-08-01",
             "supersedes": ["D2"],
             "rules": [{"field": "cgpa", "op": ">=", "value": 7.0},
                       {"field": "active_backlogs", "op": "==", "value": 0}]},
            {"id": "D2", "kind": "policy", "status": "draft", "drive": "Nexa", "date": "2025-07-01",
             "rules": [{"field": "cgpa", "op": ">=", "value": 7.5}]},
            {"id": "D3", "kind": "record", "status": "official", "student": "Asha", "date": "2025-06-01",
             "facts": [{"field": "cgpa", "value": 7.2}]},
            {"id": "D4", "kind": "message", "status": "unofficial", "student": "Asha",
             "facts": [{"field": "cgpa", "value": 6.0}]},
            {"id": "D5", "kind": "record", "status": "official", "student": "Asha", "date": "2025-06-01",
             "facts": [{"field": "active_backlogs", "value": 0}]},
        ]}


def test_demo_eligible():
    r = decide(base(), ["D1", "D2", "D3", "D4", "D5"])
    assert r["decision"] == "eligible" and set(r["evidence"]) == {"D1", "D3", "D5"}


def test_correction_flips_to_ineligible():
    e = base()
    e["documents"].append({"id": "D6", "kind": "correction", "status": "official", "student": "Asha",
                           "date": "2025-09-01", "supersedes": ["D3"],
                           "facts": [{"field": "cgpa", "value": 6.8}]})
    r = decide(e, ["D1", "D2", "D3", "D4", "D5", "D6"])
    assert r["decision"] == "ineligible" and set(r["evidence"]) == {"D1", "D6"}


def test_missing_fact_is_insufficient():
    e = base()
    e["documents"] = [d for d in e["documents"] if d["id"] != "D5"]
    assert decide(e, ["D1", "D2", "D3", "D4"])["decision"] == "insufficient_info"


def test_disqualifier_beats_missing():
    e = base()
    e["documents"] = [d for d in e["documents"] if d["id"] != "D5"]
    e["documents"][2]["facts"][0]["value"] = 6.5
    assert decide(e, ["D1", "D2", "D3", "D4"])["decision"] == "ineligible"


def test_equal_authority_conflict():
    e = base()
    e["documents"].append({"id": "D6", "kind": "record", "status": "official", "student": "Asha",
                           "date": "2025-06-01", "facts": [{"field": "cgpa", "value": 6.5}]})
    r = decide(e, ["D1", "D2", "D3", "D4", "D5", "D6"])
    assert r["decision"] == "insufficient_info"
