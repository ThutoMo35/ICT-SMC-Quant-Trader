"""Explicit local display preference, independent of event/risk clocks."""
from datetime import datetime, timezone, timedelta
import re
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

DEFAULT_DISPLAY_ZONE = "Africa/Gaborone"
_ALIASES = {"GMT+2","GMT+02","GMT+02:00","UTC+2","UTC+02","UTC+02:00","+02:00","CAT"}
_RISK_POLICY_ZONE = "Africa/Gaborone"


def normalize_display_zone(value):
    if not isinstance(value,str) or not 1<=len(value)<=128 or value.strip()!=value:
        raise ValueError("An exact IANA display timezone or GMT+2 is required")
    if value.upper() in _ALIASES:
        return DEFAULT_DISPLAY_ZONE
    # No path traversal, Windows identifiers, arbitrary TZ rules or geolocation.
    if not re.fullmatch(r"[A-Za-z0-9_+\-]+(?:/[A-Za-z0-9_+\-]+)*",value):
        raise ValueError("Invalid display timezone")
    if "/" not in value and value!="UTC":
        raise ValueError("Use an IANA timezone such as Africa/Gaborone or UTC")
    if value.startswith(("posix/","right/")):
        raise ValueError("Unsupported display timezone namespace")
    try:
        ZoneInfo(value)
    except (ZoneInfoNotFoundError,ValueError) as exc:
        raise ValueError("Unknown IANA display timezone") from exc
    return value


def _offset(minutes):
    if type(minutes) is not int or not -24*60<minutes<24*60:
        return None
    return f"{'+' if minutes>=0 else '-'}{abs(minutes)//60:02d}:{abs(minutes)%60:02d}"


def timezone_view(preference, *, now=None, host_offset_minutes=None):
    """Read-only view. Host offset is not enough to infer an IANA identity."""
    now=datetime.now(timezone.utc) if now is None else now
    if now.utcoffset()!=timedelta(0):
        raise ValueError("Timezone display clock must be UTC")
    zone=normalize_display_zone(preference["display_zone"])
    local=now.astimezone(ZoneInfo(zone))
    delta=local.utcoffset()
    if host_offset_minutes is None:
        try:
            host=now.astimezone().utcoffset()
            host_offset_minutes=int(host.total_seconds()/60) if host is not None else None
        except (OSError,ValueError,OverflowError):
            pass
    return dict(preference,display_zone=zone,default_display_zone=DEFAULT_DISPLAY_ZONE,
                utc_offset=_offset(int(delta.total_seconds()/60)),
                display_now=local.isoformat(),observed_at_utc=now.isoformat(),
                host_offset_hint=_offset(host_offset_minutes),
                locked_until_user_change=True,risk_policy_timezone=_RISK_POLICY_ZONE,
                execution_authorized=False)
