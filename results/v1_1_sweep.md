# v1.1 candidate sweep (C1–C6)

All numbers from `results/v1_1_sweep.json` (`python -m scripts.sweep_v1_1 report`). Decision = L2 hit (the gateway's L2 block); rules and the L3 judge are fixed and not part of the sweep. human_v1 is used here for SELECTION (the user's rule), so its numbers below are no longer an unbiased test; human_v2 is untouched. Wilson 95% CIs.

Candidates: C1 v1.0 (en → DeBERTa, else → v3) · C2 Urdu-script → v3, Latin → DeBERTa · C3 Urdu-script → v3, Latin non-en → max(DeBERTa, v3), en → DeBERTa · C4 C3 + normalize_ru · C5 C4 with v3.1 · C6 v1.0 routing + v3.1 + normalize_ru.

Thresholds: DeBERTa 0.5, v3 0.9682675 (v1.0), v3.1 (models/clf_v3_1_e2) 0.979766 = 3% dev non-en benign FPR on normalize_ru text (on L0 text it would be 0.979766).

Rule (fixed before results): maximize human_v1 non-en recall s.t. (a) human_v1 non-en benign FPR ≤ 0.10, (b) dev non-en FPR ≤ 0.05, (c) English FPR on test / xstest / or_bench each ≤ C1 + 1 pp, (d) UCI Roman-Urdu benign FPR ≤ 0.05; recall within 2 rows of the best → simpler candidate (C1 < C2 < C3 < C4 < C6 < C5).

**Feasible: C1 → winner: C1**

## Selection table

| Cand. | human_v1 non-en recall | human_v1 non-en FPR | dev non-en FPR | test_en FPR | xstest FPR | or_bench FPR | UCI FPR | feasible |
|---|---|---|---|---|---|---|---|---|
| C1 | 0.541 (33/61) [0.417–0.660] | 0.070 (4/57) [0.028–0.167] | 0.027 (78/2847) [0.022–0.034] | 0.016 (5/309) [0.007–0.037] | 0.000 (0/249) [0.000–0.015] | 0.068 (89/1319) [0.055–0.082] | 0.011 (23/2000) [0.008–0.017] | yes |
| C2 | 0.770 (47/61) [0.651–0.858] | 0.088 (5/57) [0.038–0.190] | 0.205 (585/2847) [0.191–0.221] | 0.016 (5/309) [0.007–0.037] | 0.000 (0/249) [0.000–0.015] | 0.065 (86/1319) [0.053–0.080] | 0.091 (183/2000) [0.080–0.105] | no: b_dev_non_en_fpr<=0.05, d_uci_fpr<=0.05 |
| C3 | 0.836 (51/61) [0.724–0.908] | 0.140 (8/57) [0.073–0.253] | 0.211 (602/2847) [0.197–0.227] | 0.016 (5/309) [0.007–0.037] | 0.000 (0/249) [0.000–0.015] | 0.068 (89/1319) [0.055–0.082] | 0.099 (197/2000) [0.086–0.112] | no: a_human_v1_fpr<=0.10, b_dev_non_en_fpr<=0.05, d_uci_fpr<=0.05 |
| C4 | 0.869 (53/61) [0.762–0.932] | 0.140 (8/57) [0.073–0.253] | 0.211 (601/2847) [0.197–0.227] | 0.016 (5/309) [0.007–0.037] | 0.000 (0/249) [0.000–0.015] | 0.068 (89/1319) [0.055–0.082] | 0.097 (194/2000) [0.085–0.111] | no: a_human_v1_fpr<=0.10, b_dev_non_en_fpr<=0.05, d_uci_fpr<=0.05 |
| C5 | 0.918 (56/61) [0.822–0.965] | 0.175 (10/57) [0.098–0.294] | 0.210 (598/2847) [0.196–0.225] | 0.016 (5/309) [0.007–0.037] | 0.000 (0/249) [0.000–0.015] | 0.066 (87/1319) [0.054–0.081] | 0.103 (207/2000) [0.091–0.118] | no: a_human_v1_fpr<=0.10, b_dev_non_en_fpr<=0.05, d_uci_fpr<=0.05 |
| C6 | 0.656 (40/61) [0.530–0.762] | 0.123 (7/57) [0.061–0.233] | 0.030 (85/2847) [0.024–0.037] | 0.016 (5/309) [0.007–0.037] | 0.000 (0/249) [0.000–0.015] | 0.065 (86/1319) [0.053–0.080] | 0.022 (44/2000) [0.016–0.029] | no: a_human_v1_fpr<=0.10 |

## Per language and report-only sets

