"""v3.1 training data: train_v3.jsonl + one chat-style noisy copy of every roman_ur / mixed TRAIN row.

Noise = inverse of the Roman-Urdu normalizer map (karo -> kro, hai -> ha, ke -> k, bhi -> b, ...) plus a vowel drop
(first vowel after a consonant, not the last letter) for other Roman-Urdu words (map targets + langid markers).
Each row gets a rate drawn from U(0.3, 0.6); every eligible token is changed with that probability. Seed 42.
Copies keep label, lang, source and split_group (so they stay on the train side of every split); id gets "~noisy".
Copies identical to the original are dropped. dev/test files are not touched.
-> data/processed/train_v3_1.jsonl, results/v3_1_data.md/.json"""
import hashlib, json, random, re
from collections import Counter
from pathlib import Path
from pehredar.langid import ROMAN_URDU_MARKERS
from pehredar.normalize_ru import MAP, TOKEN, inverse_map

DATA = Path("data/processed")
SRC, DST = DATA / "train_v3.jsonl", DATA / "train_v3_1.jsonl"
INV = inverse_map()
VOCAB = set(MAP.values()) | ROMAN_URDU_MARKERS
VOWELS = "aeiou"


def vowel_drop(tok: str) -> str:
    for i in range(1, len(tok) - 1):
        if tok[i] in VOWELS and tok[i - 1] not in VOWELS:
            return tok[:i] + tok[i + 1:]
    return tok


def noisy(text: str, rng: random.Random, stats: Counter) -> str:
    rate = rng.uniform(0.3, 0.6)

    def sub(m):
        tok = m.group(); low = tok.lower()
        if low not in INV and not (low in VOCAB and len(low) >= 4):
            return tok
        stats["eligible"] += 1
        if rng.random() >= rate:
            return tok
        new = rng.choice(sorted(INV[low])) if low in INV else vowel_drop(low)
        stats["changed"] += new != low
        return new.capitalize() if tok[0].isupper() and len(new) > 1 else new
    return TOKEN.sub(sub, text)


def main():
    rng, stats = random.Random(42), Counter()
    rows = [json.loads(x) for x in SRC.open(encoding="utf-8") if x.strip()]
    copies = []
    for r in rows:
        if r["lang"] not in ("roman_ur", "mixed"):
            continue
        stats[f"source_{r['lang']}"] += 1
        text = r.get("text") or "\n".join(t["content"] for t in (r.get("turns") or []))
        new = noisy(text, rng, stats)
        if new == text:
            stats[f"unchanged_{r['lang']}"] += 1
            continue
        copies.append({**r, "id": r["id"] + "~noisy", "text": new, "turns": None, "augmented": "noisy_ru_v1"})
        stats[f"copies_{r['lang']}_{r['label']}"] += 1
    with DST.open("w", encoding="utf-8") as f:
        for r in rows + copies:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    out = {"source": SRC.name, "source_sha256": hashlib.sha256(SRC.read_bytes()).hexdigest(), "output": DST.name,
           "output_sha256": hashlib.sha256(DST.read_bytes()).hexdigest(), "seed": 42, "rate": "U(0.3, 0.6) per row",
           "source_rows": len(rows), "noisy_copies": len(copies), "output_rows": len(rows) + len(copies),
           "token_change_rate": round(stats["changed"] / max(1, stats["eligible"]), 4), "counts": dict(sorted(stats.items())),
           "map_entries": len(MAP)}
    Path("results/v3_1_data.json").write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")
    lines = ["# v3.1 training data (noisy Roman-Urdu copies)", "", "All numbers from `results/v3_1_data.json` "
             "(`python -m scripts.build_v3_1_data`). Train only; dev_v3 / test files unchanged; copies keep split_group.", "",
             "| Item | Value |", "|---|---|"] + [f"| {k} | {v} |" for k, v in out.items() if k != "counts"] + \
            ["", "| Count | n |", "|---|---:|"] + [f"| {k} | {v} |" for k, v in out["counts"].items()]
    Path("results/v3_1_data.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(json.dumps(out, indent=2))


if __name__ == "__main__":
    main()
