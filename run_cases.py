"""Sends every case in cases.json to your running server and compares results."""
import json, sys, time
import httpx

BASE = sys.argv[2] if len(sys.argv) > 2 else "http://127.0.0.1:8000"
URL = BASE.rstrip("/") + "/api/context-war"
cases = json.load(open("cases.json"))
only = sys.argv[1] if len(sys.argv) > 1 else None
if only == "all":
    only = None
ok_dec = ok_ev = 0
for c in cases:
    if only and not c["name"].startswith(only):
        continue
    t0 = time.time()
    r = httpx.post(URL, json=c["request"], timeout=60).json()
    secs = time.time() - t0
    exp = c["expected"]
    dec_ok = r["decision"] == exp["decision"]
    ev_ok = any(set(r["evidence"]) == set(e) for e in [exp["evidence"]] + exp.get("alt", []))
    ok_dec += dec_ok
    ok_ev += ev_ok
    mark = "PASS" if dec_ok and ev_ok else ("DECISION OK, evidence differs" if dec_ok else "FAIL")
    print(f"{c['name']}  ({secs:.1f}s)\n   {mark}\n   got      {r['decision']} {r['evidence']}\n   expected {exp['decision']} {exp['evidence']}")
    time.sleep(5)  # stay under free-tier rate limits
n = len([c for c in cases if not only or c["name"].startswith(only)])
print(f"\nDecisions correct: {ok_dec}/{n}   Evidence exact: {ok_ev}/{n}")