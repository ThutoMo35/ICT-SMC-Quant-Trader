"""Reproduce existing protected scanner baseline outcomes, then stress only.
Run from the installed checkout with python -m scripts.drawdown_stress_replay.
No strategy changes, no requests to market or broker.
"""
from dataclasses import asdict
from datetime import datetime,timezone
import hashlib,json,os
from pathlib import Path
from ict_smc_quant.replay import _bundled_rows,evaluate
from ict_smc_quant.historical_data import parse_binance_usdm_klines
from ict_smc_quant.scanner import scan_bars,ScannerConfig
from ict_smc_quant.drawdown_stress import conditional_drawdown_at_risk,trade_sequence_stress

repo=Path(__file__).resolve().parents[1]
batch=parse_binance_usdm_klines(_bundled_rows(),symbol="BTCUSDT",interval="15m",
    retrieved_at=datetime(2026,12,26,0,0,2,tzinfo=timezone.utc),require_contiguous=True)
bars=batch.bars
candidates=scan_bars(bars,ScannerConfig())
# Exact run_exact_scanner existing fixed windows and delay.
windows=[(s,min(s+1344,len(bars))) for s in range(2880,len(bars)-1343,1344)]
out={"source":"previously observed repository bundled Binance BTCUSDT 15m fixture",
     "bars":len(bars),"raw_bar_digest":batch.content_sha256,
     "first":bars[0].timestamp.isoformat(),"last":bars[-1].timestamp.isoformat(),
     "evaluation_first":bars[windows[0][0]].timestamp.isoformat(),
     "evaluation_last":bars[windows[-1][1]-1].timestamp.isoformat(),
     "folds":len(windows),"rules":"existing deterministic scanner, unchanged; two-bar delay, fourth-bar close, nonoverlap, conflicts skipped",
     "scanner_file_sha256":hashlib.sha256((repo/"src/ict_smc_quant/scanner.py").read_bytes()).hexdigest(),
     "replay_file_sha256":hashlib.sha256((repo/"src/ict_smc_quant/replay.py").read_bytes()).hexdigest(),
     "paths":{},"scope":"historical previously observed replay; indicative closure log-return proxy; no mark-to-market, actual fills, funding or demo; no selection/promotion","execution_authorized":False}
for cost in (6,12):
    outcomes=[]
    for start,end in windows:
        evaluate(bars,candidates,start,end,cost,2,outcome_sink=outcomes)
    assert all(b[0]>a[0] for a,b in zip(outcomes,outcomes[1:]))
    values=[v for _,v in outcomes]
    d=conditional_drawdown_at_risk(values,return_unit="log_return",confidence=.95)
    stress=trade_sequence_stress(values,return_unit="log_return",replications=10000,block_size=5,seed=17)
    out["paths"][str(cost)]={"trade_count":len(values),"outcomes_sha256":hashlib.sha256(json.dumps([(t.isoformat(),v) for t,v in outcomes],separators=(",",":")).encode()).hexdigest(),
        "cdar":asdict(d),"stress":stress,"return_basis":"fixed unit-notional net signed log-returns after declared round-trip cost, not actual account returns"}
    print(cost,len(values),d.conditional_drawdown_at_risk,stress["trade_permutation"]["p99_max_drawdown"],stress["moving_block_bootstrap"]["p99_max_drawdown"],flush=True)
(repo/"docs/research/2026-12-28-stage3-drawdown-stress.json").write_text(json.dumps(out,indent=2,allow_nan=False))
