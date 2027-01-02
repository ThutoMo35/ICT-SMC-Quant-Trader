# Local workstation backup and recovery drill

**Scope:** version-independent workstation state created by `scripts/release_installer.py` under the selected data folder's `ICT-SMC-Brain-state` directory: telemetry and the embedded demo risk/lifecycle ledger, plus diagnostic history. This is not a market-data archive, credential backup, a signed release, recovery of real orders, or permission to trade. Separate canonical market-data stores, model artifacts, configuration and OS-backed credential recovery need their own separately validated procedures.

## Operator steps (offline only)

1. Pause all diagnostics, stop the workstation and broker manager, ensure any broker state is independently observed and no unresolved trading activity is being resumed, then close all processes that can write these databases. This is an operator precondition, not automatic process detection; SQLite can snapshot one database consistently but cannot atomically snapshot two unrelated databases while both are changing.
2. Pick an existing **private, access-controlled** parent directory, ideally on separate encrypted storage. The source and destination must differ; destination must not exist. Do not place copies in a public/shared folder, email them or upload them. These databases can contain account and research history. The script creates restrictive POSIX permissions and inherits the enclosing Windows ACL; it does not configure encryption or Windows ACLs.
3. From a trusted local release's `source` directory, use Python from that release. Replace the example paths with actual locations:

```powershell
python scripts/state_recovery.py backup "D:\Data\ICT-SMC-Brain-state" "E:\PrivateBackups\state-2026-12-28" --offline-confirmed
python scripts/state_recovery.py verify "E:\PrivateBackups\state-2026-12-28"
python scripts/state_recovery.py restore "E:\PrivateBackups\state-2026-12-28" "D:\Recovery\state-drill-2026-12-28"
```

All expected stores and schemas must be present. Missing stores fail rather than being represented as empty. Backup uses SQLite's backup API (including committed WAL records), then closes the snapshot in DELETE journal mode. The manifest includes file digests, file size, schema digest and allowlisted table counts, not record contents. Both backup and restored staging copies are checked with SQLite integrity and foreign-key checks. Verification rejects unexpected files, SQLite sidecars, digest/manifest discrepancies, missing tables and redirected paths. Existing targets are never overwritten. Partial outputs after normal exceptions are removed; after an abrupt machine/process failure, incomplete new directories are not valid backups until verified, and must be quarantined. Copies are fsynced; power-loss/storage-device durability has not been certified. The manifest is not signed and cannot defend against deliberate replacement of both data and manifest; protect the backup medium independently. Do not load untrusted snapshots.

### Current schema and legacy snapshots (v0.3.47)

New backups use manifest version 2, contract `workstation-v2`. The
expected schema is derived from the actual telemetry, demo-ledger and
diagnostic constructors, and binds named tables, columns, constraints,
keys and indexes. Counts now include timezone preferences, MT5 episode
reviews, paper decisions/entries/cycles/outcomes and PDCA plans/checks/
actions, in addition to prior broker and diagnostic data. A missing
table, changed column/key/index, or unexpected schema object disqualifies
the snapshot rather than being represented as empty. A schema evolution
requires a reviewed contract/version change. A schema digest does not
authenticate record contents or establish that all intended historical
events were captured.

Old manifest-v1 backups remain readable only by explicit request.
Use the following commands from the trusted release, with actual paths:

```powershell
python scripts/state_recovery.py verify "E:\PrivateBackups\old-state" --allow-legacy
python scripts/state_recovery.py restore "E:\PrivateBackups\old-state" "D:\Recovery\old-stage" --allow-legacy
python scripts/state_recovery.py migrate-legacy "E:\PrivateBackups\old-state" "E:\PrivateBackups\v2-upgraded"
```

Legacy verification checks the original v1 file/table digests, not the
current schema. Legacy restore is explicitly `legacy_staged_only` and
requires schema migration review. The metadata migration to a new v2
backup succeeds only when the existing database bytes already contain
the complete current contract; it reuses the original snapshot timestamp
and verifies copied file digests. Neither the original snapshot nor
database bytes are modified. If an old backup is genuinely missing newer
tables, it can still be staged for offline investigation, but cannot be
qualified or silently upgraded by manufacturing empty history. Keep it
unchanged and use separately reviewed release-aware migration/recovery.
Never start the trading system on an unqualified legacy stage.

4. **Restore only stages a new directory**; it never switches the active installation, launches tasks, attaches a terminal or places an order. Verify before any inspection; application reopening may change a staged copy and therefore invalidate its original snapshot manifest, as expected. Keep the immutable backup separately. A recovered snapshot can contain stale account baselines and ambiguous submissions. No recovered ledger is authoritative for fresh broker state. Reconcile with independently authenticated current broker history, account identity, balances, positions and orders; unresolved submissions must remain blocked and no blind resubmission is permitted. Interrupted diagnostics are marked failed on loading and must be manually rerun. Actual activation/migration requires separate operator review and a tested rollback on the same Windows release. Never overwrite the original state during a drill.
5. Verify periodically and retain independently protected copies according to applicable privacy/retention rules. Record the release SHA, UTC time, manifest, tested recovery time, RPO/RTO expectations, storage location and operator; this local fixture drill does not establish an actual disaster RPO or RTO.

## Reproducible validation

```text
python -m pytest -q tests/test_state_recovery.py tests/test_state_recovery_schema.py tests/test_demo_ledger.py tests/test_telemetry.py tests/test_task_manager.py tests/test_release_installer.py
```

New tests use only temporary directories and synthetic broker fixtures. They exercise round-trip backup/staging of a completed diagnostic, an interrupted diagnostic, telemetry event, exposure receipt and unresolved submission; read-only inventory remains stale and not reconciled, and the unresolved fixture cannot be retried or marked broker-accepted without reconciliation. The version-2 drill also restores actual synthetic paper-runtime decisions, entries, outcomes, cycles and linked PDCA Plan/Check/Act receipts; the reopened store reproduces identical performance/coverage and action records. Other tests exercise live committed WAL capture, no overwrite, missing databases, modified data, corruption, missing schema and redirected sources. No real account data or credentials are read, no real order routes are invoked.

**Remaining release blockers:** independently authenticate actual Windows installer/upgrade/rollback and ACLs; signed release/update trust chain; exact activation dependency and secret audit; security/penetration review and operational monitoring; actual offline backup restore drill on the owner-controlled installation; tested canonical data/model/config retention and recovery; actual broker commissioning and prospective risk/strategy evidence. Gate #9 remains blocked until all required receipts are reviewed. No live trading authorization.
