# Dataset identity, Parquet storage and ingestion receipts

## Permanent dataset serials

Every ingestion receives a monotonic serial allocated transactionally by
\`DatasetCatalog\`:

\`DS-YYYYMMDD-NNNNNN\`

Example: \`DS-20261226-000042\`.

- The date is the UTC date the serial is reserved.
- The sequence is unique for that UTC date across all dataset types and instruments.
- Re-ingesting the same source creates a new serial; it never overwrites an older
  ingestion.
- \`dataset_id\` additionally includes instrument and dataset type.
- The source file SHA-256, source identifier, creation time, manifest and receipt
  bind the serial to its exact ingestion.
- Failed attempts may leave a reserved serial; serials are never recycled.

Keep the serial in filenames, Parquet metadata/rows, research source IDs,
manifests, logs and bug reports. Do not use filenames as the dataset identity.

## Partitioned Parquet

Install the optional dependency:

\`\`\`bash
python -m pip install -e ".[parquet]"
\`\`\`

The catalog writes partitioned Parquet below:

\`\`\`text
data/parquet/
  dataset_serial=DS-YYYYMMDD-NNNNNN/
    instrument=EURUSD/
      year=2023/
        month=1/
          part-0.parquet
\`\`\`

Partitions are separated by ingestion serial, instrument, year and month.
Parquet output files are individually SHA-256 hashed and listed in the manifest.
Raw CSV/BI5 source files should remain immutable and outside Git.

## M1 Bid ingestion example

\`\`\`python
from ict_smc_quant.m1_data import load_m1_bid_csv
from ict_smc_quant.dataset_catalog import DatasetCatalog
from ict_smc_quant.dataset_adapters import persist_m1_bid_dataset, m1_bid_to_market_bars
from ict_smc_quant.research_pipeline import run_research_cycle

dataset = load_m1_bid_csv(
    "download/eurusd-m1-bid-2023-01-01-2024-01-01.csv",
    instrument="EURUSD",
    source_id="dukascopy_m1_bid",
)
with DatasetCatalog() as catalog:
    identity, receipt = persist_m1_bid_dataset(dataset, catalog)
    bars = m1_bid_to_market_bars(
        dataset, venue="DUKASCOPY", dataset_serial=identity.dataset_serial
    )
    cycle = run_research_cycle(
        bars,
        issued_at=bars[-1].received_at,
        dataset_serial=identity.dataset_serial,
    )
    print(identity.dataset_serial, receipt.receipt_sha256, cycle.cycle_id)
\`\`\`

The adapter treats the CSV timestamp as bar-open UTC and sets the research
event time to bar close. Its default receipt time is the close time, an explicit
availability assumption—not observed historical feed-receipt telemetry.
Use actual receipt timestamps when available. The source is Bid-only; no Ask
price or spread is synthesized. It is not suitable for execution-cost validation.

## Manifest and receipt

Each completed serial has an immutable JSON manifest under \`data/manifests/\`.
It records dataset type, instrument, source, source hash, schema, row count,
coverage start/end, missing interval count, storage location, Parquet file hashes
and caller-supplied metadata.

The returned ingestion receipt includes the serial, row count, coverage,
missing-interval count, source hash, manifest location, Parquet location and
receipt hash. Preserve receipts with research results and experiment records.

## Cross-validation policy

The normalized comparison helper \`cross_validate_tick_quotes\` compares
independent quote streams by UTC timestamp and Bid/Ask price tolerance. Use
independent downloader/decoder outputs such as Dukascopy BI5 parsing and
\`dukascopy-node\`, and separately inspect BI5 decode output against
\`duka-data\` and \`dukascopy-node\` decoded CSV.

- Normalize each source to UTC timestamp, Bid, Ask and source-specific sequence.
- Preserve each source file hash and downloader/decoder version.
- Compare row counts, timestamp coverage, missing/extra timestamps, duplicates,
  Bid/Ask differences and volume semantics.
- Record discrepancies; never average prices, overwrite one source with another,
  or declare agreement from a small synthetic fixture.
- \`FX-1-Minute-Data\` is a secondary M1 comparison source, not tick-level truth.
- XAUUSD sample repositories are research fixtures, not broker truth.
- Confirm data licensing and redistribution rights independently of code licences.

The helper uses exact timestamp matching and returns mismatch examples; it does
not download data or certify either source as authoritative.

## Research lineage

\`m1_bid_to_market_bars\` carries the dataset serial in each MarketBar source ID.
\`run_research_cycle(dataset_serial=...)\` incorporates it into cycle identity
and exposes it on the resulting ResearchCycle. Thus scanner/forecast results
can be traced to the precise ingestion. Research quality gates remain active.

This integration is historical research only. It has no MT5 account connection,
broker order API, demo routing or live trading capability.
