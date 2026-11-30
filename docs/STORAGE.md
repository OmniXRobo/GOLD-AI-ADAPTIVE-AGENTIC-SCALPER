# Storage management

Code: `gold_ai/storage_manager.py`, worker `storage_manager`, API `/api/storage`, card on the **Adaptive AI** page.

| Disk used | Action |
|---|---|
| ≥ 70 % | warning alert (audit log + `storage:alerts`) |
| ≥ 80 % | safe cleanup (only when `storage_auto_cleanup` is true) |
| ≥ 90 % | critical alert |
| ≥ 95 % | self-healing backtests, trade-history replay and the adaptive review pause; ticks, positions and risk keep running |

Safe cleanup removes: app logs older than `log_retention_days` (7), `*.tmp` files under the data folder older than
`temp_retention_hours` (24), decision/analysis records older than `analysis_retention_days` (14) after writing them
to `<data_dir>/archive/decisions/<month>.jsonl.gz` and reading them back, and owner-listed `storage_extra_log_dirs`.
It never touches trades, users, the audit log, configuration or the tick archive. Ticks older than
`tick_retention_days` (30 on the VPS) are moved to verified gzip files by the separate `tick_retention` worker.

`storage_auto_cleanup` defaults to **false**: the manager measures and alerts, but deletes nothing automatically until
the owner approves the retention policy. A manual "Run safe cleanup" button (owner) is on the Adaptive AI page.

## One-off fresh start
`python -m gold_ai --config config.local.json reset-virtual --items A1,...,A8 --approved-by "<who, where>"`
(service stopped). Every row is first written to `backups/pre-reset-<time>.jsonl.gz` and counted back; then the
chosen items are deleted. Item list: docs/audit/STORAGE_AUDIT_2026-11-30.md. After deleting rows, SQLite needs
`VACUUM` (service stopped, free disk about the size of the remaining data) to give the space back to Windows.

## Rollback
The archive file holds every deleted row as JSON lines (`{"kind": <table>, "row": {...}}`); rows can be re-inserted
from it. Ticks moved by A7/A8 stay readable from `data/tick_archive`.
