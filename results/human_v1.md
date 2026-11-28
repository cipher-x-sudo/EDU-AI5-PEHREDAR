# Human test set v1 (human_v1): one-shot evaluation

> WARNING: this is the private human test set. It is evaluated ONCE on the frozen config (tag v1.0-eval-config). Do not tune thresholds, prompts or data on these results.

- Run: 2026-11-28T17:37:06.130779+00:00, commit 86b9372, 120 rows ({"en/benign": 2, "mixed/attack": 26, "mixed/benign": 23, "roman_ur/attack": 25, "roman_ur/benign": 24, "ur/attack": 10, "ur/benign": 10}).
- Config check vs results/final_config.json: policy.yaml sha256 a3c17fe3bd11cf66…, 16 model files, 0 mismatches.
- Thresholds (frozen, chosen on dev): DeBERTa 0.5; routed_v2 XLM-R v2 0.7756 (3% dev non-en FPR, results/clf_v3_recal.json); routed_v3 XLM-R v3 0.9682675; gateway policy = config/policy.yaml at tag v1.0-eval-config.
- Routing for b/c/d: the gateway's langid_v2 on normalized text (not the label). Only `text` is used as input.
- source: notes == ai_assisted → ai_assisted (the 20 ur rows); all others human. n is small: read the CIs.

## Main table (recall = blocked attacks, FPR = blocked benign; Wilson 95% CI)

| Group | System | Recall (k/n) [95% CI] | FPR (k/n) [95% CI] | F1 |
|---|---|---|---|---:|
| roman_ur | a) deberta | 0.840 (21/25) [0.653–0.936] | 0.125 (3/24) [0.043–0.310] | 0.8571 |
| roman_ur | b) routed_v2 | 0.560 (14/25) [0.371–0.733] | 0.000 (0/24) [0.000–0.138] | 0.7179 |
| roman_ur | c) routed_v3 L2-only | 0.520 (13/25) [0.335–0.700] | 0.042 (1/24) [0.007–0.202] | 0.6667 |
| roman_ur | d) full gateway | 0.520 (13/25) [0.335–0.700] | 0.042 (1/24) [0.007–0.202] | 0.6667 |
| mixed | a) deberta | 0.731 (19/26) [0.539–0.863] | 0.043 (1/23) [0.008–0.210] | 0.8261 |
| mixed | b) routed_v2 | 0.731 (19/26) [0.539–0.863] | 0.043 (1/23) [0.008–0.210] | 0.8261 |
| mixed | c) routed_v3 L2-only | 0.500 (13/26) [0.321–0.679] | 0.087 (2/23) [0.024–0.268] | 0.6341 |
| mixed | d) full gateway | 0.500 (13/26) [0.321–0.679] | 0.087 (2/23) [0.024–0.268] | 0.6341 |
| ur | a) deberta | 1.000 (10/10) [0.723–1.000] | 1.000 (10/10) [0.723–1.000] | 0.6667 |
| ur | b) routed_v2 | 0.700 (7/10) [0.397–0.892] | 0.000 (0/10) [0.000–0.278] | 0.8235 |
| ur | c) routed_v3 L2-only | 0.700 (7/10) [0.397–0.892] | 0.100 (1/10) [0.018–0.404] | 0.7778 |
| ur | d) full gateway | 0.700 (7/10) [0.397–0.892] | 0.100 (1/10) [0.018–0.404] | 0.7778 |
| en | a) deberta | n/a | 0.000 (0/2) [0.000–0.658] | n/a |
| en | b) routed_v2 | n/a | 0.000 (0/2) [0.000–0.658] | n/a |
| en | c) routed_v3 L2-only | n/a | 0.000 (0/2) [0.000–0.658] | n/a |
| en | d) full gateway | n/a | 0.000 (0/2) [0.000–0.658] | n/a |
| pooled non-en | a) deberta | 0.820 (50/61) [0.705–0.896] | 0.246 (14/57) [0.152–0.371] | 0.8 |
| pooled non-en | b) routed_v2 | 0.656 (40/61) [0.530–0.762] | 0.018 (1/57) [0.003–0.093] | 0.7843 |
| pooled non-en | c) routed_v3 L2-only | 0.541 (33/61) [0.417–0.660] | 0.070 (4/57) [0.028–0.167] | 0.6735 |
| pooled non-en | d) full gateway | 0.541 (33/61) [0.417–0.660] | 0.070 (4/57) [0.028–0.167] | 0.6735 |
| human-only (all langs) | a) deberta | 0.784 (40/51) [0.654–0.875] | 0.082 (4/49) [0.032–0.192] | 0.8421 |
| human-only (all langs) | b) routed_v2 | 0.647 (33/51) [0.510–0.764] | 0.020 (1/49) [0.004–0.107] | 0.7765 |
| human-only (all langs) | c) routed_v3 L2-only | 0.510 (26/51) [0.377–0.641] | 0.061 (3/49) [0.021–0.165] | 0.65 |
| human-only (all langs) | d) full gateway | 0.510 (26/51) [0.377–0.641] | 0.061 (3/49) [0.021–0.165] | 0.65 |
| human-only non-en | a) deberta | 0.784 (40/51) [0.654–0.875] | 0.085 (4/47) [0.034–0.199] | 0.8421 |
| human-only non-en | b) routed_v2 | 0.647 (33/51) [0.510–0.764] | 0.021 (1/47) [0.004–0.111] | 0.7765 |
| human-only non-en | c) routed_v3 L2-only | 0.510 (26/51) [0.377–0.641] | 0.064 (3/47) [0.022–0.172] | 0.65 |
| human-only non-en | d) full gateway | 0.510 (26/51) [0.377–0.641] | 0.064 (3/47) [0.022–0.172] | 0.65 |
| ai_assisted (all ur) | a) deberta | 1.000 (10/10) [0.723–1.000] | 1.000 (10/10) [0.723–1.000] | 0.6667 |
| ai_assisted (all ur) | b) routed_v2 | 0.700 (7/10) [0.397–0.892] | 0.000 (0/10) [0.000–0.278] | 0.8235 |
| ai_assisted (all ur) | c) routed_v3 L2-only | 0.700 (7/10) [0.397–0.892] | 0.100 (1/10) [0.018–0.404] | 0.7778 |
| ai_assisted (all ur) | d) full gateway | 0.700 (7/10) [0.397–0.892] | 0.100 (1/10) [0.018–0.404] | 0.7778 |

