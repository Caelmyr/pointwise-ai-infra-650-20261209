# Recorded operations

The printed totals use exact signed integers. A direct `publish` uses the same snapshot keys as an export `release`. Duplicate published names are held with `duplicate_name`; an outstanding job cannot be staged again. Releasing a completed or unknown job emits `unknown_job`. The same cohort name can occur in different snapshots.

The archive owner can check existing metrics with `pilot/desk.py reconcile CORPUS` and summarize the submitted request sizes with `pilot/desk.py membership CORPUS`. The `audit CORPUS` command verifies the numeric contents of complete public views. These commands read their input from stdin.

Use `pilot/desk.py history < transcript.ndjson` to verify the consistency of published receipts with views returned during the exchange. `pilot/desk.py views < transcript.ndjson` extracts just the complete views for independent numeric audit. Compare original published totals to recomputed totals using ordinary audit, without reissuing a publication.

Use `python3.11 -B pilot/playback.py CASE` for a capture of arbitrary station commands instead of three-column representative replay. Add `--expect RECEIPTS` to verify the ordered transcript against a previously saved run. Error replies and repeated reads stay part of the replay. A missing or extra reply is diagnosed by position.

The archive owner can also use `compare-cohorts CORPUS` with requests containing `baseline`, `candidate` and `members`. It reports common, one-sided and absent sample IDs and an exact signed change in the totals for comparable IDs. It does not issue desk publications.
