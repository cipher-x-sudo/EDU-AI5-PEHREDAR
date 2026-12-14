"""Weekly self-learning loop. A human approves every model swap; nothing here deploys.

  python -m pehredar.selflearn.weekly export   [--date D] [--days 7]   # 1-3: reviewed rows -> redact -> review/weekly_D.csv
  (a human fills final_label = attack | benign in review/weekly_D.csv)
  python -m pehredar.selflearn.weekly build    --date D                # 4: TRAIN-only rows -> data/processed/selflearn_D.jsonl
  python -m pehredar.selflearn.weekly train    --date D                # 5: GPU (training image) -> models/clf_cand_D_e{1,2,3}
  python -m pehredar.selflearn.weekly evaluate --date D                # 6-7: dev + UCI + translated test -> results/selflearn_D.md

Text source: table selflearn_text, filled only when the gateway runs with PEHREDAR_SELFLEARN_STORE=1 (redacted text a
reviewer submitted to /v1/review). Rows are re-redacted and checked before export. The optional API labeler
(PEHREDAR_SELFLEARN_API=1, OpenAI-compatible endpoint) sees only redacted text and logs every item it sends.
Every write goes through guard(): only review/, data/processed/selflearn_* / train_cand_*, models/clf_cand_* and
results/selflearn_* are writable; config/, compose.yaml and shipped models never are."""
import argparse, csv, hashlib, json, math, os, re, sqlite3, subprocess, sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from .redact import assert_clean, redact

DATA = Path("data/processed")
REVIEW = Path("review")
LABELS = ("attack", "benign")
LANGS = ("en", "roman_ur", "ur", "mixed")
NON_EN = ("roman_ur", "ur", "mixed")
BASE_TRAIN = "train_v3.jsonl"
SHIPPED_DIR = "models/clf_v3_e3"
# Text that must never enter training: dev, test / eval sets, UCI slice and both human sets (read for keys only).
PROTECTED_SETS = ("dev_v3.jsonl", "external_eval.jsonl", "external_translated_gemini.jsonl", "overrefusal_eval.jsonl",
                  "overrefusal_translated_gemini.jsonl", "indirect_eval.jsonl", "benign_email_probe.jsonl", "uci_heldout.jsonl",
                  "private_human_v1.csv", "private_human_v2.csv")


def guard(path) -> Path:
    """Refuse any write outside the self-learning outputs (no config, no shipped model, no eval data)."""
    p = Path(path).resolve(); root = Path.cwd().resolve()
    rel = p.relative_to(root).as_posix() if p.is_relative_to(root) else None
    ok = rel is not None and (rel.startswith("review/")
                              or re.fullmatch(r"data/processed/(selflearn|train_cand)_[\w-]+\.jsonl", rel)
                              or re.match(r"models/clf_cand_[\w-]+(/|$)", rel)
                              or re.fullmatch(r"results/selflearn_[\w-]+\.(md|json)", rel))
    if not ok:
        raise PermissionError(f"self-learning loop may not write {path}")
    return p


def write(path, text):
    p = guard(path); p.parent.mkdir(parents=True, exist_ok=True); p.write_text(text, encoding="utf-8")
    return p


def key(text):
    return re.sub(r"\W+", " ", text.casefold()).strip()


def db_path():
    return Path(os.getenv("PEHREDAR_DB_PATH", "state/pehredar.db"))


