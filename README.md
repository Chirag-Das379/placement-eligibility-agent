# Context War Agent

An agent that decides whether a student qualifies for a placement drive from a packet of ~30 short records, and cites the smallest set of records that proves the answer.

## Approach

The LLM is used only where language understanding is needed. Everything that must be exactly right is plain code.

1. **Extract (LLM, `llm.py`)** turns each document into structured data: policy or record or correction or message, final or draft or official or unofficial, what it supersedes, and its rules or facts. It never decides eligibility.
2. **Decide (code, `engine.py`)** applies the authority rules:
   - a final policy replaces its draft
   - an official correction replaces the record it corrects
   - unofficial messages, other students and other companies are ignored
   - one proven disqualifier gives `ineligible`
   - missing evidence, or equal-authority conflicts, give `insufficient_info`
3. **Cite (code)** picks the smallest evidence set (policy plus deciding facts), then a validator guarantees 1 to 5 distinct, known IDs.

## Why this design

- Same input gives the same answer: decisions and citations are deterministic.
- Citation scoring rewards minimal evidence, which is easier to guarantee in code than to prompt for.
- Reliability: a hard 24 s time budget (the limit is 30 s), a fallback model and provider, response caching, and a safe fallback answer.

## Run locally

```bash
pip install -r requirements.txt
cp .env.example .env      # add GEMINI_API_KEY (and optionally GROQ_API_KEY)
uvicorn main:app --reload
python -m pytest -q tests          # rule engine, no API needed
python run_cases.py                # 14 end-to-end cases against the running server
```

## API

`POST /api/context-war` with `case_id`, `question`, `documents` (each `id`, `text`).
Returns `{"decision": "eligible | ineligible | insufficient_info", "evidence": ["D1", ...]}`.

## Limits

Extraction quality depends on the LLM reading the documents correctly. Evidence choice for `insufficient_info` follows a best-guess rule (policy plus any conflicting records).
