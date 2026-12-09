# Recorded operations

The printed totals use exact signed integers. A direct `publish` uses the same snapshot keys as an export `release`. Duplicate published names are held with `duplicate_name`; an outstanding job cannot be staged again. Releasing a completed or unknown job emits `unknown_job`. The same cohort name can occur in different snapshots.

A cohort whose membership, combined with the rows already public for that snapshot, would let a reader reconstruct any single sample's raw residual is held with `sample_reconstruction`. The guard treats each published row as a 0/1 membership vector over sample keys and tests whether its rational span contains a unit vector; exact totals are not part of the decision, so a held receipt carries only the cohort name and reason and never the withheld total. Staged content is judged at release against the rows actually public at that moment: the same staging can be fully released next to a wide peer while one row is held next to a narrower peer. When staged rows are mutually exclusive, the desk releases the longest safe prefix in staging order and holds the rest. Reconsideration happens only at publication time, so a held row is not revisited later in the same release.

The archive owner can check existing metrics with `pilot/desk.py reconcile CORPUS` and summarize the submitted request sizes with `pilot/desk.py membership CORPUS`. The `audit CORPUS` command verifies the numeric contents of complete public views. These commands read their input from stdin.

Use `pilot/desk.py history < transcript.ndjson` to verify the consistency of published receipts with views returned during the exchange. `pilot/desk.py views < transcript.ndjson` extracts just the complete views for independent numeric audit. Compare original published totals to recomputed totals using ordinary audit, without reissuing a publication.

Use `python3.11 -B pilot/playback.py CASE` for a capture of arbitrary station commands instead of three-column representative replay. Add `--expect RECEIPTS` to verify the ordered transcript against a previously saved run. Error replies and repeated reads stay part of the replay. A missing or extra reply is diagnosed by position.

The archive owner can also use `compare-cohorts CORPUS` with requests containing `baseline`, `candidate` and `members`. It reports common, one-sided and absent sample IDs and an exact signed change in the totals for comparable IDs. It does not issue desk publications.
