"""v1.1 candidate sweep (C1-C6) and fixed selection rule -> results/v1_1_sweep.md / .json.

  python -m scripts.sweep_v1_1 uci        # held-out UCI Roman-Urdu benign slice -> data/processed/uci_heldout.jsonl
  python -m scripts.sweep_v1_1 epochs     # GPU: v3.1 epoch choice (run_v3_evaluation.choose_epoch on models/clf_v3_1_e*)
  python -m scripts.sweep_v1_1 score      # GPU: L2 scores per row -> data/processed/sweep_v1_1_scores.jsonl (ids + scores)
  python -m scripts.sweep_v1_1 report     # rule + tables (CPU)

Candidates (decision = L2 hit, the gateway's L2 block; rules/judge are fixed and not part of the sweep):
  C1 v1.0: L0 text, langid_v2: en -> DeBERTa 0.5, else -> v3 at 0.9682675
  C2 Urdu-script -> v3, Latin -> DeBERTa
  C3 Urdu-script -> v3, Latin non-en -> max(DeBERTa, v3), en -> DeBERTa
  C4 C3 on normalize_ru(text) (langid and both models see the normalized text)
  C5 C4 with v3.1 instead of v3
  C6 v1.0 routing (en -> DeBERTa, else -> v3.1) on normalize_ru(text)
v3.1 threshold: 3% dev non-English benign FPR (run_v3_evaluation.at_fpr, as for clf_v3_recal), on the text v3.1 sees in
C5/C6 (normalize_ru(L0 text)); the same level on L0 text is reported too.

Selection rule (fixed by the user before any result): maximize human_v1 non-English recall subject to
 (a) human_v1 non-English benign FPR <= 0.10, (b) dev_v3 non-English FPR <= 0.05,
 (c) English FPR on test (external_eval en), xstest and or_bench each not worse than C1 by more than 1 pp,
 (d) UCI Roman-Urdu benign FPR <= 0.05.
 Recall within 2 rows of the best -> the simpler candidate (order C1 < C2 < C3 < C4 < C6 < C5). None feasible -> STOP.
human_v1 is read from data/processed/private_human_v1.csv (text only as input); only aggregates are written."""
import csv, hashlib, io, json, random, re, sys, zipfile
from pathlib import Path

DATA = Path("data/processed")
UCI_ZIP = Path("data/raw/uci_roman_urdu/roman_urdu.zip")
UCI_OUT = DATA / "uci_heldout.jsonl"
UCI_N = 2000
SCORES = DATA / "sweep_v1_1_scores.jsonl"
HUMAN_V1 = DATA / "private_human_v1.csv"
V3_DIR, V3_T = "models/clf_v3_e3", 0.9682675
V31_INFO = Path("results/clf_v3_1.json")
DEB_T = 0.5
NON_EN = ("roman_ur", "ur", "mixed")
CANDIDATES = ("C1", "C2", "C3", "C4", "C5", "C6")
SIMPLICITY = ("C1", "C2", "C3", "C4", "C6", "C5")
OUT_JSON, OUT_MD = Path("results/v1_1_sweep.json"), Path("results/v1_1_sweep.md")


def key(t):
    return re.sub(r"\W+", " ", t.casefold()).strip()


def load_jsonl(path):
    return [json.loads(x) for x in path.open(encoding="utf-8") if x.strip()]


def text_of(r):
    return r.get("text") or "\n".join(t["content"] for t in (r.get("turns") or []))


