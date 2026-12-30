"""Run the frozen five variants x two spreads on a fixed pair of reviewed files.

No lockbox or arbitrary input scope. Independent replay state per scenario.
An exclusive output path preserves the original base-only receipt.
"""
import argparse
from concurrent.futures import ProcessPoolExecutor
from datetime import datetime
import json
from pathlib import Path

from ema20_histdata_development import EXPECTED, PLAN_SHA, CLOCK_SHA, NY, UTC, ticks
from ict_smc_quant.ema20_channel import VARIANTS, replay_channel_ticks
from ict_smc_quant.tick_data import sha256_file

# Reviewed XAUUSD January/July files, not a proxy for the user's MT5
# broker. Price-grid increments derived from all observed bid/ask
# decimals (0.001 USD); broker specifications remain unavailable.
XAU_EXPECTED = {
    "202401": "5b73733b7e1fcc5f10943602d83e54396338f7e106a2f80f03605eabf37a8990",
    "202407": "cec29b35b592b3ca9810b84e0af81ea6e84af78d1d16f22e2ee2eb4bddb7c810",
}
XAU_CLOCK_SHA = "df5f9c398acf7333f3dd01d8eac5cb4b49aa5f3c625f57468a44d560025d2878"

def study(instrument):
    if instrument == "EURUSD":
        return EXPECTED, CLOCK_SHA, .00001
    if instrument == "XAUUSD":
        return XAU_EXPECTED, XAU_CLOCK_SHA, .001
    raise ValueError("unreviewed development instrument")


SCENARIOS = tuple((month, variant, spread) for month in EXPECTED
                  for variant in VARIANTS for spread in (1, 2))


def run_one(task):
    directory, instrument, month, variant, spread = task
    expected, clock_sha, grid = study(instrument)
    digest = expected[month]
    yr, m = int(month[:4]), int(month[4:])
    start = datetime(yr, m, 1, tzinfo=NY).astimezone(UTC)
    end = datetime(yr, m+1, 1, tzinfo=NY).astimezone(UTC)
    path = directory / f"{instrument}_{month}.zip"
    if sha256_file(path) != digest:
        raise ValueError("development archive checksum mismatch")
    r = replay_channel_ticks(ticks(path, month, digest, instrument=instrument), instrument=instrument,
        venue="HistData", source_id="HistData", start=start, end=end,
        tick_size=grid, variant=variant, spread_multiplier=spread)
    r.update(month=month, archive_sha256=digest, clock_review_sha256=clock_sha,
             broker_tick_spec_verified=False, quote_granularity_assumption=grid)
    return r


def validate_matrix(runs, instrument="EURUSD"):
    expected, clock_sha, grid = study(instrument)
    if tuple((r["month"], r["variant"], r["spread_multiplier"]) for r in runs) != SCENARIOS:
        raise ValueError("incomplete or unordered fixed study matrix")
    for r in runs:
        if (r["instrument"] != instrument or r["archive_sha256"] != expected[r["month"]]
                or r["clock_review_sha256"] != clock_sha
                or r["quote_granularity_assumption"] != grid
                or r["broker_tick_spec_verified"] is not False
                or r["execution_authorized"] is not False
                or r["promotion_allowed"] is not False):
            raise ValueError("scenario scope or authority mismatch")
    for month in EXPECTED:
        rows = [r for r in runs if r["month"] == month]
        if len({(r["tick_count"], r["completed_bid_bars"], r["gap_count_gt_60s"])
                for r in rows}) != 1:
            raise ValueError("scenario source coverage differs")
    return runs


def main():
    p = argparse.ArgumentParser()
    p.add_argument("directory", type=Path)
    p.add_argument("output", type=Path)
    p.add_argument("--instrument", choices=("EURUSD","XAUUSD"), default="EURUSD")
    p.add_argument("--workers", type=int, choices=(1,2,3,4), default=2)
    a = p.parse_args()
    if a.output.exists():
        raise FileExistsError(a.output)
    source = Path(__file__).resolve().parents[1]
    _, clock_sha, _ = study(a.instrument)
    if (sha256_file(source / "docs/research/2026-12-30-ema20-channel-m5-plan.md") != PLAN_SHA
            or sha256_file(a.directory / "clock-review.json") != clock_sha):
        raise ValueError("plan/clock evidence digest mismatch")
    tasks = [(a.directory, a.instrument, *scenario) for scenario in SCENARIOS]
    runs = []
    with ProcessPoolExecutor(max_workers=a.workers) as pool:
        for r in pool.map(run_one, tasks):
            runs.append(r)
            print({k: r[k] for k in ("month","variant","spread_multiplier",
                                     "closed_trades","unresolved")}, flush=True)
    validate_matrix(runs, a.instrument)
    out = dict(plan_sha256=PLAN_SHA, holdout_accessed=False,
        mode="development_fixed_variant_spread_matrix", instrument=a.instrument,
        source_code_sha256=sha256_file(source/"src/ict_smc_quant/ema20_channel.py"),
        parser_sha256=sha256_file(Path(__file__).with_name("ema20_histdata_development.py")),
        script_sha256=sha256_file(Path(__file__)), runs=runs,
        spread_stress="recomputed quote-side spread at 2x; actual slippage not established",
        execution_authorized=False, promotion_allowed=False)
    with a.output.open("x") as f:
        json.dump(out,f,indent=2,allow_nan=False)


if __name__ == "__main__":
    main()
