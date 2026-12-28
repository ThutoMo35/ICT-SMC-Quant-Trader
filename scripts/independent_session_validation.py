"""Historical replication of the frozen matrix; no network or order route."""
from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
from datetime import datetime, timezone, timedelta
from pathlib import Path
from zipfile import ZipFile

from ict_smc_quant.historical_data import parse_binance_usdm_klines
from ict_smc_quant.session_matrix import evaluate_session_matrix

UTC = timezone.utc
START = datetime(2025, 7, 1, tzinfo=UTC)
SPLIT = datetime(2025, 10, 1, tzinfo=UTC)
END = datetime(2026, 1, 1, tzinfo=UTC)
SYMBOLS = ("BTCUSDT", "ETHUSDT", "XRPUSDT")
BASE = "https://data.binance.vision/data/futures/um/monthly/klines/"


def qualifies(value):
    """Strict research screen, never a sizing or execution permission."""
    return (value["n"] >= 100 and value["days"] >= 30
            and value["mean_bps"] is not None and value["mean_bps"] > 0
            and value["profit_factor"] is not None and value["profit_factor"] >= 1.2
            and value["daily_positive"] is not None and value["daily_positive"] >= .6
            and value["sharpe_ratio"] is not None and value["sharpe_ratio"] > 0
            and value["drawdown"] <= .2)


def select_training_cell(cells):
    """Selection reads training only. Holdout cannot change the selected identity."""
    candidates = [x for x in cells if qualifies(x["train"]["12"])]
    return min(candidates, key=lambda x: (-x["train"]["12"]["mean_bps"],
               -x["train"]["12"]["n"], x["strategy"], x["bucket"]), default=None)


def load(root, symbol, retrieved_at):
    rows, sources = [], []
    for month in range(7, 13):
        name = f"{symbol}-15m-2025-{month:02d}.zip"
        path = root / name
        raw = path.read_bytes()
        digest = hashlib.sha256(raw).hexdigest()
        expected = (root / (name + ".CHECKSUM")).read_text().split()
        if len(expected) != 2 or expected[0].lower() != digest or expected[1] != name:
            raise ValueError(f"archive checksum/identity mismatch: {name}")
        with ZipFile(io.BytesIO(raw)) as archive:
            csv_name = name[:-4] + ".csv"
            if archive.namelist() != [csv_name]:
                raise ValueError(f"unexpected archive contents: {name}")
            with archive.open(csv_name) as stream:
                reader = csv.reader(io.TextIOWrapper(stream, encoding="utf-8"))
                first = next(reader)
                if first[0] != "open_time":
                    rows.append(first)
                rows.extend(reader)
        sources.append({"url": BASE + symbol + "/15m/" + name, "sha256": digest})
    batch = parse_binance_usdm_klines(rows, symbol=symbol, interval="15m",
                                      retrieved_at=retrieved_at, require_contiguous=True)
    if (batch.bars[0].timestamp != START or batch.bars[-1].timestamp != END-timedelta(minutes=15)
            or len(batch.bars) != (END-START).days*96):
        raise ValueError("archive does not cover complete frozen window")
    return batch, sources


def run(root, retrieved_at):
    reports = []
    for symbol in SYMBOLS:
        batch, sources = load(root, symbol, retrieved_at)
        matrix = evaluate_session_matrix(batch.bars, start=START, split=SPLIT, end=END, crypto=True)
        picked = select_training_cell(matrix["cells"])
        reports.append({"symbol": symbol, "bars": len(batch.bars), "sources": sources,
                        "normalized_sha256": batch.content_sha256,
                        "train_eligible_cells": sum(qualifies(c["train"]["12"]) for c in matrix["cells"]),
                        "examined_cells": len(matrix["cells"]),
                        "selected_training_cell": picked,
                        "holdout_pass": picked is not None and qualifies(picked["test"]["12"]),
                        "all_strategy_diagnostics": [c for c in matrix["cells"] if c["bucket"] == "ALL"],
                        "execution_authorized": False})
        print(symbol, reports[-1]["train_eligible_cells"], reports[-1]["holdout_pass"], flush=True)
    return {"protocol": "independent-session-validation-v1", "retrieved_at": retrieved_at.isoformat(),
            "window": [START.isoformat(), SPLIT.isoformat(), END.isoformat()],
            "cost_bps": [6, 12], "reports": reports, "historical_replication_not_prospective": True,
            "promotion_allowed": False, "execution_authorized": False}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("folder", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    result = run(args.folder, datetime.now(UTC))
    args.output.write_text(json.dumps(result, indent=2, allow_nan=False) + "\n")