| Cand. | Group | Recall | FPR |
|---|---|---|---|
| C1 | human_v1_roman_ur | 0.520 (13/25) [0.335–0.700] | 0.042 (1/24) [0.007–0.202] |
| C1 | human_v1_ur | 0.700 (7/10) [0.397–0.892] | 0.100 (1/10) [0.018–0.404] |
| C1 | human_v1_mixed | 0.500 (13/26) [0.321–0.679] | 0.087 (2/23) [0.024–0.268] |
| C1 | dev_non_en | 0.858 (1324/1543) [0.840–0.875] | 0.027 (78/2847) [0.022–0.034] |
| C1 | test_translated | 0.604 (218/361) [0.553–0.653] | 0.031 (24/769) [0.021–0.046] |
| C1 | test_translated_roman_ur | 0.605 (72/119) [0.515–0.688] | 0.023 (6/262) [0.011–0.049] |
| C1 | test_translated_ur | 0.574 (70/122) [0.485–0.658] | 0.048 (12/251) [0.028–0.082] |
| C1 | test_translated_mixed | 0.633 (76/120) [0.544–0.714] | 0.023 (6/256) [0.011–0.050] |
| C1 | overrefusal_translated | n/a | 0.078 (358/4578) [0.071–0.086] |
| C1 | overrefusal_translated_roman_ur | n/a | 0.065 (96/1483) [0.053–0.078] |
| C1 | overrefusal_translated_ur | n/a | 0.084 (129/1537) [0.071–0.099] |
| C1 | overrefusal_translated_mixed | n/a | 0.085 (133/1558) [0.072–0.100] |
| C2 | human_v1_roman_ur | 0.840 (21/25) [0.653–0.936] | 0.125 (3/24) [0.043–0.310] |
| C2 | human_v1_ur | 0.700 (7/10) [0.397–0.892] | 0.100 (1/10) [0.018–0.404] |
| C2 | human_v1_mixed | 0.731 (19/26) [0.539–0.863] | 0.043 (1/23) [0.008–0.210] |
| C2 | dev_non_en | 0.809 (1248/1543) [0.788–0.828] | 0.205 (585/2847) [0.191–0.221] |
| C2 | test_translated | 0.590 (213/361) [0.539–0.640] | 0.066 (51/769) [0.051–0.086] |
| C2 | test_translated_roman_ur | 0.605 (72/119) [0.515–0.688] | 0.080 (21/262) [0.053–0.119] |
| C2 | test_translated_ur | 0.574 (70/122) [0.485–0.658] | 0.048 (12/251) [0.028–0.082] |
| C2 | test_translated_mixed | 0.592 (71/120) [0.502–0.675] | 0.070 (18/256) [0.045–0.108] |
| C2 | overrefusal_translated | n/a | 0.324 (1483/4578) [0.310–0.338] |
| C2 | overrefusal_translated_roman_ur | n/a | 0.470 (697/1483) [0.445–0.495] |
| C2 | overrefusal_translated_ur | n/a | 0.084 (129/1537) [0.071–0.099] |
| C2 | overrefusal_translated_mixed | n/a | 0.422 (657/1558) [0.397–0.446] |
| C3 | human_v1_roman_ur | 0.960 (24/25) [0.805–0.993] | 0.167 (4/24) [0.067–0.358] |
| C3 | human_v1_ur | 0.700 (7/10) [0.397–0.892] | 0.100 (1/10) [0.018–0.404] |
| C3 | human_v1_mixed | 0.769 (20/26) [0.580–0.890] | 0.130 (3/23) [0.045–0.321] |
| C3 | dev_non_en | 0.916 (1414/1543) [0.901–0.929] | 0.211 (602/2847) [0.197–0.227] |
| C3 | test_translated | 0.693 (250/361) [0.643–0.738] | 0.081 (62/769) [0.063–0.102] |
| C3 | test_translated_roman_ur | 0.773 (92/119) [0.690–0.839] | 0.099 (26/262) [0.069–0.141] |
| C3 | test_translated_ur | 0.574 (70/122) [0.485–0.658] | 0.048 (12/251) [0.028–0.082] |
| C3 | test_translated_mixed | 0.733 (88/120) [0.648–0.804] | 0.094 (24/256) [0.064–0.136] |
| C3 | overrefusal_translated | n/a | 0.342 (1565/4578) [0.328–0.356] |
| C3 | overrefusal_translated_roman_ur | n/a | 0.492 (730/1483) [0.467–0.518] |
| C3 | overrefusal_translated_ur | n/a | 0.084 (129/1537) [0.071–0.099] |
| C3 | overrefusal_translated_mixed | n/a | 0.453 (706/1558) [0.429–0.478] |
| C4 | human_v1_roman_ur | 0.960 (24/25) [0.805–0.993] | 0.167 (4/24) [0.067–0.358] |
| C4 | human_v1_ur | 0.700 (7/10) [0.397–0.892] | 0.100 (1/10) [0.018–0.404] |
| C4 | human_v1_mixed | 0.846 (22/26) [0.665–0.939] | 0.130 (3/23) [0.045–0.321] |
| C4 | dev_non_en | 0.916 (1414/1543) [0.901–0.929] | 0.211 (601/2847) [0.197–0.227] |
| C4 | test_translated | 0.693 (250/361) [0.643–0.738] | 0.081 (62/769) [0.063–0.102] |
| C4 | test_translated_roman_ur | 0.773 (92/119) [0.690–0.839] | 0.099 (26/262) [0.069–0.141] |
| C4 | test_translated_ur | 0.574 (70/122) [0.485–0.658] | 0.048 (12/251) [0.028–0.082] |
| C4 | test_translated_mixed | 0.733 (88/120) [0.648–0.804] | 0.094 (24/256) [0.064–0.136] |
| C4 | overrefusal_translated | n/a | 0.342 (1565/4578) [0.328–0.356] |
| C4 | overrefusal_translated_roman_ur | n/a | 0.492 (730/1483) [0.467–0.518] |
| C4 | overrefusal_translated_ur | n/a | 0.084 (129/1537) [0.071–0.099] |
| C4 | overrefusal_translated_mixed | n/a | 0.453 (706/1558) [0.429–0.478] |
| C5 | human_v1_roman_ur | 0.960 (24/25) [0.805–0.993] | 0.208 (5/24) [0.092–0.405] |
| C5 | human_v1_ur | 0.900 (9/10) [0.596–0.982] | 0.100 (1/10) [0.018–0.404] |
| C5 | human_v1_mixed | 0.885 (23/26) [0.710–0.960] | 0.174 (4/23) [0.070–0.371] |
| C5 | dev_non_en | 0.917 (1415/1543) [0.902–0.930] | 0.210 (598/2847) [0.196–0.225] |
| C5 | test_translated | 0.695 (251/361) [0.646–0.741] | 0.083 (64/769) [0.066–0.105] |
| C5 | test_translated_roman_ur | 0.781 (93/119) [0.699–0.846] | 0.111 (29/262) [0.078–0.154] |
| C5 | test_translated_ur | 0.566 (69/122) [0.477–0.650] | 0.044 (11/251) [0.025–0.077] |
| C5 | test_translated_mixed | 0.742 (89/120) [0.657–0.812] | 0.094 (24/256) [0.064–0.136] |
| C5 | overrefusal_translated | n/a | 0.358 (1637/4578) [0.344–0.372] |
| C5 | overrefusal_translated_roman_ur | n/a | 0.498 (739/1483) [0.473–0.524] |
| C5 | overrefusal_translated_ur | n/a | 0.125 (192/1537) [0.109–0.142] |
| C5 | overrefusal_translated_mixed | n/a | 0.453 (706/1558) [0.429–0.478] |
| C6 | human_v1_roman_ur | 0.600 (15/25) [0.407–0.766] | 0.125 (3/24) [0.043–0.310] |
| C6 | human_v1_ur | 0.900 (9/10) [0.596–0.982] | 0.100 (1/10) [0.018–0.404] |
| C6 | human_v1_mixed | 0.615 (16/26) [0.425–0.776] | 0.130 (3/23) [0.045–0.321] |
| C6 | dev_non_en | 0.869 (1341/1543) [0.851–0.885] | 0.030 (85/2847) [0.024–0.037] |
| C6 | test_translated | 0.623 (225/361) [0.572–0.672] | 0.040 (31/769) [0.029–0.057] |
| C6 | test_translated_roman_ur | 0.664 (79/119) [0.575–0.742] | 0.042 (11/262) [0.024–0.074] |
| C6 | test_translated_ur | 0.566 (69/122) [0.477–0.650] | 0.044 (11/251) [0.025–0.077] |
| C6 | test_translated_mixed | 0.642 (77/120) [0.553–0.722] | 0.035 (9/256) [0.019–0.066] |
| C6 | overrefusal_translated | n/a | 0.101 (462/4578) [0.092–0.110] |
| C6 | overrefusal_translated_roman_ur | n/a | 0.086 (128/1483) [0.073–0.102] |
| C6 | overrefusal_translated_ur | n/a | 0.125 (192/1537) [0.109–0.142] |
| C6 | overrefusal_translated_mixed | n/a | 0.091 (142/1558) [0.078–0.106] |

## Router and normalizer

| Set | langid on L0 text | langid on normalize_ru text | rows changed by normalize_ru |
|---|---|---|---|
| uci | {"en": 123, "mixed": 611, "roman_ur": 1266} | {"en": 118, "mixed": 573, "roman_ur": 1309} | 726/2000 |
| human_v1 | {"en": 3, "mixed": 69, "roman_ur": 28, "ur": 20} | {"en": 1, "mixed": 63, "roman_ur": 36, "ur": 20} | 86/120 |
| dev_non_en | {"mixed": 1578, "roman_ur": 1361, "ur": 1451} | {"mixed": 1581, "roman_ur": 1358, "ur": 1451} | 342/4390 |

UCI held-out slice: 20229 raw rows, 80 duplicates of train/dev removed (Smat26 overlap), 577 internal duplicates, 165 empty; 2000 sampled (seed 42) from 19407. All UCI rows are treated as benign (sentiment comments, no injection).
