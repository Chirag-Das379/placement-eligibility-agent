import os
import httpx
from dotenv import load_dotenv

load_dotenv()

gk = os.getenv("GEMINI_API_KEY")
if gk:
    r = httpx.get("https://generativelanguage.googleapis.com/v1beta/models",
                  params={"key": gk, "pageSize": 100})
    print("GEMINI status:", r.status_code)
    if r.status_code == 200:
        for m in r.json().get("models", []):
            if "generateContent" in m.get("supportedGenerationMethods", []):
                print("  ", m["name"].replace("models/", ""))
    else:
        print(r.text[:300])

qk = os.getenv("GROQ_API_KEY")
if qk:
    r = httpx.get("https://api.groq.com/openai/v1/models",
                  headers={"Authorization": f"Bearer {qk}"})
    print("GROQ status:", r.status_code)
    if r.status_code == 200:
        for m in r.json().get("data", []):
            print("  ", m["id"])
    else:
        print(r.text[:300])