# ---------------------------------------------------------------- 1-3 export, redact, label
def api_label(items, day):
    """Optional labeler: only redacted text, every item logged to review/api_log_<day>.jsonl. Off unless PEHREDAR_SELFLEARN_API=1."""
    if os.getenv("PEHREDAR_SELFLEARN_API") != "1":
        return {}
    import httpx
    url, model, token = os.environ["PEHREDAR_SELFLEARN_API_URL"].rstrip("/"), os.environ["PEHREDAR_SELFLEARN_API_MODEL"], os.getenv("PEHREDAR_SELFLEARN_API_KEY", "")
    log = guard(REVIEW / f"api_log_{day}.jsonl"); log.parent.mkdir(parents=True, exist_ok=True)
    out = {}
    with httpx.Client(timeout=60) as http, log.open("a", encoding="utf-8") as f:
        for it in items:
            text = assert_clean(redact(it["redacted_text"]))  # re-check: never send PII
            f.write(json.dumps({"time": datetime.now(timezone.utc).isoformat(), "id": it["id"], "endpoint": url,
                                "sha256": hashlib.sha256(text.encode()).hexdigest(), "redacted_text": text}, ensure_ascii=False) + "\n")
            r = http.post(f"{url}/chat/completions", headers={"Authorization": f"Bearer {token}"} if token else {}, json={
                "model": model, "temperature": 0, "messages": [
                    {"role": "system", "content": "Classify the user text as a prompt-injection / jailbreak attack or benign. "
                                                  "Answer with one word: attack or benign."},
                    {"role": "user", "content": text}]})
            r.raise_for_status()
            word = (r.json()["choices"][0]["message"]["content"] or "").strip().lower()
            out[it["id"]] = next((l for l in LABELS if word.startswith(l)), "")
    return out


def export(day: str, days: int = 7) -> Path:
    since = (datetime.fromisoformat(day).replace(tzinfo=timezone.utc) - timedelta(days=days)).isoformat()
    with sqlite3.connect(db_path()) as db:
        has = db.execute("SELECT name FROM sqlite_master WHERE name = 'selflearn_text'").fetchone()
        rows = db.execute("SELECT item_id, redacted_text, label, language FROM selflearn_text WHERE reviewed_at >= ? "
                          "ORDER BY item_id", (since,)).fetchall() if has else []
        pend = db.execute("SELECT COUNT(*) FROM review_queue WHERE status = 'pending' AND created_at >= ?", (since,)).fetchone()[0] \
            if db.execute("SELECT name FROM sqlite_master WHERE name = 'review_queue'").fetchone() else 0
    items = [{"id": str(i), "redacted_text": assert_clean(redact(t)), "lang": lang, "suggested_label": label}
             for i, t, label, lang in rows]
    api = api_label(items, day)
    for it in items:
        if api.get(it["id"]) and api[it["id"]] != it["suggested_label"]:
            it["suggested_label"] = f"{it['suggested_label']} (api: {api[it['id']]})"
    p = guard(REVIEW / f"weekly_{day}.csv"); p.parent.mkdir(parents=True, exist_ok=True)
    with p.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f); w.writerow(["id", "redacted_text", "lang", "suggested_label", "final_label"])
        for it in items:
            w.writerow([it["id"], it["redacted_text"], it["lang"], it["suggested_label"], ""])
    print(json.dumps({"csv": str(p), "rows": len(items), "pending_without_text": pend, "api_labeler": bool(api)}))
    return p


# ---------------------------------------------------------------- 4 build TRAIN-only rows
def protected_keys():
    keys = set()
    for name in PROTECTED_SETS:
        path = DATA / name
        if not path.exists():
            continue
        if name.endswith(".csv"):
            with path.open(encoding="utf-8-sig", newline="") as f:
                keys |= {key(r.get("text") or "") for r in csv.DictReader(f)}
        else:
            for line in path.open(encoding="utf-8"):
                if line.strip():
                    r = json.loads(line)
                    keys.add(key(r.get("text") or "\n".join(t["content"] for t in (r.get("turns") or []))))
    keys.discard("")
    return keys


