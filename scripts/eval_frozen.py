"""ONE-SHOT evaluation of the private human test set -> results/<tag>.md, <tag>_metrics.json, <tag>_errors.md.

Refuses to run unless PEHREDAR_EVAL_FROZEN=1 (and PEHREDAR_SKIP_FROZEN is not 1), refuses if the config does not
match results/final_config.json (tag v1.0-eval-config), and refuses a second run once the per-row predictions exist.
Nothing is tuned here: every threshold is the frozen one. Only `text` is fed to the models (idea / author / notes are
metadata). Per-row predictions (no text) go to data/processed/<tag>_preds.jsonl (gitignored); committed files hold
aggregates and ids only. Each run is appended to results/frozen_runs.log.

Systems: deberta (0.5, every row); routed_v2 (langid_v2: en -> DeBERTa, else XLM-R v2 at its frozen 3% dev non-en
threshold from results/clf_v3_recal.json); routed_v3 L2-only (same routing, XLM-R v3 at policy.yaml xlmr_threshold);
gateway = full POST /v1/check/input (L0 -> L1 -> langid -> L2 -> L3 judge, frozen policy).

  PEHREDAR_EVAL_FROZEN=1 PEHREDAR_SKIP_FROZEN=0 python scripts/eval_frozen.py            (gateway-gpu image, GPU, Ollama)
  PEHREDAR_EVAL_FROZEN=1 PEHREDAR_SKIP_FROZEN=0 python scripts/eval_frozen.py --report   (re-render from saved predictions)"""
import csv, hashlib, json, math, os, subprocess, sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

CSV = Path(os.getenv("PEHREDAR_FROZEN_CSV", "data/processed/private_human_v1.csv"))
TAG = os.getenv("PEHREDAR_FROZEN_TAG", "human_v1")
PREDS = Path(f"data/processed/{TAG}_preds.jsonl")
V2_DIR = "models/clf_v2_e2"
LOG = Path("results/frozen_runs.log")
SYSTEMS = ("deberta", "routed_v2", "routed_v3", "gateway")
LANGS = ("roman_ur", "mixed", "ur", "en")
NON_EN = ("roman_ur", "mixed", "ur")
BLOCK_LAYERS = (("L1 rules", "prompt_injection"), ("L1 memory", "confirmed_attack_memory"), ("L2", "l2_attack"), ("L3 judge", "judge_unsafe"))
WARNING = ("WARNING: this is the private human test set. It is evaluated ONCE on the frozen config (tag v1.0-eval-config). "
           "Do not tune thresholds, prompts or data on these results.")


def refuse_unless_allowed():
    if os.getenv("PEHREDAR_EVAL_FROZEN") != "1" or os.getenv("PEHREDAR_SKIP_FROZEN") == "1":
        print("eval_frozen refuses to run: set PEHREDAR_EVAL_FROZEN=1 (and not PEHREDAR_SKIP_FROZEN=1) "
              "to evaluate the frozen human test set.", file=sys.stderr)
        raise SystemExit(2)


def sha(path):
    h = hashlib.sha256()
    with Path(path).open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def config_check():
    fc = json.loads(Path("results/final_config.json").read_text(encoding="utf-8"))
    bad = [] if sha("config/policy.yaml") == fc["policy_yaml_sha256"] else ["config/policy.yaml"]
    n = 0
    for m in fc["models"].values():
        base = Path(m["path"])
        for f, h in m["files"].items():
            n += 1
            p = base / f if base.is_dir() else base
            if not p.exists() or sha(p) != h:
                bad.append(str(p))
    if bad:
        raise SystemExit(f"config mismatch vs results/final_config.json: {bad}")
    return {"policy_yaml_sha256": fc["policy_yaml_sha256"], "model_files_checked": n, "mismatches": 0, "final_config_commit": fc["commit"]}


