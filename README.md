# Residual Desk

Residual Desk publishes exact evaluation-cohort residual sums. A metrics producer calculates a sum from archived sample residuals. The publication desk holds proposed exports until requested and keeps the rows actually released in its live per-snapshot ledger. A different metrics client may publish a one-off cohort while an export waits. A snapshot denotes a fixed evaluation dataset and score version. Sample keys have the same meaning in all summaries for that snapshot.

```sh
python3.11 -B pilot/desk.py summarize cases/corpus.json < cases/requests.ndjson
python3.11 -B pilot/desk.py session < cases/conflict.ndjson
python3.11 -B pilot/desk.py session < cases/wide.ndjson
```

The corpus maps snapshots to signed integer residuals by sample key. A summarize request has `snapshot`, `name` and `members`. Output also includes the exact integer `total`, which can be submitted directly to the desk. Cohort member keys are distinct. A publication needs at least three members. The publication file contains both the participant keys and the exact sum, which supports reproducing metric calculations without access to raw score files. No assumption about residual ordering, sign or bounds is needed to read a summary.

In one `session` use JSON lines with the following operations. Each reply is flushed before another command is required.

| `op` | Other fields | Reply |
|---|---|---|
| `stage` | `job`, `summaries` | `staged` and candidate `count` |
| `publish` | `summary` | A `published` row or the name and reason under `held` and `reason` |
| `release` | `job` | `released` and the individual `receipts` |
| `show` | `snapshot` | The snapshot's `public` rows |

A live metrics client can receive `staged`, send a separate `publish`, then release the staged export. The `show` reader sees what has actually been released during this process. Candidate names and residuals for a different snapshot are independent. Each exact published row remains publicly available until the snapshot is retired. `show` snapshots are complete views of the released rows and can be replayed against the source corpus when auditing aggregate totals.

The desk never lets public rows combine into one sample's raw residual. Before a row is published its member set is checked against the rows already public for that snapshot: if any signed combination of membership vectors isolates a single sample, the row is held with `reason` `sample_reconstruction`. The decision uses membership only, so a held receipt contains the cohort name and reason and never the withheld total. Staged rows are evaluated in order at release time against whatever is actually public then; when two staged rows are mutually exclusive, the first safe one is published and the other is held. A wider independently published cohort can leave the same staged export fully releasable.

From the candidate directory, replay the supplied twelve-snapshot representative workload with the exact producer and live desk.

```sh
python3.11 -B pilot/replay.py cases/representative/corpus.json cases/representative/requests.ndjson
```

The replay groups the recorded three requests by snapshot. The first two summaries are staged, the third is published independently, and then the publisher releases and reads back the staged export. It writes all four desk replies for each snapshot and exits.

See [recorded formats](docs/FORMATS.md) for viewing transcripts and auditing archived totals. Run `python3.11 -B -m unittest discover -s tests` for the full test suite. Docker Compose can run the desk offline with the local `python:3.11-slim` image.
