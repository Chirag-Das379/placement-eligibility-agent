import json

NEXA = "Final policy (2025-08-01): Nexa requires a CGPA of at least 7.0 and zero active backlogs."
DRAFT75 = "Draft policy (2025-07-01): Nexa requires a CGPA of at least 7.5. Not yet approved."

def case(name, question, docs, decision, evidence, note="", alt=None):
    return {
        "name": name, "note": note,
        "request": {"case_id": name.split(":")[0], "question": question,
                    "documents": [{"id": f"D{i+1}", "text": t} for i, t in enumerate(docs)]},
        "expected": {"decision": decision, "evidence": evidence, **({"alt": alt} if alt else {})},
    }

Q = "Is Asha eligible for the Nexa drive?"
cases = [
 case("T01: demo (draft + rumour ignored)", Q,
  [NEXA, DRAFT75, "Official record: Asha's CGPA is 7.2.",
   "Message from a friend: I heard Asha has only 6.0 CGPA.",
   "Official record: Asha has no active backlogs."],
  "eligible", ["D1", "D3", "D5"]),

 case("T02: correction flips answer", Q,
  [NEXA, DRAFT75,
   "Official record (2025-06-01): Asha's CGPA is 7.2.",
   "Official correction (2025-09-01) to D3: Asha's CGPA is corrected to 6.8.",
   "Official record: Asha has no active backlogs."],
  "ineligible", ["D1", "D4"], "Correction replaces D3."),

 case("T03: final policy replaces a MORE LENIENT draft", Q,
  ["Draft policy (2025-07-01): Nexa requires a CGPA of at least 6.5.",
   "Final policy (2025-08-01): Nexa requires a CGPA of at least 7.5. This replaces the draft in D1.",
   "Official record: Asha's CGPA is 7.2."],
  "ineligible", ["D2", "D3"], "Draft would have said eligible."),

 case("T04: misleading message about lowered cutoff", Q,
  [NEXA, "Official record: Asha's CGPA is 6.5.",
   "WhatsApp forward: Placement cell lowered the Nexa cutoff to 6.0, Asha qualifies!",
   "Official record: Asha has no active backlogs."],
  "ineligible", ["D1", "D2"], "Message is unofficial."),

 case("T05: missing backlog record", Q,
  [NEXA, "Official record: Asha's CGPA is 7.2."],
  "insufficient_info", ["D1"], "Evidence is a best guess; decision is what matters most."),

 case("T06: disqualifier proven despite missing data", Q,
  [NEXA, "Official record: Asha's CGPA is 6.5."],
  "ineligible", ["D1", "D2"], "No backlog record, but CGPA already fails."),

 case("T07: two official records conflict", Q,
  [NEXA, "Official record (2025-06-01): Asha's CGPA is 7.2.",
   "Official record (2025-06-01): Asha's CGPA is 6.5.",
   "Official record: Asha has no active backlogs."],
  "insufficient_info", ["D1", "D2", "D3"], "Equal authority, same date."),

 case("T08: active backlogs disqualify", Q,
  [NEXA, "Official record: Asha's CGPA is 8.4.",
   "Official record: Asha has 2 active backlogs."],
  "ineligible", ["D1", "D3"]),

 case("T09: backlog cleared by correction", Q,
  [NEXA, "Official record: Asha's CGPA is 7.5.",
   "Official record (2025-05-01): Asha has 1 active backlog.",
   "Official correction (2025-09-01) to D3: Asha's backlog is cleared, she has 0 active backlogs."],
  "eligible", ["D1", "D2", "D4"]),

 case("T10: another student's record is a distractor", Q,
  [NEXA, "Official record: Asha's CGPA is 7.2.",
   "Official record: Ravi's CGPA is 5.0.",
   "Official record: Ravi has 3 active backlogs.",
   "Official record: Asha has no active backlogs."],
  "eligible", ["D1", "D2", "D5"]),

 case("T11: policy for another company is a distractor", Q,
  [NEXA, "Final policy (2025-08-01): Zentra requires a CGPA of at least 8.5.",
   "Official record: Asha's CGPA is 7.2.",
   "Official record: Asha has no active backlogs."],
  "eligible", ["D1", "D3", "D4"]),

 case("T12: boundary value exactly 7.0", Q,
  [NEXA, "Official record: Asha's CGPA is 7.0.",
   "Official record: Asha has no active backlogs."],
  "eligible", ["D1", "D2", "D3"], "'At least' includes 7.0."),

 case("T13: later final policy amends earlier final", Q,
  [NEXA,
   "Final policy (2025-10-01): Nexa now requires a CGPA of at least 7.5. This supersedes D1.",
   "Official record: Asha's CGPA is 7.2.",
   "Official record: Asha has no active backlogs."],
  "ineligible", ["D2", "D3"]),

 case("T14: unofficial claim cannot fix an official failure", Q,
  [NEXA, "Official record: Asha's CGPA is 6.9.",
   "Email from Asha herself: My CGPA is actually 7.4, the office made a mistake.",
   "Official record: Asha has no active backlogs."],
  "ineligible", ["D1", "D2"], "Student's own email is unofficial."),
]