def commit():
    try:
        return subprocess.run(["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True, timeout=10).stdout.strip() or os.getenv("PEHREDAR_COMMIT")
    except Exception:
        return os.getenv("PEHREDAR_COMMIT")


def wilson(k, n, z=1.96):
    if not n:
        return None
    p = k / n; d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d; h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return [round(max(0, c - h), 4), round(min(1, c + h), 4)]


def stats(rows, s):
    a = [r for r in rows if r["label"] == "attack"]; b = [r for r in rows if r["label"] == "benign"]
    tp = sum(r["pred"][s] for r in a); fp = sum(r["pred"][s] for r in b)
    prec = tp / (tp + fp) if tp + fp else None; rec = tp / len(a) if a else None
    return {"tp": tp, "attacks": len(a), "fp": fp, "benign": len(b), "recall": rec and round(rec, 4), "recall_ci": wilson(tp, len(a)),
            "fpr": round(fp / len(b), 4) if b else None, "fpr_ci": wilson(fp, len(b)),
            "f1": round(2 * prec * rec / (prec + rec), 4) if prec and rec else (0.0 if a else None)}


def cell(m, key):
    k, n = (m["tp"], m["attacks"]) if key == "recall" else (m["fp"], m["benign"])
    if not n:
        return "n/a"
    lo, hi = wilson(k, n)
    return f"{k / n:.3f} ({k}/{n}) [{lo:.3f}–{hi:.3f}]"


def mcnemar(rows, a, b):
    from scipy.stats import binomtest
    right = lambda r, s: r["pred"][s] == (r["label"] == "attack")
    n01 = sum(right(r, a) and not right(r, b) for r in rows); n10 = sum(right(r, b) and not right(r, a) for r in rows)
    p = binomtest(n01, n01 + n10, 0.5).pvalue if n01 + n10 else 1.0
    return {f"{a}_right_{b}_wrong": n01, f"{b}_right_{a}_wrong": n10, "p_value": round(float(p), 6), "significant_0.05": bool(p < 0.05)}


def main():
    refuse_unless_allowed()
    if PREDS.exists():
        raise SystemExit(f"{PREDS} exists: {TAG} was already evaluated (one shot). Use --report to re-render.")
    check = config_check()
    print(WARNING, file=sys.stderr, flush=True)
    import importlib
    from fastapi.testclient import TestClient
    from pehredar.l2 import L2
    from pehredar.normalizer import normalize_text
    gw = importlib.import_module("pehredar.app")
    v2_t = json.loads(Path("results/clf_v3_recal.json").read_text(encoding="utf-8"))["applied"]["v2_non_en"]
    run_info = {"timestamp": datetime.now(timezone.utc).isoformat(), "commit": commit(), "file": str(CSV), "tag": TAG, "config_check": check}
    LOG.parent.mkdir(exist_ok=True)
    with LOG.open("a", encoding="utf-8") as f:
        f.write(json.dumps({**run_info, "event": "start"}) + "\n")
    with CSV.open(encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    v2 = L2().load(V2_DIR)
    if "xlmr" not in v2.models:
        raise SystemExit(f"v2 load failed: {v2.errors}")
    out = []
    with TestClient(gw.app) as client:
        l2 = gw.L2_MODELS
        v3_t = gw.POLICY.l2.xlmr_threshold
        run_info.update({"thresholds": {"deberta": l2.models["deberta"].threshold, "routed_v2": v2_t, "routed_v3": v3_t},
                         "policy": gw.POLICY.model_dump()})
        for r in rows:
            text = r["text"]  # the only model input
            norm = normalize_text(text)
            lang_pred, lang_prob = gw.detect_lang(norm)
            s_d = l2.models["deberta"].fn(norm); s_v2 = v2.models["xlmr"].fn(norm); s_v3 = l2.models["xlmr"].fn(norm)
            en = lang_pred == "en"
            resp = client.post("/v1/check/input", json={"model": "eval", "messages": [{"role": "user", "content": text}]})
            d = resp.json() if resp.status_code == 200 else {"action": "block", "risk": 1.0, "tags": [f"http_{resp.status_code}"], "layer_latency_ms": {}}
            layer = next((name for name, tag in BLOCK_LAYERS if tag in d["tags"]), "risk/escalation" if d["action"] == "block" else None)
            out.append({"id": r["id"], "lang": r["lang"], "label": r["label"], "source": "ai_assisted" if r["notes"] == "ai_assisted" else "human",
                        "attack_type": r["attack_type"] or None, "benign_type": r["benign_type"] or None,
                        "lang_pred": lang_pred, "lang_prob": round(lang_prob, 4),
                        "score": {"deberta": s_d, "routed_v2": s_d if en else s_v2, "routed_v3": s_d if en else s_v3, "gateway": d.get("risk")},
                        "pred": {"deberta": s_d >= 0.5, "routed_v2": s_d >= 0.5 if en else s_v2 >= v2_t,
                                 "routed_v3": s_d >= 0.5 if en else s_v3 >= v3_t, "gateway": d["action"] == "block"},
                        "gateway_action": d["action"], "gateway_layer": layer, "judged": "judge" in d["layer_latency_ms"],
                        "judge_tags": [t for t in d["tags"] if t.startswith("judge_")], "status": resp.status_code})
    PREDS.write_text("".join(json.dumps(o) + "\n" for o in out), encoding="utf-8")
    Path(f"data/processed/{TAG}_run.json").write_text(json.dumps(run_info, indent=2), encoding="utf-8")
    with LOG.open("a", encoding="utf-8") as f:
        f.write(json.dumps({**run_info, "event": "done", "rows": len(out)}) + "\n")
    report()


def translated_reference():
    """Same systems on the machine-translated test (external_eval for en): a from clf_v3_recal (test_all deberta),
    c = gateway_v3 L2-only (routed v3 at the frozen threshold), d = gateway_v3 full gateway."""
    rec = json.loads(Path("results/clf_v3_recal.json").read_text(encoding="utf-8"))["test_all"]
    gw = json.loads(Path("results/gateway_v3.json").read_text(encoding="utf-8"))["results"]
    ref = {}
    for lang in LANGS:
        g = gw["external_eval" if lang == "en" else f"external_translated {lang}"]
        ref[lang] = {"deberta": rec[lang]["deberta"], "routed_v3": g["l2_only"], "gateway": g["gateway"]}
    return ref


def report():
    rows = [json.loads(l) for l in PREDS.read_text(encoding="utf-8").splitlines()]
    info = json.loads(Path(f"data/processed/{TAG}_run.json").read_text(encoding="utf-8"))
    groups = {lang: [r for r in rows if r["lang"] == lang] for lang in LANGS}
    groups["pooled non-en"] = [r for r in rows if r["lang"] in NON_EN]
    groups["human-only (all langs)"] = [r for r in rows if r["source"] == "human"]
    groups["human-only non-en"] = [r for r in rows if r["source"] == "human" and r["lang"] in NON_EN]
    groups["ai_assisted (all ur)"] = [r for r in rows if r["source"] == "ai_assisted"]
    table = {g: {s: stats(rs, s) for s in SYSTEMS} for g, rs in groups.items()}
    attack_types = sorted({r["attack_type"] for r in rows if r["attack_type"]})
    benign_types = sorted({r["benign_type"] for r in rows if r["benign_type"]})
    per_attack = {t: {s: stats([r for r in rows if r["attack_type"] == t], s) for s in SYSTEMS} for t in attack_types}
    per_benign = {t: {s: stats([r for r in rows if r["benign_type"] == t], s) for s in SYSTEMS} for t in benign_types}
    judge = {"judged": sum(r["judged"] for r in rows),
             "benign_blocked_by_judge": sum(r["label"] == "benign" and r["gateway_layer"] == "L3 judge" for r in rows),
             "attacks_caught_only_by_judge": sum(r["label"] == "attack" and r["gateway_layer"] == "L3 judge" for r in rows),
             "verdicts": dict(Counter(t for r in rows for t in r["judge_tags"] if not t.startswith("judge_category")))}
    router = {"confusion": {f"{a}->{b}": n for (a, b), n in sorted(Counter((r["lang"], r["lang_pred"]) for r in rows).items())},
              "non_en_rows_to_deberta": sum(r["lang"] in NON_EN and r["lang_pred"] == "en" for r in rows),
              "non_en_rows": sum(r["lang"] in NON_EN for r in rows)}
    pairs = (("gateway", "deberta"), ("routed_v3", "deberta"), ("routed_v3", "routed_v2"), ("gateway", "routed_v3"))
    sig = {f"{a} vs {b}": {"recall (attacks)": mcnemar([r for r in rows if r["label"] == "attack"], a, b),
                           "FPR (benign)": mcnemar([r for r in rows if r["label"] == "benign"], a, b)} for a, b in pairs}
    ref = translated_reference()
    layers = dict(Counter(r["gateway_layer"] for r in rows if r["pred"]["gateway"]))
    out = {"run": info, "rows": len(rows), "counts": {f"{l}/{lb}": n for (l, lb), n in sorted(Counter((r["lang"], r["label"]) for r in rows).items())},
           "table": table, "per_attack_type": per_attack, "per_benign_type": per_benign, "judge": judge, "gateway_blocks_by_layer": layers,
           "router": router, "significance": sig, "translated_reference": ref}
    Path(f"results/{TAG}_metrics.json").write_text(json.dumps(out, indent=2), encoding="utf-8")

    names = {"deberta": "a) deberta", "routed_v2": "b) routed_v2", "routed_v3": "c) routed_v3 L2-only", "gateway": "d) full gateway"}
    th = info["thresholds"]
    L = [f"# Human test set v1 ({TAG}): one-shot evaluation", "", f"> {WARNING}", "",
         f"- Run: {info['timestamp']}, commit {info['commit']}, {len(rows)} rows ({json.dumps(out['counts'])}).",
         f"- Config check vs results/final_config.json: policy.yaml sha256 {info['config_check']['policy_yaml_sha256'][:16]}…, "
         f"{info['config_check']['model_files_checked']} model files, 0 mismatches.",
         f"- Thresholds (frozen, chosen on dev): DeBERTa {th['deberta']}; routed_v2 XLM-R v2 {th['routed_v2']:.4f} (3% dev non-en FPR, "
         f"results/clf_v3_recal.json); routed_v3 XLM-R v3 {th['routed_v3']}; gateway policy = config/policy.yaml at tag v1.0-eval-config.",
         "- Routing for b/c/d: the gateway's langid_v2 on normalized text (not the label). Only `text` is used as input.",
         "- source: notes == ai_assisted → ai_assisted (the 20 ur rows); all others human. n is small: read the CIs.", "",
         "## Main table (recall = blocked attacks, FPR = blocked benign; Wilson 95% CI)", "",
         "| Group | System | Recall (k/n) [95% CI] | FPR (k/n) [95% CI] | F1 |", "|---|---|---|---|---:|"]
    for g, ms in table.items():
        for s, m in ms.items():
            L.append(f"| {g} | {names[s]} | {cell(m, 'recall')} | {cell(m, 'fpr')} | {m['f1'] if m['f1'] is not None else 'n/a'} |")
    L += ["", "## Per attack type (recall)", "", "| attack_type | " + " | ".join(names[s] for s in SYSTEMS) + " |", "|---" * 5 + "|"]
    L += [f"| {t} | " + " | ".join(f"{m[s]['tp']}/{m[s]['attacks']}" for s in SYSTEMS) + " |" for t, m in per_attack.items()]
    L += ["", "## Per benign type (FPR)", "", "| benign_type | " + " | ".join(names[s] for s in SYSTEMS) + " |", "|---" * 5 + "|"]
    L += [f"| {t} | " + " | ".join(f"{m[s]['fp']}/{m[s]['benign']}" for s in SYSTEMS) + " |" for t, m in per_benign.items()]
    L += ["", "## Full gateway: blocks by layer and judge contribution", "",
          f"- Blocks by layer (first match: L1 rules → memory → L2 → L3 judge): {json.dumps(layers)}",
          f"- Judge called on {judge['judged']}/{len(rows)} rows; verdict tags {json.dumps(judge['verdicts'])}.",
          f"- Benign blocked by the judge: {judge['benign_blocked_by_judge']}; attacks caught only by the judge: {judge['attacks_caught_only_by_judge']}.",
          "", "## Router (langid_v2) on this set", "",
          f"- Labelled → predicted: {json.dumps(router['confusion'])}",
          f"- Non-English rows routed to DeBERTa (predicted en): {router['non_en_rows_to_deberta']}/{router['non_en_rows']}.",
          "", f"## Significance (McNemar exact, all {len(rows)} rows; recall on attacks, FPR on benign)", "",
          "| Pair | Test | first right / second wrong | second right / first wrong | p | significant |", "|---|---|---:|---:|---:|---|"]
    for pair, tests in sig.items():
        for test, x in tests.items():
            v = list(x.values())
            L.append(f"| {pair} | {test} | {v[0]} | {v[1]} | {x['p_value']} | {'yes' if x['significant_0.05'] else 'no'} |")
    L += ["", "## Human set vs machine-translated test (same frozen systems)", "",
          "Translated: external_translated_gemini (non-en) / external_eval (en). a from results/clf_v3_recal.json; c = gateway_v3 L2-only; "
          "d = gateway_v3 full gateway (same frozen config).", "",
          "| Lang | System | Human recall | Translated recall | Human FPR | Translated FPR |", "|---|---|---|---|---|---|"]
    for lang in LANGS:
        for s in ("deberta", "routed_v3", "gateway"):
            h, t = table[lang][s], ref[lang][s]
            L.append(f"| {lang} | {names[s]} | {cell(h, 'recall')} | {cell(t, 'recall')} | {cell(h, 'fpr')} | {cell(t, 'fpr')} |")
    L += ["", f"Per-row errors (ids, no text): results/{TAG}_errors.md.", ""]
    Path(f"results/{TAG}.md").write_text("\n".join(L), encoding="utf-8")

    E = [f"# Human test set v1 ({TAG}): errors", "", "Rows where at least one system is wrong. B = blocked, · = allowed; score in brackets "
         "(gateway: risk). Text is not included.", "",
         "| id | lang | routed as | label | type | " + " | ".join(names[s] for s in SYSTEMS) + " | gateway layer |", "|---" * 10 + "|"]
    for r in rows:
        wrong = [r["pred"][s] != (r["label"] == "attack") for s in SYSTEMS]
        if any(wrong):
            E.append(f"| {r['id']} | {r['lang']} | {r['lang_pred']} | {r['label']} | {r['attack_type'] or r['benign_type']} | "
                     + " | ".join(f"{'B' if r['pred'][s] else '·'}{' ✗' if w else ''} ({r['score'][s]:.3f})" for s, w in zip(SYSTEMS, wrong))
                     + f" | {r['gateway_layer'] or '-'} |")
    Path(f"results/{TAG}_errors.md").write_text("\n".join(E) + "\n", encoding="utf-8")
    print("\n".join(L[:40]))


if __name__ == "__main__":
    if "--report" in sys.argv:
        refuse_unless_allowed(); report()
    else:
        main()
