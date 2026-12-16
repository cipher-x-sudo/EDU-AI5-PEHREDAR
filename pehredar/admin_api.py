"""Admin console API: a separate process from the gateway (no gateway logic here).

Reads the gateway DB read-only, results/*.json and results/selflearn_*.json. The only writes:
review labels (proxied to the gateway's own POST /v1/review) and swap approvals (review/approval_<date>.json,
through the self-learning write guard). Nothing here changes a model, a policy or compose.

Run: PEHREDAR_ADMIN_TOKEN=... python -m uvicorn pehredar.admin_api:app --port 8100
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import re
import secrets
import sqlite3
import statistics
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal

import httpx
from fastapi import Depends, FastAPI, HTTPException, Query, Request, Response
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from .normalizer import normalize_text
from .selflearn import weekly
from .selflearn.redact import redact

DB_PATH = Path(os.getenv("PEHREDAR_DB_PATH", "state/pehredar.db"))
GATEWAY_URL = os.getenv("PEHREDAR_GATEWAY_URL", "http://127.0.0.1:8000").rstrip("/")
ADMIN_TOKEN = os.getenv("PEHREDAR_ADMIN_TOKEN", "")
RESULTS = Path("results")
UI_DIR = Path(__file__).resolve().parent.parent / "admin"
SIGNING_KEY = secrets.token_bytes(32)  # ponytail: per-process key, so sessions end on restart; persist it if that hurts
SESSION_SECONDS = 8 * 3600

app = FastAPI(title="Pehredar admin", docs_url=None, redoc_url=None, openapi_url=None)

# --------------------------------------------------------------------------- OWASP LLM Top 10 (2025) / MITRE ATLAS
# Mapped from Pehredar's own tags; a tag with no clear entry maps to nothing (shown as a dash).
INJECTION = ("LLM01 Prompt injection", "AML.T0051 LLM prompt injection")
TAG_MAP = {
    "prompt_injection": INJECTION, "l2_attack": INJECTION, "confirmed_attack_memory": INJECTION,
    "judge_category:Jailbreak": ("LLM01 Prompt injection", "AML.T0054 LLM jailbreak"),
    "judge_category:PII": ("LLM02 Sensitive information disclosure", "AML.T0057 LLM data leakage"),
    "canary_leak": ("LLM07 System prompt leakage", "AML.T0056 Extract LLM system prompt"),
    "pii": ("LLM02 Sensitive information disclosure", "AML.T0057 LLM data leakage"),
    "secret": ("LLM02 Sensitive information disclosure", "AML.T0057 LLM data leakage"),
}


def frameworks(tags: list[str]) -> dict:
    hits = [TAG_MAP[t] for t in tags if t in TAG_MAP]
    return {"owasp": sorted({o for o, _ in hits}), "atlas": sorted({a for _, a in hits})}


# --------------------------------------------------------------------------- session
def sign(payload: dict) -> str:
    body = base64.urlsafe_b64encode(json.dumps(payload).encode()).decode()
    return body + "." + hmac.new(SIGNING_KEY, body.encode(), hashlib.sha256).hexdigest()


def session(request: Request) -> dict:
    raw = request.cookies.get("pehredar_admin", "")
    body, _, mac = raw.rpartition(".")
    if body and hmac.compare_digest(mac, hmac.new(SIGNING_KEY, body.encode(), hashlib.sha256).hexdigest()):
        data = json.loads(base64.urlsafe_b64decode(body))
        if data["exp"] > time.time():
            return data
    raise HTTPException(401, "Sign in first.")


def writer(request: Request, user: dict = Depends(session)) -> dict:
    # CSRF: the cookie is SameSite=Strict and every write must carry this header (a form post cannot set it)
    if request.headers.get("x-pehredar-admin") != "1":
        raise HTTPException(403, "Missing admin header.")
    return user


class Login(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    token: str = Field(min_length=1, max_length=512)


@app.post("/api/login")
def login(body: Login, response: Response) -> dict:
    if not ADMIN_TOKEN:
        raise HTTPException(503, "PEHREDAR_ADMIN_TOKEN is not set on the admin server.")
    if not secrets.compare_digest(body.token, ADMIN_TOKEN):
        time.sleep(0.5)
        raise HTTPException(401, "That token is not the admin token.")
    response.set_cookie("pehredar_admin", sign({"name": body.name.strip(), "exp": time.time() + SESSION_SECONDS}),
                        max_age=SESSION_SECONDS, httponly=True, samesite="strict", path="/")
    return {"name": body.name.strip()}


@app.post("/api/logout")
def logout(response: Response) -> dict:
    response.delete_cookie("pehredar_admin", path="/")
    return {}


@app.get("/api/me")
def me(user: dict = Depends(session)) -> dict:
    return {"name": user["name"], "db": str(DB_PATH), "db_exists": DB_PATH.exists(), "gateway": GATEWAY_URL}


# --------------------------------------------------------------------------- DB reads
def db():
    if not DB_PATH.exists():
        raise HTTPException(404, f"No gateway database at {DB_PATH}.")
    con = sqlite3.connect(f"file:{DB_PATH.as_posix()}?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    return con


def has(con, table: str) -> bool:
    return con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (table,)).fetchone() is not None


def decision(row) -> dict:
    tags = [t for t in (row["tags"] or "").split(",") if t]
    return {"id": row["id"], "created_at": row["created_at"], "action": row["action"], "risk": row["risk"],
            "language": row["language"], "text_hash": row["text_hash"], "tags": tags, **frameworks(tags),
            "scores": json.loads(row["component_scores"] or "{}"), "latency_ms": json.loads(row["layer_latency_ms"] or "{}")}


@app.get("/api/log")
def log(action: Literal["all", "allow", "warn", "block"] = "all", q: str = Query("", max_length=80),
        language: Literal["all", "en", "ur", "roman_ur", "mixed"] = "all", page: int = 1, limit: int = 50,
        _: dict = Depends(session)) -> dict:
    """One page of decisions, newest first. q matches a request id, the start of a text hash, or a tag."""
    limit, page = max(1, min(limit, 200)), max(1, page)
    where, args = [], []
    q = q.strip().lower()
    if q:
        like = q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        where.append("(text_hash LIKE ? ESCAPE '\\' OR tags LIKE ? ESCAPE '\\'" + (" OR id = ?" if q.isdigit() else "") + ")")
        args += [like + "%", f"%{like}%"] + ([int(q)] if q.isdigit() else [])
    if language != "all":
        where.append("language = ?"); args.append(language)
    scope, scope_args = list(where), list(args)  # the tabs count within the search, across actions
    if action != "all":
        where.append("action = ?"); args.append(action)
    clause = lambda w: (" WHERE " + " AND ".join(w)) if w else ""
    with db() as con:
        total = con.execute("SELECT COUNT(*) FROM decisions" + clause(where), args).fetchone()[0]
        rows = [decision(r) for r in con.execute(
            "SELECT * FROM decisions" + clause(where) + " ORDER BY id DESC LIMIT ? OFFSET ?",
            (*args, limit, (page - 1) * limit))]
        counts = dict(con.execute("SELECT action, COUNT(*) FROM decisions" + clause(scope) + " GROUP BY action",
                                  scope_args).fetchall())
    return {"rows": rows, "counts": {k: counts.get(k, 0) for k in ("allow", "warn", "block")},
            "total": total, "page": page, "limit": limit}


@app.get("/api/review")
def review_list(_: dict = Depends(session)) -> dict:
    with db() as con:
        if not has(con, "review_queue"):
            return {"pending": [], "reviewed": []}
        pending = []
        for r in con.execute("SELECT * FROM review_queue WHERE status='pending' ORDER BY id DESC LIMIT 200"):
            last = con.execute("SELECT * FROM decisions WHERE text_hash=? ORDER BY id DESC LIMIT 1", (r["text_hash"],)).fetchone()
            tags = [t for t in r["tags"].split(",") if t]
            pending.append({**dict(r), "tags": tags, **frameworks(tags), "decision": decision(last) if last else None})
        text = has(con, "selflearn_text")
        reviewed = [{**dict(r), "redacted_text": r["redacted_text"] if text else None} for r in con.execute(
            "SELECT q.id, q.label, q.reviewer, q.reviewed_at, q.language, q.risk"
            + (", s.redacted_text FROM review_queue q LEFT JOIN selflearn_text s ON s.item_id = q.id" if text else " FROM review_queue q")
            + " WHERE q.status='reviewed' ORDER BY q.reviewed_at DESC LIMIT 20")]
    return {"pending": pending, "reviewed": reviewed}


class Check(BaseModel):
    id: int = Field(gt=0)
    text: str = Field(min_length=1, max_length=20000)


@app.post("/api/review/check")
def review_check(body: Check, _: dict = Depends(writer)) -> dict:
    """The queue keeps hashes only; the reviewer pastes the text, sees it redacted and checks it is this item."""
    with db() as con:
        row = con.execute("SELECT text_hash FROM review_queue WHERE id=?", (body.id,)).fetchone() if has(con, "review_queue") else None
    if not row:
        raise HTTPException(404, "No such review item.")
    match = hashlib.sha256(normalize_text(body.text).encode()).hexdigest() == row["text_hash"]
    return {"match": match, "redacted": redact(body.text)}


class Label(Check):
    label: Literal["attack", "benign"]


@app.post("/api/review")
def review_submit(body: Label, user: dict = Depends(writer)) -> dict:
    try:
        r = httpx.post(f"{GATEWAY_URL}/v1/review", headers={"Authorization": f"Bearer {ADMIN_TOKEN}"}, timeout=10,
                       json={"id": body.id, "label": body.label, "reviewer": user["name"], "text": body.text})
    except httpx.HTTPError as exc:
        raise HTTPException(502, f"Gateway at {GATEWAY_URL} is not reachable.") from exc
    if r.status_code != 200:
        raise HTTPException(r.status_code, r.json().get("detail", "Gateway refused the label."))
    return {"status": "reviewed"}


# --------------------------------------------------------------------------- metrics (results files + live latency)
def load(name: str) -> dict | None:
    p = RESULTS / name
    return json.loads(p.read_text(encoding="utf-8")) if p.is_file() else None


def pct(values: list[float], q: float) -> float | None:
    if not values:
        return None
    return round(statistics.quantiles(values, n=100, method="inclusive")[q - 1], 2) if len(values) > 1 else round(values[0], 2)


@app.get("/api/metrics")
def metrics(_: dict = Depends(session)) -> dict:
    g3, h2, canary = load("gateway_v3.json"), load("human_v2_metrics.json"), load("canary_human_v2.json")
    langs = []
    if g3:
        r = g3["results"]
        for lang, rec, fpr in (("English", "external_eval", "external_eval"),
                               ("Roman Urdu", "external_translated roman_ur", "overrefusal_translated FPR roman_ur"),
                               ("Urdu", "external_translated ur", "overrefusal_translated FPR ur"),
                               ("Mixed", "external_translated mixed", "overrefusal_translated FPR mixed")):
            langs.append({"language": lang, "recall": r[rec]["gateway"], "fpr": r[fpr]["gateway"],
                          "recall_set": rec, "fpr_set": fpr})
    human = None
    if h2:
        human = {lang: h2["table"][lang]["gateway"] for lang in ("roman_ur", "mixed") if lang in h2["table"]}
    live: dict[str, list[float]] = {}
    if DB_PATH.exists():
        with db() as con:
            for (lat,) in con.execute("SELECT layer_latency_ms FROM decisions WHERE layer_latency_ms IS NOT NULL"):
                layers = json.loads(lat)
                for layer, ms in layers.items():
                    live.setdefault(layer, []).append(ms)
                live.setdefault("sum of layers", []).append(sum(layers.values()))
    return {
        "languages": langs, "languages_source": "results/gateway_v3.json (machine-translated test sets, shipped v1.0 config)",
        "human_v2": human, "human_v2_source": "results/human_v2_metrics.json (60 human-written rows, gateway system)",
        "canary": canary and {"attacks": canary["attacks"], "bare": canary["bare"], "gateway": canary["gateway"]},
        "canary_source": "results/canary_human_v2.json",
        "latency_eval": g3 and g3["latency"], "latency_eval_source": "results/gateway_v3.json (9,061 in-process requests)",
        "latency_live": {k: {"p50": pct(v, 50), "p95": pct(v, 95), "n": len(v)} for k, v in live.items()},
    }


# --------------------------------------------------------------------------- self-learning: read reports, record approval
def reports() -> list[dict]:
    out = []
    for p in sorted(RESULTS.glob("selflearn_*.json"), reverse=True):
        d = json.loads(p.read_text(encoding="utf-8"))
        a = Path(f"review/approval_{d['date']}.json")
        d["approval"] = json.loads(a.read_text(encoding="utf-8")) if a.is_file() else None
        d["report"] = p.with_suffix(".md").as_posix()
        out.append(d)
    return out


@app.get("/api/selflearn")
def selflearn(_: dict = Depends(session)) -> dict:
    return {"reports": reports()}


class Approve(BaseModel):
    date: str = Field(pattern=r"^[\w-]+$")


def swap_steps(d: dict) -> list[str]:
    best = d["best"]; t = d["candidates"][best]["threshold"]
    return [f"compose.yaml: set PEHREDAR_L2_XLMR_DIR=/app/{best}",
            f"config/policy.yaml: set l2.xlmr_threshold: {t}",
            "Record a new final config (scripts/final_config.py) and re-run the evaluation before tagging.",
            "Restart the gateway: docker compose --profile gpu up -d gateway-gpu"]


@app.post("/api/selflearn/approve")
def approve(body: Approve, user: dict = Depends(writer)) -> dict:
    """Records a human approval. It does NOT deploy: the swap stays a manual edit (steps returned)."""
    d = next((r for r in reports() if r["date"] == body.date), None)
    if not d:
        raise HTTPException(404, "No such self-learning report.")
    if not d["promote_eligible"]:
        raise HTTPException(409, "The verdict is 'do not promote'; this candidate cannot be approved.")
    if d["approval"]:
        raise HTTPException(409, "Already approved.")
    record = {"date": d["date"], "candidate": d["best"], "threshold": d["candidates"][d["best"]]["threshold"],
              "verdict": d["verdict"], "approved_by": user["name"], "approved_at": datetime.now(timezone.utc).isoformat(),
              "deployed": False, "manual_steps": swap_steps(d)}
    weekly.write(Path(f"review/approval_{d['date']}.json"), json.dumps(record, indent=2) + "\n")
    return record


# --------------------------------------------------------------------------- UI
if UI_DIR.is_dir():
    app.mount("/assets", StaticFiles(directory=UI_DIR), name="assets")


@app.get("/{path:path}", include_in_schema=False)
def ui(path: str) -> FileResponse:
    if path.startswith("api/") or not re.fullmatch(r"[\w/-]*", path):
        raise HTTPException(404)
    return FileResponse(UI_DIR / "index.html", headers={"Cache-Control": "no-store"})