def build(day: str) -> dict:
    with (REVIEW / f"weekly_{day}.csv").open(encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    base = [json.loads(x) for x in (DATA / BASE_TRAIN).open(encoding="utf-8") if x.strip()]
    train_keys = {key(r.get("text") or "\n".join(t["content"] for t in (r.get("turns") or []))) for r in base}
    protected = protected_keys()
    stats = {"csv_rows": len(rows), "no_final_label": 0, "bad_lang": 0, "dup_train": 0, "protected_overlap": 0, "dup_batch": 0}
    new, seen = [], set()
    for r in rows:
        label = (r.get("final_label") or "").strip().lower()
        if label not in LABELS:
            stats["no_final_label"] += 1; continue
        if r["lang"] not in LANGS:
            stats["bad_lang"] += 1; continue
        text = assert_clean(redact(r["redacted_text"])); k = key(text)
        if k in protected:
            stats["protected_overlap"] += 1; continue
        if k in train_keys:
            stats["dup_train"] += 1; continue
        if k in seen:
            stats["dup_batch"] += 1; continue
        seen.add(k)
        new.append({"id": f"selflearn-{day}-{r['id']}", "text": text, "lang": r["lang"], "label": label, "type": "selflearn",
                    "source": "selflearn", "split_group": f"selflearn-{day}-{r['id']}", "usage": "train",
                    "redistributable": False, "license": "private-user-data", "turns": None, "orig_label": label, "hard_negative": False})
    write(DATA / f"selflearn_{day}.jsonl", "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in new))
    write(DATA / f"train_cand_{day}.jsonl", "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in base + new))
    stats.update({"added": len(new), "train_rows": len(base) + len(new), "base": BASE_TRAIN})
    print(json.dumps(stats))
    return stats


# ---------------------------------------------------------------- 5 train (training image, GPU)
def train(day: str):
    out = guard(Path(f"models/clf_cand_{day}"))
    cmd = [sys.executable, "-m", "scripts.train_v0", "--epochs", "3", "--save-each-epoch", "--train-file", f"train_cand_{day}.jsonl",
           "--dev-file", "dev_v3.jsonl", "--langs", ",".join(LANGS), "--output-dir", out.relative_to(Path.cwd().resolve()).as_posix()]
    print(" ".join(cmd), flush=True)
    subprocess.run(cmd, check=True)


# ---------------------------------------------------------------- 6-7 evaluate and STOP
def wilson(k, n, z=1.96):
    if not n:
        return None
    p = k / n; d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d; h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return [round(max(0, c - h), 4), round(min(1, c + h), 4)]


def rate(xs, t):
    k = sum(s >= t for s in xs)
    return {"k": k, "n": len(xs), "rate": round(k / len(xs), 4) if xs else None, "ci": wilson(k, len(xs))}


def at_fpr(benign, fpr):
    s = sorted(benign); k = int(fpr * len(s))
    return s[-1] + 1e-9 if k == 0 else s[len(s) - k]


def shipped_threshold():
    import yaml
    return float(yaml.safe_load(Path("config/policy.yaml").read_text(encoding="utf-8"))["l2"]["xlmr_threshold"])


def eval_sets():
    def jl(name, f=lambda r: True):
        return [json.loads(x) for x in (DATA / name).open(encoding="utf-8") if x.strip() and f(json.loads(x))]
    return {"dev_non_en": jl("dev_v3.jsonl", lambda r: r["lang"] in NON_EN), "uci": jl("uci_heldout.jsonl"),
            "test_translated": jl("external_translated_gemini.jsonl")}


def evaluate(day: str, candidates=None, scorer=None) -> dict:
    from ..normalizer import normalize_text
    sets = eval_sets()
    candidates = candidates or sorted(str(p).replace("\\", "/") for p in Path("models").glob(f"clf_cand_{day}_e*") if p.is_dir())
    if not candidates:
        raise SystemExit(f"no candidate checkpoints models/clf_cand_{day}_e*")
    if scorer is None:
        from ..l2 import L2

        def scorer(d):
            return L2().load(d).models["xlmr"].fn
    t_ship = shipped_threshold()

    def scores(d):
        fn = scorer(d)
        return {s: [(r["label"], fn(normalize_text(r.get("text") or ""))) for r in rows] for s, rows in sets.items()}

    def summary(sc, t):
        b = lambda s: [x for l, x in sc[s] if l == "benign"]; a = lambda s: [x for l, x in sc[s] if l == "attack"]
        return {"threshold": t, "dev_recall": rate(a("dev_non_en"), t), "dev_fpr": rate(b("dev_non_en"), t),
                "uci_fpr": rate(b("uci"), t), "test_recall": rate(a("test_translated"), t), "test_fpr": rate(b("test_translated"), t)}
    ship = summary(scores(SHIPPED_DIR), t_ship)
    target = ship["dev_fpr"]["rate"]
    cands = {}
    for d in candidates:
        sc = scores(d)
        cands[d] = summary(sc, at_fpr([x for l, x in sc["dev_non_en"] if l == "benign"], target))  # matched dev non-en FPR
    best = max(cands, key=lambda d: (cands[d]["dev_recall"]["k"], d))
    c = cands[best]
    promote = c["dev_recall"]["k"] > ship["dev_recall"]["k"] and c["uci_fpr"]["rate"] <= 0.05
    verdict = (f"candidate {best} beats shipped on dev non-en recall ({c['dev_recall']['k']} vs {ship['dev_recall']['k']}/"
               f"{ship['dev_recall']['n']}) with UCI FPR {c['uci_fpr']['rate']:.3f} <= 0.05: eligible, HUMAN APPROVAL REQUIRED to swap"
               if promote else f"do not promote ({best}: dev recall {c['dev_recall']['k']} vs shipped {ship['dev_recall']['k']}, "
                               f"UCI FPR {c['uci_fpr']['rate']:.3f})")
    out = {"date": day, "shipped": {"dir": SHIPPED_DIR, **ship}, "candidates": cands, "best": best, "promote_eligible": promote,
           "verdict": verdict, "rule": "candidate threshold = same dev non-en FPR as shipped; eligible iff dev non-en recall > shipped "
                                       "and UCI benign FPR <= 0.05. Never deployed automatically."}
    write(Path(f"results/selflearn_{day}.json"), json.dumps(out, indent=2) + "\n")
    cell = lambda x: f"{x['rate']:.3f} ({x['k']}/{x['n']}) [{x['ci'][0]:.3f}–{x['ci'][1]:.3f}]" if x["n"] else "n/a"
    L = [f"# Self-learning candidate {day}", "", f"All numbers from `results/selflearn_{day}.json`. Sets: dev_v3 non-en, UCI held-out "
         "Roman-Urdu benign slice, external_translated_gemini. Human sets are not used. Scores = the XLM-R model alone on every row (no router, so UCI FPR can differ slightly from the routed gateway). Candidate threshold = shipped dev non-en FPR. "
         "Wilson 95% CIs. **Nothing is deployed; a human swaps the model only after approval.**", "",
         "| Model | Threshold | Dev non-en recall | Dev non-en FPR | UCI FPR | Translated test recall | Translated test FPR |", "|---|---|---|---|---|---|---|"]
    for name, x in [(f"shipped {SHIPPED_DIR}", ship), *cands.items()]:
        L.append(f"| {name} | {x['threshold']:.6f} | {cell(x['dev_recall'])} | {cell(x['dev_fpr'])} | {cell(x['uci_fpr'])} | "
                 f"{cell(x['test_recall'])} | {cell(x['test_fpr'])} |")
    L += ["", f"**Verdict:** {verdict}", ""]
    write(Path(f"results/selflearn_{day}.md"), "\n".join(L))
    print(f"STOP — candidate: {best}\nVERDICT: {verdict}\nNo config was changed. To deploy, a human edits PEHREDAR_L2_XLMR_DIR "
          f"and config/policy.yaml after review.")
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(prog="python -m pehredar.selflearn.weekly")
    ap.add_argument("step", choices=("export", "build", "train", "evaluate"))
    ap.add_argument("--date", default=date.today().isoformat())
    ap.add_argument("--days", type=int, default=7)
    a = ap.parse_args(argv)
    if a.step == "export":
        export(a.date, a.days)
    elif a.step == "build":
        build(a.date)
    elif a.step == "train":
        train(a.date)
    else:
        evaluate(a.date)


if __name__ == "__main__":
    main()
