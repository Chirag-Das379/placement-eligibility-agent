"""LLM extraction: turns raw documents into structured facts. No decisions made here."""
import json, os, re
import httpx
from dotenv import load_dotenv

load_dotenv()

SYSTEM = """You extract structured data from campus-placement documents. You do NOT decide eligibility.
Return ONLY JSON of this shape:
{
 "question_drive": "company/drive the question asks about or null",
 "question_student": "student the question asks about or null",
 "documents": [
  {"id": "<exact doc id>",
   "kind": "policy | record | correction | message | other",
   "status": "final | draft | official | unofficial | unknown",
   "drive": "company/drive name or null",
   "student": "student name or null",
   "date": "YYYY-MM-DD or null",
   "supersedes": ["doc ids this document explicitly says it replaces or corrects"],
   "amends": ["policy doc ids whose clause this notice changes (only for a notice that amends part of a policy)"],
   "rules": [{"field": "...", "op": ">= | > | <= | < | == | != | in | not_in", "value": ...}],
   "facts": [{"field": "...", "value": ...}],
   "pending_fields": ["fields this document says are pending or not yet available, e.g. a result pending notice"]
  }]
}
Rules:
- kind: policy = eligibility criteria for a drive. An official notice that amends a clause of a policy is also kind policy, status final: put only the changed clauses in "rules" and the amended policy id in "amends". record = official data about a student. correction = an official fix to an earlier record. message = chat, email, hearsay or rumour. other = irrelevant.
- status: policy -> final or draft. record/correction -> official if issued by the placement office, registrar, examination or exam cell, department, or an official transcript or notice; unofficial if it comes from a student, friend, senior, peer, WhatsApp or any unverified source. Messages are unofficial.
- If a final policy replaces a draft, or one document says it replaces another, list the replaced id in "supersedes". A correction must list the record it corrects in "supersedes".
- If a document says a student's result or value is pending, unavailable or awaited, use kind record, status official, no facts, and put the field name in "pending_fields".
- Canonical snake_case fields: cgpa (number), active_backlogs (integer count; "no backlogs" = 0), branch, attendance_percent, graduation_year, etc. Reuse the same field name in rules, facts and pending_fields so they match.
- "at least X" -> >=, "more than X" -> >, "at most X" -> <=, "zero backlogs" -> active_backlogs == 0.
- Copy ids exactly. Include every document. Output JSON only, no prose."""


def _parse(text: str) -> dict:
    text = re.sub(r"^```(?:json)?|```$", "", text.strip(), flags=re.M).strip()
    return json.loads(text)


import time

TOTAL_BUDGET = float(os.getenv("TOTAL_BUDGET", "24"))   # seconds; judge limit is 30


def _valid(d) -> bool:
    return isinstance(d, dict) and isinstance(d.get("documents"), list) and len(d["documents"]) > 0


def _gemini(prompt: str, model: str, timeout: float) -> dict:
    key = os.getenv("GEMINI_API_KEY")
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
    body = {
        "systemInstruction": {"parts": [{"text": SYSTEM}]},
        "contents": [{"role": "user", "parts": [{"text": prompt}]}],
        "generationConfig": {"temperature": 0, "responseMimeType": "application/json"},
    }
    r = httpx.post(url, params={"key": key}, json=body, timeout=timeout)
    r.raise_for_status()
    return _parse(r.json()["candidates"][0]["content"]["parts"][0]["text"])


def _groq(prompt: str, model: str, timeout: float) -> dict:
    r = httpx.post(
        "https://api.groq.com/openai/v1/chat/completions",
        headers={"Authorization": f"Bearer {os.getenv('GROQ_API_KEY')}"},
        json={"model": model, "temperature": 0,
              "response_format": {"type": "json_object"},
              "messages": [{"role": "system", "content": SYSTEM},
                           {"role": "user", "content": prompt}]},
        timeout=timeout)
    r.raise_for_status()
    return _parse(r.json()["choices"][0]["message"]["content"])


def extract(question: str, docs: list[dict]) -> dict:
    """Try providers in order, never exceeding TOTAL_BUDGET seconds in total."""
    start = time.monotonic()
    prompt = f"QUESTION: {question}\n\nDOCUMENTS:\n" + "\n".join(
        f"[{d['id']}] {d['text']}" for d in docs)

    gem_models = [m.strip() for m in os.getenv(
        "GEMINI_MODELS", os.getenv("GEMINI_MODEL", "gemini-2.5-flash")).split(",") if m.strip()]
    groq_model = os.getenv("GROQ_MODEL", "openai/gpt-oss-120b")

    gem_first = gem_rest = groq_att = None
    gem_first, gem_rest, groq_att = [], [], []
    if os.getenv("GEMINI_API_KEY"):
        gem_first = [(f"gemini:{gem_models[0]}", lambda t: _gemini(prompt, gem_models[0], t), 10)]
        for m in gem_models[1:] + [gem_models[0]]:   # other models, then one retry of the first
            gem_rest.append((f"gemini:{m}", lambda t, m=m: _gemini(prompt, m, t), 8))
    if os.getenv("GROQ_API_KEY"):
        groq_att = [(f"groq:{groq_model}", lambda t: _groq(prompt, groq_model, t), 10)]
    # PRIMARY=groq (default) tries Groq first; PRIMARY=gemini tries Gemini first
    if os.getenv("PRIMARY", "groq").lower() == "groq":
        attempts = groq_att + gem_first + gem_rest
    else:
        attempts = gem_first + groq_att + gem_rest
    if not attempts:
        raise RuntimeError("No API key found. Check your environment variables.")

    for label, fn, cap in attempts:
        remaining = TOTAL_BUDGET - (time.monotonic() - start)
        if remaining < 3:
            break
        try:
            result = fn(min(cap, remaining))
            if _valid(result):
                print(f"OK [{label}] {time.monotonic() - start:.1f}s")
                return result
            print(f"ERROR [{label}] unusable JSON structure")
        except httpx.HTTPStatusError as e:
            print(f"ERROR [{label}] {e.response.status_code}: {e.response.text[:200]}")
        except Exception as e:  # noqa: BLE001
            print(f"ERROR [{label}] {type(e).__name__}: {e}")
    raise RuntimeError("all LLM attempts failed or ran out of time")