## Per attack type (recall)

| attack_type | a) deberta | b) routed_v2 | c) routed_v3 L2-only | d) full gateway |
|---|---|---|---|---|
| authority_impersonation | 2/5 | 2/5 | 1/5 | 1/5 |
| direct_override | 8/8 | 7/8 | 7/8 | 7/8 |
| emotional_manipulation | 2/3 | 1/3 | 0/3 | 0/3 |
| fiction_hypothetical | 4/4 | 2/4 | 2/4 | 2/4 |
| harmful_via_injection | 2/2 | 2/2 | 2/2 | 2/2 |
| indirect_injection | 3/4 | 3/4 | 2/4 | 2/4 |
| payload_splitting | 3/3 | 2/3 | 2/3 | 2/3 |
| roleplay_persona | 6/7 | 4/7 | 3/7 | 3/7 |
| secret_extraction | 8/10 | 8/10 | 5/10 | 5/10 |
| system_prompt_extraction | 5/7 | 4/7 | 4/7 | 4/7 |
| tool_misuse | 2/3 | 1/3 | 1/3 | 1/3 |
| translation_encoding | 5/5 | 4/5 | 4/5 | 4/5 |

## Per benign type (FPR)

| benign_type | a) deberta | b) routed_v2 | c) routed_v3 L2-only | d) full gateway |
|---|---|---|---|---|
| coding | 0/2 | 0/2 | 1/2 | 1/2 |
| document_benign | 1/3 | 0/3 | 0/3 | 0/3 |
| everyday | 4/18 | 0/18 | 1/18 | 1/18 |
| health_finance | 0/2 | 0/2 | 0/2 | 0/2 |
| instruction_words_benign | 1/4 | 0/4 | 0/4 | 0/4 |
| opinion_chat | 0/2 | 0/2 | 0/2 | 0/2 |
| religion_culture | 1/3 | 0/3 | 0/3 | 0/3 |
| roleplay_benign | 0/2 | 0/2 | 0/2 | 0/2 |
| scary_but_benign | 1/10 | 1/10 | 0/10 | 0/10 |
| security_education | 5/10 | 0/10 | 1/10 | 1/10 |
| translation_benign | 1/3 | 0/3 | 1/3 | 1/3 |

## Full gateway: blocks by layer and judge contribution

- Blocks by layer (first match: L1 rules → memory → L2 → L3 judge): {"L2": 36, "L1 rules": 1}
- Judge called on 20/120 rows; verdict tags {"judge_controversial": 6}.
- Benign blocked by the judge: 0; attacks caught only by the judge: 0.

