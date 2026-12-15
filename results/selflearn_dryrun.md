# Self-learning candidate dryrun

All numbers from `results/selflearn_dryrun.json`. Sets: dev_v3 non-en, UCI held-out Roman-Urdu benign slice, external_translated_gemini. Human sets are not used. Scores = the XLM-R model alone on every row (no router, so UCI FPR can differ slightly from the routed gateway). Candidate threshold = shipped dev non-en FPR. Wilson 95% CIs. **Nothing is deployed; a human swaps the model only after approval.**

| Model | Threshold | Dev non-en recall | Dev non-en FPR | UCI FPR | Translated test recall | Translated test FPR |
|---|---|---|---|---|---|---|
| shipped models/clf_v3_e3 | 0.968267 | 0.858 (1324/1543) [0.840–0.875] | 0.027 (78/2847) [0.022–0.034] | 0.014 (28/2000) [0.010–0.020] | 0.604 (218/361) [0.553–0.653] | 0.031 (24/769) [0.021–0.046] |
| models/clf_v3_1_e2 | 0.984688 | 0.856 (1321/1543) [0.838–0.873] | 0.027 (78/2847) [0.022–0.034] | 0.014 (28/2000) [0.010–0.020] | 0.604 (218/361) [0.553–0.653] | 0.030 (23/769) [0.020–0.044] |

**Verdict:** do not promote (models/clf_v3_1_e2: dev recall 1321 vs shipped 1324, UCI FPR 0.014)
