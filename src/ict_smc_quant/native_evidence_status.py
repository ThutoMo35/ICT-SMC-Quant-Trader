"""Redacted read-only cockpit projection of an existing native service archive."""
from datetime import datetime, timezone
import os
from pathlib import Path

from .native_forward_evidence import review
from .native_mt5_probe import common_directory


def native_evidence_summary(*, now=None):
    """Never send a challenge, inspect credentials, or infer order authority.

    An explicit local server environment override permits a configured archive
    on any OS; otherwise only the Windows MT5 default is considered.
    """
    observed = datetime.now(timezone.utc) if now is None else datetime.fromtimestamp(now, timezone.utc)
    base = {
        "reviewed_at_utc": observed.isoformat(), "archive_status": "unavailable",
        "service_status": "unknown", "heartbeat_fresh": None,
        "market_service_status": "unknown", "market_heartbeat_fresh": None,
        "market_archive_status": "unknown", "market_validated_receipts": None,
        "market_invalid_receipts": None, "market_series": None,
        "historical_checks": None, "historical_check_called": None,
        "historical_check_passed": None, "invalid_archives": None,
        "latest_historical_observed_at": None,
        "evidence_type": "local_archive_unattested",
        "archive_completeness_verified": False, "official_baseline_verified": False,
        "actual_fill_verified": False, "strategy_pnl_verified": False,
        "forward_profitability_verified": False, "order_authority": False,
        "execution_authorized": False, "order_submitted": False,
    }
    override = os.environ.get("ICTSMC_NATIVE_COMMON_DIR")
    if not override and os.name != "nt":
        return dict(base, archive_status="not_configured")
    try:
        common = Path(override) if override else common_directory()
        if not common.is_absolute():
            raise ValueError("absolute common directory required")
        # The separately versioned native market adapter may be unavailable
        # in an older release. Its absence must never block archive review.
        try:
            from .native_market_snapshot import status as market_status
            market = market_status(common, now=int(observed.timestamp()))
            if market.get("status") in {"market_service_ready", "market_service_not_ready"} and type(market.get("native_market_heartbeat_fresh")) is bool:
                base.update(market_service_status=market["status"], market_heartbeat_fresh=market["native_market_heartbeat_fresh"])
        except (ImportError, OSError, ValueError, TypeError, OverflowError, AttributeError):
            pass
        try:
            from .native_market_snapshot import review_market_archive
            archive = review_market_archive(common, now=int(observed.timestamp()))
            if archive["status"] in {"local_market_archive_observed", "market_archive_missing_or_incomplete"}:
                keys = ("symbol", "timeframe", "requested_bars", "closed_bars", "series_status",
                        "nonuniform_bar_intervals", "local_observed_utc", "quote_status", "server_time_mapping_verified")
                # The underlying archive review is bounded to 256 receipts;
                # do not pass through raw receipts or prices.
                series = [{k: row[k] for k in keys} for row in archive["series"]]
                base.update(market_archive_status=archive["status"],
                            market_validated_receipts=archive["validated_receipts"],
                            market_invalid_receipts=archive["invalid_receipts"], market_series=series)
        except (ImportError, OSError, ValueError, KeyError, TypeError, OverflowError, AttributeError):
            pass
        result = review(common, now=int(observed.timestamp()))
    except FileNotFoundError:
        return dict(base, archive_status="not_configured")
    except (OSError, UnicodeError, ValueError, TypeError, OverflowError, AttributeError):
        # Paths, credentials, account identifiers and exception details must
        # not escape this read-only projection.
        return base
    latest = result["latest_historical_check"]
    return dict(base,
        reviewed_at_utc=result["reviewed_at_utc"],
        archive_status=result["status"],
        service_status=result["native_service_current_status"],
        heartbeat_fresh=result["fresh_heartbeat_observed"],
        historical_checks=result["historical_checks"],
        historical_check_called=result["historical_check_called"],
        historical_check_passed=result["historical_check_passed"],
        invalid_archives=result["invalid_archives"],
        latest_historical_observed_at=latest["observed_at"] if latest else None,
    )