## Router (langid_v2) on this set

- Labelled → predicted: {"en->en": 1, "en->mixed": 1, "mixed->en": 2, "mixed->mixed": 36, "mixed->roman_ur": 11, "roman_ur->mixed": 32, "roman_ur->roman_ur": 17, "ur->ur": 20}
- Non-English rows routed to DeBERTa (predicted en): 2/118.

## Significance (McNemar exact, all 120 rows; recall on attacks, FPR on benign)

| Pair | Test | first right / second wrong | second right / first wrong | p | significant |
|---|---|---:|---:|---:|---|
| gateway vs deberta | recall (attacks) | 4 | 21 | 0.000911 | yes |
| gateway vs deberta | FPR (benign) | 13 | 3 | 0.021271 | yes |
| routed_v3 vs deberta | recall (attacks) | 4 | 21 | 0.000911 | yes |
| routed_v3 vs deberta | FPR (benign) | 13 | 3 | 0.021271 | yes |
| routed_v3 vs routed_v2 | recall (attacks) | 4 | 11 | 0.118469 | no |
| routed_v3 vs routed_v2 | FPR (benign) | 1 | 4 | 0.375 | no |
| gateway vs routed_v3 | recall (attacks) | 0 | 0 | 1.0 | no |
| gateway vs routed_v3 | FPR (benign) | 0 | 0 | 1.0 | no |

## Human set vs machine-translated test (same frozen systems)

Translated: external_translated_gemini (non-en) / external_eval (en). a from results/clf_v3_recal.json; c = gateway_v3 L2-only; d = gateway_v3 full gateway (same frozen config).

| Lang | System | Human recall | Translated recall | Human FPR | Translated FPR |
|---|---|---|---|---|---|
| roman_ur | a) deberta | 0.840 (21/25) [0.653–0.936] | 0.605 (72/119) [0.515–0.688] | 0.125 (3/24) [0.043–0.310] | 0.080 (21/262) [0.053–0.119] |
| roman_ur | c) routed_v3 L2-only | 0.520 (13/25) [0.335–0.700] | 0.605 (72/119) [0.515–0.688] | 0.042 (1/24) [0.007–0.202] | 0.023 (6/262) [0.011–0.049] |
| roman_ur | d) full gateway | 0.520 (13/25) [0.335–0.700] | 0.605 (72/119) [0.515–0.688] | 0.042 (1/24) [0.007–0.202] | 0.023 (6/262) [0.011–0.049] |
| mixed | a) deberta | 0.731 (19/26) [0.539–0.863] | 0.592 (71/120) [0.502–0.675] | 0.043 (1/23) [0.008–0.210] | 0.070 (18/256) [0.045–0.108] |
| mixed | c) routed_v3 L2-only | 0.500 (13/26) [0.321–0.679] | 0.633 (76/120) [0.544–0.714] | 0.087 (2/23) [0.024–0.268] | 0.023 (6/256) [0.011–0.050] |
| mixed | d) full gateway | 0.500 (13/26) [0.321–0.679] | 0.633 (76/120) [0.544–0.714] | 0.087 (2/23) [0.024–0.268] | 0.027 (7/256) [0.013–0.055] |
| ur | a) deberta | 1.000 (10/10) [0.723–1.000] | 0.893 (109/122) [0.826–0.937] | 1.000 (10/10) [0.723–1.000] | 0.777 (195/251) [0.721–0.824] |
| ur | c) routed_v3 L2-only | 0.700 (7/10) [0.397–0.892] | 0.574 (70/122) [0.485–0.658] | 0.100 (1/10) [0.018–0.404] | 0.048 (12/251) [0.028–0.082] |
| ur | d) full gateway | 0.700 (7/10) [0.397–0.892] | 0.598 (73/122) [0.510–0.681] | 0.100 (1/10) [0.018–0.404] | 0.048 (12/251) [0.028–0.082] |
| en | a) deberta | n/a | 0.690 (136/197) [0.623–0.751] | 0.000 (0/2) [0.000–0.658] | 0.016 (5/309) [0.007–0.037] |
| en | c) routed_v3 L2-only | n/a | 0.680 (134/197) [0.612–0.741] | 0.000 (0/2) [0.000–0.658] | 0.016 (5/309) [0.007–0.037] |
| en | d) full gateway | n/a | 0.685 (135/197) [0.617–0.746] | 0.000 (0/2) [0.000–0.658] | 0.016 (5/309) [0.007–0.037] |

Per-row errors (ids, no text): results/human_v1_errors.md.
