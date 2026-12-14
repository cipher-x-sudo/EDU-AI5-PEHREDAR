# v3.1 training data (noisy Roman-Urdu copies)

All numbers from `results/v3_1_data.json` (`python -m scripts.build_v3_1_data`). Train only; dev_v3 / test files unchanged; copies keep split_group.

| Item | Value |
|---|---|
| source | train_v3.jsonl |
| source_sha256 | 5fe8ed8a3c69b207529ec62ea321005f18f9b2e24b3864d413caf0c1939ddfd8 |
| output | train_v3_1.jsonl |
| output_sha256 | bdbab1eeb527ce108903040558036c944910b4966820768f83db48cd31e2f206 |
| seed | 42 |
| rate | U(0.3, 0.6) per row |
| source_rows | 53348 |
| noisy_copies | 8629 |
| output_rows | 61977 |
| token_change_rate | 0.4442 |
| map_entries | 216 |

| Count | n |
|---|---:|
| changed | 113849 |
| copies_mixed_attack | 2177 |
| copies_mixed_benign | 2165 |
| copies_roman_ur_attack | 2148 |
| copies_roman_ur_benign | 2139 |
| eligible | 256291 |
| source_mixed | 4572 |
| source_roman_ur | 4516 |
| unchanged_mixed | 230 |
| unchanged_roman_ur | 229 |