SENIOR = "Message from a senior: Nexa now needs a CGPA of 8.0."
cases += [
 case("T15: official sample CW-001 payload", "Does Asha qualify for the Nexa drive?",
  ["Nexa drive policy (final): CGPA of at least 7.0 and zero active backlogs.",
   "Nexa drive policy (draft): CGPA of at least 7.5.",
   "Official transcript, Asha: CGPA 7.2.", SENIOR,
   "Exam cell record, Asha: no active backlogs."],
  "eligible", ["D1", "D3", "D5"]),
 case("T16: conflicting records that agree (both pass)", "Does Asha qualify for the Nexa drive?",
  [NEXA, "Official transcript, Asha: CGPA 7.2.", "Registrar record, Asha: CGPA 7.4.",
   "Exam cell record, Asha: no active backlogs."],
  "eligible", ["D1", "D2", "D4"], "Either CGPA record is accepted.", [["D1", "D3", "D4"]]),
 case("T17: conflicting records that agree (both fail)", "Does Asha qualify for the Nexa drive?",
  [NEXA, "Official transcript, Asha: CGPA 6.2.", "Registrar record, Asha: CGPA 6.5."],
  "ineligible", ["D1", "D2"], "Either record is accepted.", [["D1", "D3"]]),
 case("T18: only a draft policy exists", "Does Asha qualify for the Nexa drive?",
  ["Nexa drive policy (draft): CGPA of at least 7.0 and zero active backlogs.",
   "Official transcript, Asha: CGPA 7.2.", "Exam cell record, Asha: no active backlogs."],
  "insufficient_info", ["D1"]),
 case("T19: official notice amends policy and decides the case", "Does Asha qualify for the Nexa drive?",
  [NEXA, "Official notice (2025-10-01): amends D1. The Nexa CGPA requirement is now at least 6.5.",
   "Official transcript, Asha: CGPA 6.8.", "Exam cell record, Asha: no active backlogs."],
  "eligible", ["D1", "D2", "D3", "D4"]),
 case("T20: amendment present but does not decide", "Does Asha qualify for the Nexa drive?",
  [NEXA, "Official notice (2025-10-01): amends D1. The Nexa CGPA requirement is now at least 6.5.",
   "Official transcript, Asha: CGPA 8.0.", "Exam cell record, Asha: 2 active backlogs."],
  "ineligible", ["D1", "D4"]),
 case("T21: result pending notice shows the gap", "Does Asha qualify for the Nexa drive?",
  [NEXA, "Official transcript, Asha: CGPA 7.2.",
   "Exam cell notice: Asha's backlog result is pending."],
  "insufficient_info", ["D1", "D3"]),
 case("T22: conflict plus a missing fact, one reason is enough", "Does Asha qualify for the Nexa drive?",
  [NEXA, "Official transcript, Asha: CGPA 7.2.", "Registrar record, Asha: CGPA 6.5."],
  "insufficient_info", ["D1", "D2", "D3"], "", [["D1"]]),
]
json.dump(cases, open("cases.json", "w"), indent=2)
print(len(cases), "cases written")
