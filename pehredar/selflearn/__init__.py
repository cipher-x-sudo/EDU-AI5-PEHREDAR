"""Weekly self-learning loop (plumbing only). See docs/selflearn.md.

capture: opt-in (PEHREDAR_SELFLEARN_STORE=1) storage of the REDACTED text a reviewer submits to /v1/review.
redact:  PII / secret redaction (output-guard patterns) + a check that nothing matches afterwards.
weekly:  CLI `python -m pehredar.selflearn.weekly {export,build,train,evaluate}`; never deploys a model."""
