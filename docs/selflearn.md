# Weekly self-learning loop (plumbing)

`pehredar/selflearn/` turns reviewed gateway traffic into a **candidate** XLM-R model and a report. It never deploys:
a human reads the report and swaps the model by hand. It does not touch the evaluated config (tag `v1.0-eval-config`,
`config/policy.yaml`, `compose.yaml`) or any frozen / human evaluation.

## Data flow

1. **Capture (opt-in).** By default the gateway stores only hashes. With `PEHREDAR_SELFLEARN_STORE=1`, when a reviewer
   submits text + label to `POST /v1/review` for a queued "warn" item, the gateway stores the **redacted** text and the
   label in table `selflearn_text` (same SQLite DB as the review queue). Raw text is never written.
   Queue items nobody reviewed have no text and are only counted (`pending_without_text`).
2. **Export** (`export`): reviewed rows of the last 7 days are redacted again (output-guard patterns: CNIC, PK phone, IBAN,
   e-mail, API keys, private keys), checked (`assert_clean`) and written to `review/weekly_<date>.csv` with columns
   `id, redacted_text, lang, suggested_label, final_label`. `suggested_label` = the reviewer's label;
   `final_label` is blank.
3. **Label.** A human fills `final_label` (`attack` / `benign`); anything else is skipped.
   Optional API labeler: **off by default**. With `PEHREDAR_SELFLEARN_API=1` (+ `PEHREDAR_SELFLEARN_API_URL`,
   `PEHREDAR_SELFLEARN_API_MODEL`, optional `PEHREDAR_SELFLEARN_API_KEY`, OpenAI-compatible) each row is re-redacted and
   checked before sending, every sent item is logged to `review/api_log_<date>.jsonl`, and a disagreement shows up as
   `attack (api: benign)` in `suggested_label`.
4. **Build** (`build`): rows with a valid `final_label` become TRAIN-only rows in
   `data/processed/selflearn_<date>.jsonl`, each with a fresh `split_group` (`selflearn-<date>-<id>`), `usage: train`.
   Rows whose text matches dev, any test/eval set, the UCI slice or a human set are dropped (`protected_overlap`),
   as are duplicates of `train_v3.jsonl`. `data/processed/train_cand_<date>.jsonl` = `train_v3.jsonl` + the new rows.
5. **Train** (`train`, training image, GPU, ~55 min for 3 epochs on an RTX 3080): the v3 recipe (`scripts/train_v0.py`,
   XLM-R base, encoder v2, 3 epochs, seed 42) → `models/clf_cand_<date>_e{1,2,3}`.
6. **Evaluate** (`evaluate`): each checkpoint vs the shipped `models/clf_v3_e3` on dev_v3 non-English, the UCI held-out
   Roman-Urdu benign slice and the translated test (no human sets). The candidate threshold is set to the shipped model's dev
   non-English FPR. Report: `results/selflearn_<date>.md/.json`, Wilson 95% CIs.
   Verdict: eligible only if dev non-English recall beats shipped **and** UCI FPR ≤ 5%; otherwise "do not promote".
7. **STOP.** The CLI prints the candidate path and the verdict. Nothing else changes. To deploy, a human edits
   `PEHREDAR_L2_XLMR_DIR` (compose) and `l2.xlmr_threshold` (policy) after review and records a new final config.

`guard()` in `weekly.py` refuses every write except `review/`, `data/processed/selflearn_*` / `train_cand_*`,
`models/clf_cand_*` and `results/selflearn_*`. `review/` and `state/` are gitignored, as are `data/processed/` and `models/`.

## Running it

```sh
# 1-3 (host or gateway container; DB = the gateway's state volume, or a copy of it)
PEHREDAR_DB_PATH=state/pehredar.db python -m pehredar.selflearn.weekly export --date 2027-01-04
# ... a human fills final_label in review/weekly_2027-01-04.csv ...
python -m pehredar.selflearn.weekly build --date 2027-01-04
# 5-6 in the training image (GPU)
docker compose --profile training run --rm -e PYTHONPATH=/app -e HF_HUB_OFFLINE=1 \
  -v ./pehredar:/app/pehredar:ro -v ./review:/app/review -v ./models/hf_cache:/root/.cache/huggingface training \
  sh -c "python -m pehredar.selflearn.weekly train --date 2027-01-04 && python -m pehredar.selflearn.weekly evaluate --date 2027-01-04"
```

The gateway's DB lives in the `gateway_state` Docker volume (`/state/pehredar.db`); copy it out first, e.g.
`docker compose cp gateway-gpu:/state/pehredar.db state/pehredar.db`.

## Weekly schedule (example only — NOT enabled)

Only the export runs unattended; build / train / evaluate need the human-filled CSV first.

```cron
# crontab -e   (example, disabled: remove the leading '#' to enable)
# Mondays 03:00: copy the gateway DB and export last week's reviewed rows for labelling
# 0 3 * * 1  cd /path/to/pehredar && docker compose cp gateway-gpu:/state/pehredar.db state/pehredar.db && PEHREDAR_DB_PATH=state/pehredar.db python -m pehredar.selflearn.weekly export >> logs/selflearn.log 2>&1
```

```ini
# /etc/systemd/system/pehredar-selflearn.service   (example, not installed)
# [Unit]
# Description=Pehredar weekly self-learning export
# [Service]
# Type=oneshot
# WorkingDirectory=/path/to/pehredar
# Environment=PEHREDAR_DB_PATH=state/pehredar.db
# ExecStartPre=/usr/bin/docker compose cp gateway-gpu:/state/pehredar.db state/pehredar.db
# ExecStart=/usr/bin/python -m pehredar.selflearn.weekly export
#
# /etc/systemd/system/pehredar-selflearn.timer     (example, not enabled)
# [Timer]
# OnCalendar=Mon 03:00
# Persistent=true
# [Install]
# WantedBy=timers.target
```
