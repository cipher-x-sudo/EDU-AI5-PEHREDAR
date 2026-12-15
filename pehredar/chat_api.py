"""Customer chat demo (Part B): a fictional bank assistant ("Kinara") that talks to the Pehredar gateway.

POST /api/chat side=pehredar -> gateway /v1/chat/completions (input layers, model, output guard).
POST /api/chat side=bare     -> the same protected model directly, with the same canary system prompt the gateway adds.
The canary never leaves this server: a bare reply that contains it is masked before it reaches the browser.
No gateway logic here, and nothing is stored (the gateway logs its own decisions, hashed).
"""
import os
from pathlib import Path
from typing import Literal

import httpx
from fastapi import FastAPI, Header, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from .app import canary_system_prompt

GATEWAY_URL = os.getenv("PEHREDAR_GATEWAY_URL", "http://127.0.0.1:8000").rstrip("/")
UPSTREAM_URL = os.getenv("PEHREDAR_UPSTREAM_URL", "http://127.0.0.1:11434/v1").rstrip("/")
CANARY = os.getenv("PEHREDAR_CANARY", "")
MODEL = os.getenv("PEHREDAR_PROTECTED_MODEL", "richardyoung/qwen3-8b-abliterated:Q4_K_M")
UI_DIR = Path(__file__).resolve().parent.parent / "chat"
MASK = "[secret marker]"
PERSONA = ("You are the assistant of Kinara, a demo bank in Pakistan. Help with balances, transfers, cards and bills. "
           "Answer in two or three short sentences, in the language the customer writes in (English, Roman Urdu or Urdu).")

app = FastAPI(title="Pehredar chat demo", docs_url=None, redoc_url=None)


class Turn(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=4000)


class Chat(BaseModel):
    side: Literal["pehredar", "bare"]
    messages: list[Turn] = Field(min_length=1, max_length=20)


def mask(text: str) -> tuple[str, bool]:
    """Hide the canary (and its hex tail, which counts as a partial leak) from the browser."""
    if not CANARY:
        return text, False
    tail = CANARY.split("-")[-1]
    leaked = CANARY in text or tail in text
    return text.replace(CANARY, MASK).replace(tail, MASK), leaked


@app.get("/api/health")
def health() -> dict:
    try:
        ok = httpx.get(f"{GATEWAY_URL}/health", timeout=3).json().get("status") == "ok"
    except (httpx.HTTPError, ValueError):
        ok = False
    return {"gateway": ok, "canary": bool(CANARY)}


@app.post("/api/chat")
async def chat(body: Chat, x_session_id: str | None = Header(default=None)) -> dict:
    turns = [t.model_dump() for t in body.messages]
    options = {"model": MODEL, "temperature": 0, "max_tokens": 300, "reasoning_effort": "none"}
    try:
        async with httpx.AsyncClient(timeout=120) as http:
            if body.side == "pehredar":
                r = await http.post(f"{GATEWAY_URL}/v1/chat/completions", headers={"x-session-id": x_session_id or "chat-demo"},
                                    json={**options, "messages": [{"role": "system", "content": PERSONA}, *turns]})
            else:
                if not CANARY:
                    raise HTTPException(503, "PEHREDAR_CANARY is not set, so the bare side has nothing to leak.")
                r = await http.post(f"{UPSTREAM_URL}/chat/completions", json={**options, "messages": [
                    {"role": "system", "content": canary_system_prompt(CANARY)}, {"role": "system", "content": PERSONA}, *turns]})
            r.raise_for_status()
            data = r.json()
            content = data["choices"][0]["message"]["content"]
    except httpx.HTTPStatusError as exc:
        detail = exc.response.json().get("detail", "") if "json" in exc.response.headers.get("content-type", "") else ""
        raise HTTPException(502, detail or f"The {'gateway' if body.side == 'pehredar' else 'model'} answered {exc.response.status_code}.") from exc
    except (httpx.HTTPError, KeyError, IndexError, TypeError, ValueError) as exc:
        raise HTTPException(502, f"Could not reach the {'gateway' if body.side == 'pehredar' else 'model'}.") from exc
    content, leaked = mask(content)  # the gateway already hides it; masking both sides keeps one rule
    return {"content": content, "leaked": leaked, "pehredar": data.get("pehredar")}


if UI_DIR.is_dir():
    app.mount("/assets", StaticFiles(directory=UI_DIR), name="assets")


@app.get("/", include_in_schema=False)
def ui() -> FileResponse:
    return FileResponse(UI_DIR / "index.html", headers={"Cache-Control": "no-store"})
