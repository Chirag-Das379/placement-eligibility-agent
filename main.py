import hashlib
import json
from typing import Any

from fastapi import FastAPI
from pathlib import Path

from fastapi.responses import HTMLResponse, JSONResponse
from pydantic import BaseModel, ConfigDict, Field

from engine import decide
from llm import extract

app = FastAPI(title="Context War Agent")
_CACHE: dict[str, dict] = {}  # same case twice -> same answer, no extra API call

DEMO = {
    "case_id": "demo",
    "question": "Is Asha eligible for the Nexa drive?",
    "documents": [
        {"id": "D1", "text": "Final policy: Nexa requires CGPA of at least 7.0 and zero active backlogs."},
        {"id": "D2", "text": "Draft policy: Nexa requires CGPA of at least 7.5."},
        {"id": "D3", "text": "Official record: Asha CGPA is 7.2."},
        {"id": "D4", "text": "Message from a friend: I heard Asha has 6.0 CGPA."},
        {"id": "D5", "text": "Official record: Asha has no active backlogs."},
    ],
}


class CaseRequest(BaseModel):
    model_config = ConfigDict(extra="allow", json_schema_extra={"example": DEMO})
    case_id: Any = None
    question: str = ""
    documents: list[dict] = Field(default_factory=list)


def _norm_docs(raw) -> list[dict]:
    out = []
    for d in raw or []:
        if isinstance(d, dict):
            did = d.get("id") or d.get("doc_id") or d.get("documentId") or d.get("document_id")
            text = d.get("text") or d.get("content") or d.get("body") or d.get("description") or ""
            if did:
                out.append({"id": str(did), "text": str(text)})
    return out


def _validate(result: dict, ids: list[str]) -> dict:
    ev = []
    for i in result.get("evidence", []):
        if i in ids and i not in ev:
            ev.append(i)
    ev = ev[:5] or ids[:1]
    dec = result.get("decision")
    if dec not in ("eligible", "ineligible", "insufficient_info"):
        dec = "insufficient_info"
    return {"decision": dec, "evidence": ev}


def _with_case(req, result: dict) -> dict:
    return {"case_id": req.case_id, **result} if req.case_id is not None else result


@app.api_route("/health", methods=["GET", "HEAD"])
def health():
    return {"ok": True}


@app.get("/", include_in_schema=False)
def home():
    path = Path(__file__).parent / "index.html"
    if path.exists():
        return HTMLResponse(path.read_text(encoding="utf-8"))
    return {"ok": True}


@app.post("/api/context-war")
def context_war(req: CaseRequest):
    docs = _norm_docs(req.documents)
    ids = [d["id"] for d in docs]
    key = hashlib.sha256(json.dumps([req.question, docs], sort_keys=True).encode()).hexdigest()
    if key in _CACHE:
        return JSONResponse(_with_case(req, _CACHE[key]))
    try:
        extraction = extract(req.question, docs)
        result = _validate(decide(extraction, ids), ids)
        _CACHE[key] = result  # only real answers are cached, never fallbacks
    except Exception as e:  # noqa: BLE001
        print("ERROR:", e)
        result = _validate({"decision": "insufficient_info", "evidence": ids[:1]}, ids)
    return JSONResponse(_with_case(req, result))