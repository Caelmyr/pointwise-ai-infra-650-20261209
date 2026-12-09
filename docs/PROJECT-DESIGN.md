# Residual Desk structure

## Modules

| ID | Responsibility | Operation | Core files | Tests |
|---|---|---|---|---|
| M1 | Convert named source sample residuals into exact summaries and verify outputs | summarize | `residualdesk/dataset/model.py`, `residualdesk/dataset/audit.py`, `residualdesk/dataset/report.py`, `residualdesk/dataset/scope.py` | `tests/test_dataset.py` |
| M2 | Own deferred exports and actual public rows by snapshot | publish | `residualdesk/ledger/store.py`, `residualdesk/ledger/desk.py`, `residualdesk/ledger/reconstruct.py` | `tests/test_ledger.py` |
| M3 | Drive real run, validate multi-reply exchanges and read recorded streams | replay | `residualdesk/exports/protocol.py`, `residualdesk/exports/replay.py`, `residualdesk/exports/transcript.py`, `residualdesk/exports/capture.py` | `tests/test_exports.py` |

All APIs transport checked cohort records in the standard wire representation. The producer reads the corpus, the desk publishes from the stream, and the replay validates and reads full snapshots after real publications.

## Wire and boundary cases


| ID | Observable case | Core file | Regression test |
|---|---|---|---|
| TRAP-32 | Large signed values that cancel leave a nonzero exact residual. | `residualdesk/dataset/model.py` | `tests/test_dataset.py::TestDataset::test_signed_cancellation` |
| TRAP-33 | A replay of a cohort with an odd number of named samples reads all of them. | `residualdesk/exports/replay.py` | `tests/test_exports.py::TestExports::test_odd_membership_complete` |
| TRAP-49 | Independent snapshot results stay separated despite reuse of names and sample IDs. | `residualdesk/ledger/store.py` | `tests/test_ledger.py::TestLedger::test_per_snapshot` |
| TRAP-26 | Replaying a direct duplicate does not rewrite the current published row. | `residualdesk/ledger/desk.py` | `tests/test_ledger.py::TestLedger::test_committed_duplicate_keeps_total` |