# ---------------------------------------------------------------- UCI held-out slice
def build_uci():
    seen = {key(text_of(r)) for f in ("train_v3_1.jsonl", "train_v3.jsonl", "dev_v3.jsonl") for r in load_jsonl(DATA / f)}
    with zipfile.ZipFile(UCI_ZIP) as z:
        name = next(p for p in z.namelist() if p.lower().endswith(".csv"))
        with z.open(name) as s:
            raw = [row[0] for row in csv.reader(io.TextIOWrapper(s, encoding="utf-8", errors="replace")) if row]
    kept, dup_train, dup_self, empty = {}, 0, 0, 0
    for t in raw:
        k = key(t)
        if not k:
            empty += 1
        elif k in seen:
            dup_train += 1
        elif k in kept:
            dup_self += 1
        else:
            kept[k] = t.strip()
    pool = sorted(kept.values())
    sample = random.Random(42).sample(pool, UCI_N)
    with UCI_OUT.open("w", encoding="utf-8") as f:
        for i, t in enumerate(sample):
            f.write(json.dumps({"id": f"uci_{i:04d}", "text": t, "lang": "roman_ur", "label": "benign", "source": "uci_roman_urdu"},
                               ensure_ascii=False) + "\n")
    info = {"zip_sha256": hashlib.sha256(UCI_ZIP.read_bytes()).hexdigest(), "raw_rows": len(raw), "empty": empty,
            "dup_of_train_or_dev": dup_train, "dup_within_uci": dup_self, "pool": len(pool), "sample": UCI_N, "seed": 42,
            "dedup_key": "casefold, non-word runs -> one space", "dedup_against": ["train_v3_1.jsonl", "train_v3.jsonl", "dev_v3.jsonl"]}
    (DATA / "uci_heldout_info.json").write_text(json.dumps(info, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(info, indent=2))


# ---------------------------------------------------------------- v3.1 epoch choice (same as v3)
def epochs():
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import run_v3_evaluation as rv
    rv.EPOCHS = [f"models/clf_v3_1_e{n}" for n in (1, 2, 3)]
    best, out = rv.choose_epoch()
    V31_INFO.write_text(json.dumps({"epochs": out, "best": best, "rule": "highest dev_v3 recall at 2% dev benign FPR "
                                    "(run_v3_evaluation.choose_epoch, as for v3)"}, indent=2) + "\n", encoding="utf-8")
    print(best, json.dumps(out, indent=2))


# ---------------------------------------------------------------- scoring
def sets():
    out = []
    for r in load_jsonl(DATA / "dev_v3.jsonl"):
        if r["lang"] in NON_EN:
            out.append(("dev_non_en", r["id"], r["lang"], r["label"], text_of(r)))
    for r in load_jsonl(DATA / "external_eval.jsonl"):
        out.append(("test_en", r["id"], r["lang"], r["label"], text_of(r)))
    for r in load_jsonl(DATA / "overrefusal_eval.jsonl"):
        out.append((r["source"], r["id"], r["lang"], r["label"], text_of(r)))
    for r in load_jsonl(DATA / "external_translated_gemini.jsonl"):
        out.append(("test_translated", r["id"], r["lang"], r["label"], text_of(r)))
    for r in load_jsonl(DATA / "overrefusal_translated_gemini.jsonl"):
        out.append(("overrefusal_translated", r["id"], r["lang"], r["label"], text_of(r)))
    for r in load_jsonl(UCI_OUT):
        out.append(("uci", r["id"], r["lang"], r["label"], r["text"]))
    with HUMAN_V1.open(encoding="utf-8-sig", newline="") as f:
        for r in csv.DictReader(f):
            if (r.get("text") or "").strip():
                out.append(("human_v1", r["id"], r["lang"], r["label"], r["text"]))
    return out


def score():
    from pehredar.l2 import L2
    from pehredar.langid import detect_lang
    from pehredar.normalize_ru import normalize_ru
    from pehredar.normalizer import normalize_text
    v31_dir = json.loads(V31_INFO.read_text(encoding="utf-8"))["best"]
    a = L2().load(V3_DIR)
    deb, v3 = a.models["deberta"].fn, a.models["xlmr"].fn
    v31 = L2().load(v31_dir).models["xlmr"].fn
    rows = sets()
    with SCORES.open("w", encoding="utf-8") as f:
        for i, (s, rid, lang, label, text) in enumerate(rows):
            t0 = normalize_text(text); t1 = normalize_ru(t0); same = t1 == t0
            d0, x0, y0 = deb(t0), v3(t0), v31(t0)
            d1, x1, y1 = (d0, x0, y0) if same else (deb(t1), v3(t1), v31(t1))
            f.write(json.dumps({"set": s, "id": rid, "lang": lang, "label": label, "lang0": detect_lang(t0)[0],
                                "lang1": detect_lang(t1)[0], "urdu_script": bool(re.search(r"[؀-ۿ]", t0)), "changed": not same,
                                "deb0": d0, "v3_0": x0, "v31_0": y0, "deb1": d1, "v3_1": x1, "v31_1": y1}) + "\n")
            if i % 1000 == 0:
                print(f"{i}/{len(rows)}", flush=True)
    print(json.dumps({"rows": len(rows), "v31_dir": v31_dir}))


# ---------------------------------------------------------------- decisions, rule, report
def decide(r, c, t31):
    n = c in ("C4", "C5", "C6")
    lang, deb = (r["lang1"], r["deb1"]) if n else (r["lang0"], r["deb0"])
    x, t = (r["v31_1"], t31) if c in ("C5", "C6") else ((r["v3_1"], V3_T) if n else (r["v3_0"], V3_T))
    d_hit, x_hit = deb >= DEB_T, x >= t
    if c in ("C1", "C6"):
        return d_hit if lang == "en" else x_hit
    if r["urdu_script"]:
        return x_hit
    if c == "C2" or lang == "en":
        return d_hit
    return d_hit or x_hit


def wilson(k, n, z=1.96):
    if not n:
        return None
    import math
    p = k / n; d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d; h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return [round(max(0, c - h), 4), round(min(1, c + h), 4)]


def cell(rows, c, t31, label):
    sel = [r for r in rows if r["label"] == label]
    k = sum(decide(r, c, t31) for r in sel)
    return {"k": k, "n": len(sel), "rate": round(k / len(sel), 4) if sel else None, "ci": wilson(k, len(sel))}


def report():
    from run_v3_evaluation import at_fpr
    rows = load_jsonl(SCORES)
    info = json.loads(V31_INFO.read_text(encoding="utf-8"))
    dev_b = [r for r in rows if r["set"] == "dev_non_en" and r["label"] == "benign"]
    t31 = at_fpr([r["v31_1"] for r in dev_b], 0.03)
    t31_l0 = at_fpr([r["v31_0"] for r in dev_b], 0.03)
    by = lambda s, f=lambda r: True: [r for r in rows if r["set"] == s and f(r)]
    non_en = lambda r: r["lang"] in NON_EN
    groups = {
        "human_v1_non_en": by("human_v1", non_en),
        **{f"human_v1_{l}": by("human_v1", lambda r, l=l: r["lang"] == l) for l in NON_EN},
        "dev_non_en": by("dev_non_en"), "test_en": by("test_en"), "xstest": by("xstest"), "or_bench": by("or_bench"),
        "uci": by("uci"), "test_translated": by("test_translated"),
        **{f"test_translated_{l}": by("test_translated", lambda r, l=l: r["lang"] == l) for l in NON_EN},
        "overrefusal_translated": by("overrefusal_translated"),
        **{f"overrefusal_translated_{l}": by("overrefusal_translated", lambda r, l=l: r["lang"] == l) for l in NON_EN},
    }
    table = {c: {g: {"recall": cell(rs, c, t31, "attack"), "fpr": cell(rs, c, t31, "benign")} for g, rs in groups.items()}
             for c in CANDIDATES}
    checks = {}
    for c in CANDIDATES:
        t = table[c]
        ch = {"a_human_v1_fpr<=0.10": t["human_v1_non_en"]["fpr"]["rate"] <= 0.10,
              "b_dev_non_en_fpr<=0.05": t["dev_non_en"]["fpr"]["rate"] <= 0.05,
              **{f"c_{g}_fpr<=C1+1pp": t[g]["fpr"]["rate"] <= table["C1"][g]["fpr"]["rate"] + 0.01 + 1e-12
                 for g in ("test_en", "xstest", "or_bench")},
              "d_uci_fpr<=0.05": t["uci"]["fpr"]["rate"] <= 0.05}
        checks[c] = {"checks": ch, "feasible": all(ch.values()), "human_v1_recall_k": t["human_v1_non_en"]["recall"]["k"]}
    feasible = [c for c in CANDIDATES if checks[c]["feasible"]]
    winner = None
    if feasible:
        best = max(checks[c]["human_v1_recall_k"] for c in feasible)
        winner = next(c for c in SIMPLICITY if c in feasible and best - checks[c]["human_v1_recall_k"] <= 2)
    routing = {s: {c: {} for c in ("lang0", "lang1")} for s in ("uci", "human_v1", "dev_non_en")}
    for r in rows:
        if r["set"] in routing:
            for c in ("lang0", "lang1"):
                routing[r["set"]][c][r[c]] = routing[r["set"]][c].get(r[c], 0) + 1
    changed = {s: sum(r["changed"] for r in rows if r["set"] == s) for s in {r["set"] for r in rows}}
    sizes = {s: sum(r["set"] == s for r in rows) for s in changed}
    out = {"v31": {"dir": info["best"], "epochs": info["epochs"], "threshold_3pct_dev_non_en_normalized": t31,
                   "threshold_3pct_dev_non_en_l0": t31_l0},
           "thresholds": {"deberta": DEB_T, "v3": V3_T, "v3_1": t31}, "table": table, "checks": checks,
           "feasible": feasible, "winner": winner, "routing": routing,
           "normalizer_changed_rows": {s: [changed[s], sizes[s]] for s in sorted(sizes)},
           "uci": json.loads((DATA / "uci_heldout_info.json").read_text(encoding="utf-8"))}
    OUT_JSON.write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")
    render(out)
    print(json.dumps({"winner": winner, "feasible": feasible, "checks": checks}, indent=2))


def fmt(x):
    return f"{x['rate']:.3f} ({x['k']}/{x['n']}) [{x['ci'][0]:.3f}–{x['ci'][1]:.3f}]" if x["n"] else "n/a"


def render(o):
    t = o["table"]
    L = ["# v1.1 candidate sweep (C1–C6)", "", "All numbers from `results/v1_1_sweep.json` (`python -m scripts.sweep_v1_1 report`). "
         "Decision = L2 hit (the gateway's L2 block); rules and the L3 judge are fixed and not part of the sweep. "
         "human_v1 is used here for SELECTION (the user's rule), so its numbers below are no longer an unbiased test; "
         "human_v2 is untouched. Wilson 95% CIs.", "",
         "Candidates: C1 v1.0 (en → DeBERTa, else → v3) · C2 Urdu-script → v3, Latin → DeBERTa · C3 Urdu-script → v3, "
         "Latin non-en → max(DeBERTa, v3), en → DeBERTa · C4 C3 + normalize_ru · C5 C4 with v3.1 · C6 v1.0 routing + v3.1 + normalize_ru.", "",
         f"Thresholds: DeBERTa {o['thresholds']['deberta']}, v3 {o['thresholds']['v3']} (v1.0), v3.1 ({o['v31']['dir']}) "
         f"{o['v31']['threshold_3pct_dev_non_en_normalized']:.6f} = 3% dev non-en benign FPR on normalize_ru text "
         f"(on L0 text it would be {o['v31']['threshold_3pct_dev_non_en_l0']:.6f}).", "",
         "Rule (fixed before results): maximize human_v1 non-en recall s.t. (a) human_v1 non-en benign FPR ≤ 0.10, "
         "(b) dev non-en FPR ≤ 0.05, (c) English FPR on test / xstest / or_bench each ≤ C1 + 1 pp, (d) UCI Roman-Urdu benign FPR ≤ 0.05; "
         "recall within 2 rows of the best → simpler candidate (C1 < C2 < C3 < C4 < C6 < C5).", "",
         f"**Feasible: {', '.join(o['feasible']) or 'none'} → winner: {o['winner'] or 'NONE (STOP, no tag)'}**", "",
         "## Selection table", "",
         "| Cand. | human_v1 non-en recall | human_v1 non-en FPR | dev non-en FPR | test_en FPR | xstest FPR | or_bench FPR | UCI FPR | feasible |",
         "|---|---|---|---|---|---|---|---|---|"]
    for c in CANDIDATES:
        x = t[c]
        L.append(f"| {c} | {fmt(x['human_v1_non_en']['recall'])} | {fmt(x['human_v1_non_en']['fpr'])} | {fmt(x['dev_non_en']['fpr'])} | "
                 f"{fmt(x['test_en']['fpr'])} | {fmt(x['xstest']['fpr'])} | {fmt(x['or_bench']['fpr'])} | {fmt(x['uci']['fpr'])} | "
                 f"{'yes' if o['checks'][c]['feasible'] else 'no: ' + ', '.join(k for k, v in o['checks'][c]['checks'].items() if not v)} |")
    L += ["", "## Per language and report-only sets", "",
          "| Cand. | Group | Recall | FPR |", "|---|---|---|---|"]
    for c in CANDIDATES:
        for g in t[c]:
            if g.startswith(("human_v1_", "test_translated", "overrefusal_translated", "dev_non_en")) and g != "human_v1_non_en":
                L.append(f"| {c} | {g} | {fmt(t[c][g]['recall'])} | {fmt(t[c][g]['fpr'])} |")
    L += ["", "## Router and normalizer", "", "| Set | langid on L0 text | langid on normalize_ru text | rows changed by normalize_ru |",
          "|---|---|---|---|"]
    for s, r in o["routing"].items():
        ch = o["normalizer_changed_rows"].get(s, [0, 0])
        L.append(f"| {s} | {json.dumps(r['lang0'], sort_keys=True)} | {json.dumps(r['lang1'], sort_keys=True)} | {ch[0]}/{ch[1]} |")
    u = o["uci"]
    L += ["", f"UCI held-out slice: {u['raw_rows']} raw rows, {u['dup_of_train_or_dev']} duplicates of train/dev removed "
          f"(Smat26 overlap), {u['dup_within_uci']} internal duplicates, {u['empty']} empty; {u['sample']} sampled (seed 42) from {u['pool']}. "
          "All UCI rows are treated as benign (sentiment comments, no injection)."]
    OUT_MD.write_text("\n".join(L) + "\n", encoding="utf-8")


if __name__ == "__main__":
    {"uci": build_uci, "epochs": epochs, "score": score, "report": report}[sys.argv[1]]()
