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

## Live deployment

- **Live URL:** `https://placement-eligibility-agent.onrender.com`  (landing page with a try-it box; API docs at `/docs`)
- **Deployed commit:** `fe836bd` (tag `submission-v1`)

## Inputs and outputs

**Request**: `POST /api/context-war`, `Content-Type: application/json`

| Field | Type | Meaning |
|---|---|---|
| `case_id` | string | Identifier of the case (echoed in logs only) |
| `question` | string | The eligibility question, for example "Is Asha eligible for the Nexa drive?" |
| `documents` | array | The packet. Each item has `id` (string, for example `"D1"`) and `text` (string) |

```json
{
  "case_id": "demo",
  "question": "Is Asha eligible for the Nexa drive?",
  "documents": [
    {"id": "D1", "text": "Final policy: Nexa requires CGPA of at least 7.0 and zero active backlogs."},
    {"id": "D2", "text": "Draft policy: Nexa requires CGPA of at least 7.5."},
    {"id": "D3", "text": "Official record: Asha CGPA is 7.2."},
    {"id": "D4", "text": "Message from a friend: I heard Asha has 6.0 CGPA."},
    {"id": "D5", "text": "Official record: Asha has no active backlogs."}
  ]
}
```

**Response**: `200 OK`

```json
{"decision": "eligible", "evidence": ["D1", "D3", "D5"]}
```

| Field | Values |
|---|---|
| `decision` | `eligible`, `ineligible` or `insufficient_info` |
| `evidence` | 1 to 5 distinct document IDs taken from the request; never duplicates, never unknown IDs |

If an LLM provider fails or time runs out (internal budget 24 s), the service still returns a valid response (`insufficient_info` with one real document ID) rather than an error. A malformed request returns `422`.

## What is pre-built and what is original

**Original code (this repo):** the extraction prompt (`llm.py`), the decision and evidence engine (`engine.py`), the API, validation, caching and time budget (`main.py`), the landing page (`index.html`), and the test suite (`tests/test_engine.py`, `cases.json`, `run_cases.py`).

**Third-party libraries:** FastAPI, Uvicorn, httpx, python-dotenv, pytest.

**Hosted AI models, called over HTTP:** Google Gemini (primary) and Groq `openai/gpt-oss-120b` (fallback). They are used only to extract structured facts from documents, never to decide eligibility or choose citations.

**AI-assisted development:** the code was written interactively with Claude (Anthropic) as a coding assistant, as the hackathon allows. The author chose the problem, the architecture (LLM extracts, code decides), the providers and the test cases, ran everything, and fixed the bugs found along the way.

**No pre-built agent frameworks, templates or datasets were used.**