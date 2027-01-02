"""Review previously consumed native demo check receipts, never rerun a check.

Local archive continuity is distinct from live fills or a broker-attested
account/day baseline. The existing source and service remain unchanged.
"""
from __future__ import annotations

from collections import Counter
from datetime import datetime, timezone
import json
import math
from pathlib import Path
import re
import time

from .native_adaptive_check import _names, _parse_receipt
from .native_adaptive_service import _scope, status
from .native_mt5_probe import NativeDiagnosticError,_safe_path, TTL_SECONDS
from .native_mt5_risk import _read

MAX_ARCHIVE = 2048
FILE_PATTERN = re.compile(r"ICTSMC_native_adaptive_([a-f0-9]{32})\.consumed")


def _read_archived(common, nonce, server, login, now):
    """Check archive integrity against the one-use marker, not freshness.

    Original verify() consumed this marker only after checking receipt age.
    Legacy markers do not independently attest when the original verification
    ran. This function cannot convert historical receipts into fresh authority.
    """
    req, reply, used = _names(common, nonce)
    request, _ = _read(req)
    if len(request) != 7:
        raise NativeDiagnosticError("invalid archived request")
    if request[2:4] != [server, login]:
        return None
    res, digest = _read(reply)
    if len(res) != 12:
        raise NativeDiagnosticError("invalid archived response")
    lines, _ = _read(used)
    marker = json.loads("\n".join(lines))
    if marker != {"challenge":nonce, "receipt_sha256":digest, "order_authority":False} or marker.get("order_authority") is not False:
        raise NativeDiagnosticError("consumed receipt hash or marker mismatch")
    issued, observed = int(request[-1]), int(res[6])
    if not 0 < issued <= now+5 or not issued-5 <= observed <= min(now+5,issued+TTL_SECONDS):
        raise NativeDiagnosticError("invalid archived observation window")
    # Reuse exact field and numerical validation (including scope and demo).
    # Validate relative to the file's original observation, not current time.
    # This is explicitly not a freshness test or authorization.
    result = _parse_receipt(request,res,digest,nonce,now=max(issued,observed))
    return {
        "observed_at":datetime.fromtimestamp(observed,timezone.utc).isoformat(),
        "status":result["status"],"symbol":result["symbol"],"side":result["side"],
        "equity":result["equity"],"positions":result["positions"],"pending_orders":result["pending_orders"],
        "check_called":result["check_called"],"broker_check_passed":result["broker_check_passed"],
        "observations_stable":result["observations_stable"],"gross_stop_risk":result["existing_gross_stop_loss"],
        "used_margin":result["observed_used_margin"],"free_margin":result["observed_free_margin"],
        "receipt_sha256":digest,"order_submitted":False,"execution_authorized":False,
    }


def review(common: Path, *, now=None):
    """Review scoped history, classify gaps/invalid archives, select flat reference.

    A flat, stable, broker-check-passed sample is a prospective diagnostic
    reference only. Account movements may be manual trades or deposits; no
    attribution/performance curve or daily equity baseline can be inferred.
    """
    now=int(time.time() if now is None else now)
    common=_safe_path(common,directory=True)
    _,server,login=_scope(common)
    paths=[]
    for path in common.glob("ICTSMC_native_adaptive_*.consumed"):
        match=FILE_PATTERN.fullmatch(path.name)
        if match:
            paths.append(match[1])
            if len(paths)>MAX_ARCHIVE:
                raise NativeDiagnosticError("archive review limit exceeded")
    valid=[];invalid=other=0;seen=set()
    for nonce in sorted(paths):
        try:
            row=_read_archived(common,nonce,server,login,now)
            if row is None:
                other+=1
                continue
            if row["receipt_sha256"] in seen:
                raise NativeDiagnosticError("duplicate archived receipt")
            valid.append(row);seen.add(row["receipt_sha256"])
        except (OSError,UnicodeError,ValueError,TypeError,OverflowError,AttributeError):
            invalid+=1
    valid.sort(key=lambda x:(x["observed_at"],x["receipt_sha256"]))
    flat=[x for x in valid if x["broker_check_passed"] and x["observations_stable"]
          and x["positions"]==x["pending_orders"]==0 and x["equity"]>0
          and x["gross_stop_risk"]==x["used_margin"]==0
          and x["free_margin"] is not None and math.isclose(x["free_margin"],x["equity"],rel_tol=1e-8,abs_tol=.01)]
    baseline=flat[0] if flat and not invalid else None
    latest=valid[-1] if valid else None
    current=status(common, now=now)
    counts=Counter(row["status"] for row in valid)
    return {"status":"archive_review_complete" if valid and not invalid else "archive_review_incomplete",
            "reviewed_at_utc":datetime.fromtimestamp(now,timezone.utc).isoformat(),
            "native_service_current_status":current["status"],"fresh_heartbeat_observed":current["heartbeat_fresh"],
            "historical_checks":len(valid),"invalid_archives":invalid,"other_scope_ignored":other,
            "historical_status_counts":dict(sorted(counts.items())),
            "historical_check_called":sum(row["check_called"] for row in valid),
            "historical_check_passed":sum(row["broker_check_passed"] for row in valid),
            "first_flat_diagnostic_reference":baseline,"latest_historical_check":latest,
            "observed_account_equity_change":(latest["equity"]-baseline["equity"] if baseline and latest and latest["equity"]>0 else None),
            "history":valid,"archive_completeness_verified":False,
            "official_baseline_verified":False,"policy_day_verified":False,
            "strategy_pnl_verified":False,"actual_fill_verified":False,
            "forward_profitability_verified":False,"evidence_type":"local_archive_unattested",
            "order_submitted":False,"execution_authorized":False,"order_authority":False}
