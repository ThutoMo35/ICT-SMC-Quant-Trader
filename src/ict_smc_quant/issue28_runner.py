"""Explicit bounded public-candle input, paper-only cycle and read-only report.

The public connector is the caller, not this CLI. Supply the exact scoped
100-row envelope and actual receipt time immediately after retrieval. There
are no broker credentials, network side effects or order APIs here.
"""
from __future__ import annotations

import argparse
from collections import Counter
import json
from math import fsum
import os
from pathlib import Path
import sqlite3
import stat

from . import issue28_issuance as ledger_core

MAX_INPUT_BYTES = 256 * 1024
COSTS = (0, 6, 12)
EXPECTED_FAILURES = (ValueError, TypeError, KeyError, IndexError, OSError,
                     sqlite3.Error, OverflowError, RecursionError, RuntimeError)
STATUSES = ("no_signal", "prior_candidate_pending", "confirmed", "unconfirmed",
            "missed_clock_regression", "missed_commit_deadline",
            "missed_unconfirmed", "missed_outcome_window", "scored")


def _base():
    return {"order_authority": False, "actual_fills": 0,
            "provider_receipt_attested": False, "account_pnl": None}


def _absolute(path):
    p = Path(path).expanduser().absolute()
    if p.resolve(strict=True) != p:
        raise ValueError("redirected path refused")
    return p


def _pairs(pairs):
    result = {}
    for k, v in pairs:
        if k in result:
            raise ValueError("duplicate JSON member")
        result[k] = v
    return result


def _invalid_constant(_):
    raise ValueError("nonfinite JSON constant")


def load_input(path):
    p = _absolute(path)
    if not stat.S_ISREG(p.stat().st_mode):
        raise ValueError("regular input file required")
    flags = os.O_RDONLY | getattr(os,"O_NOFOLLOW",0) | getattr(os,"O_NONBLOCK",0) | getattr(os,"O_BINARY",0)
    fd = os.open(p,flags)
    with os.fdopen(fd,"rb") as stream:
        info=os.fstat(stream.fileno())
        if not stat.S_ISREG(info.st_mode) or not 0 < info.st_size <= MAX_INPUT_BYTES:
            raise ValueError("invalid input size")
        raw=stream.read(MAX_INPUT_BYTES+1)
    if len(raw)>MAX_INPUT_BYTES:
        raise ValueError("invalid input size")
    return json.loads(raw.decode("utf-8"),object_pairs_hook=_pairs,parse_constant=_invalid_constant)


def validate_input(envelope):
    # Use the real caller clock, not the file's timestamp as a test clock.
    now=ledger_core._clock_ms()
    received,latest,rows,raw_sha,envelope_sha,_=ledger_core._input(envelope,now,scan_latest=False)
    return {**_base(),"status":"input_valid","symbol":"BTCUSDT","venue":"BINANCE_FUTURES_USDM",
            "interval":"15m","caller_received_ms":received,"validated_ms":now,
            "closed_rows":len(rows),"latest_open_ms":latest,"raw_rows_sha256":raw_sha,
            "envelope_sha256":envelope_sha,"freshness_checked":True,"scanner_executed":False}


def _compact(result,allowed):
    if result.get("order_authority") is not False or result.get("status") not in allowed:
        raise ValueError("unexpected ledger operation result")
    compact={"status":result["status"]}
    for kind,key in (("observation","receipt_id"),("confirmation","confirmation_id"),("outcome","outcome_id")):
        if result.get(kind) is not None:
            compact[key]=result[kind][key]
    if "receipt_id" in result:
        compact["receipt_id"]=result["receipt_id"]
    return compact


def cycle(ledger,envelope):
    result={**_base(),"cohort":ledger.cohort,"prospective":not ledger.fixture,
            "status":"cycle_completed","settlement":None,"observation":None,
            "duplicate_candle":False}
    stage="settlement"
    try:
        result["settlement"]=_compact(ledger.settle(envelope),
            {"no_pending_candidate","not_due","scored","missed_unconfirmed","missed_outcome_window"})
        stage="observation"
        result["observation"]=_compact(ledger.observe(envelope),set(STATUSES)|{"duplicate_candle"})
        result["duplicate_candle"]=result["observation"]["status"]=="duplicate_candle"
    except (KeyboardInterrupt,*EXPECTED_FAILURES) as exc:
        # A write may have become durable before an interruption. Never claim
        # an empty ledger or roll back an earlier confirmed settlement.
        result.update(status="interrupted" if isinstance(exc,KeyboardInterrupt) else "rejected",
                      stage=stage,review_ledger=True)
    return result


def report(ledger):
    records=ledger.records()  # ledger semantically verifies immutable receipts
    counts=Counter(r["status"] for r in records)
    if set(counts)-set(STATUSES):
        raise ValueError("unrecognized outcome status")
    scored=[r["outcome"] for r in records if r["status"]=="scored"]
    metrics={}
    for cost in COSTS:
        values=[r["net_log_bps"][str(cost)] for r in scored]
        metrics[str(cost)]={"mean_net_log_bps":fsum(values)/len(values) if values else None,
                            "positive_rate":sum(v>0 for v in values)/len(values) if values else None}
    return {**_base(),"status":"report","cohort":ledger.cohort,"prospective":not ledger.fixture,
            "observation_count":len(records),"scored_count":len(scored),
            "confirmed_count":sum(r["confirmation"] is not None and r["confirmation"]["status"]=="confirmed" for r in records),
            "pending_count":counts["confirmed"]+counts["unconfirmed"],
            "missed_count":sum(counts[k] for k in STATUSES if k.startswith("missed_")),
            "status_counts":{k:counts[k] for k in STATUSES},
            "cost_metrics":metrics,"metric_scope":"hypothetical_signed_log_return_after_fixed_bps",
            "cumulative_duplicate_count":None}


class _Parser(argparse.ArgumentParser):
    def error(self,message):
        raise ValueError("invalid command arguments")


def _parser():
    root=_Parser(description=__doc__)
    commands=root.add_subparsers(dest="command",required=True)
    for name in ("validate-input","cycle","report"):
        command=commands.add_parser(name)
        if name!="report":
            command.add_argument("--input",required=True)
        if name!="validate-input":
            command.add_argument("--state-dir",required=True)
    return root


def _state_path(root):
    path=_absolute(root)
    if not path.is_dir():
        raise ValueError("existing state directory required")
    return path/ledger_core.LIVE_DB


def main(argv=None):
    stage="arguments"
    try:
        args=_parser().parse_args(argv)
        if args.command=="report":
            stage="report"
            data=report(ledger_core.Issue28Ledger(_state_path(args.state_dir),read_only=True))
        else:
            stage="input"
            envelope=load_input(args.input)
            data=validate_input(envelope)   # before any ledger creation or migration
            if args.command=="cycle":
                stage="ledger"
                ledger=ledger_core.Issue28Ledger(_state_path(args.state_dir))
                data=cycle(ledger,envelope)
    except (KeyboardInterrupt,*EXPECTED_FAILURES) as exc:
        data={**_base(),"status":"interrupted" if isinstance(exc,KeyboardInterrupt) else "rejected",
              "stage":stage,"review_ledger":stage in ("ledger","report")}
    print(json.dumps(data,sort_keys=True,allow_nan=False))
    return 0 if data["status"] in ("input_valid","report","cycle_completed") else 2


if __name__=="__main__":
    raise SystemExit(main())
