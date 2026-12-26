"""Point-in-time calendar and FX session context; advisory only."""
from dataclasses import dataclass
from datetime import datetime, time, timezone
from zoneinfo import ZoneInfo

# Indicative local session windows, not broker trading calendars.
WINDOWS = (
    ("sydney", "Australia/Sydney", 8, 17),
    ("tokyo", "Asia/Tokyo", 9, 18),
    ("london", "Europe/London", 8, 17),
    ("new_york", "America/New_York", 8, 17),
)
KILLZONES = (("london", "Europe/London", 7, 10),
             ("new_york", "America/New_York", 7, 10))

@dataclass(frozen=True, slots=True)
class TemporalContext:
    utc: datetime
    local: datetime
    year: int
    month: int
    day: int
    weekday: int
    iso_year: int
    iso_week: int
    quarter: int
    sessions: tuple[str, ...]
    killzones: tuple[str, ...]
    fx_weekend: bool
    session_overlap: bool
    broker_calendar_verified: bool = False

def temporal_context(at: datetime, display_zone: str = "UTC") -> TemporalContext:
    if at.tzinfo is None or at.utcoffset() is None:
        raise ValueError("explicit timezone required")
    utc = at.astimezone(timezone.utc)
    local = utc.astimezone(ZoneInfo(display_zone))
    ny = utc.astimezone(ZoneInfo("America/New_York"))
    # Indicative spot FX week: Sunday 17:00 through Friday 17:00 New York.
    weekend = (ny.weekday() == 5 or
               (ny.weekday() == 6 and ny.time() < time(17)) or
               (ny.weekday() == 4 and ny.time() >= time(17)))
    def active(windows):
        names = []
        if not weekend:
            for name, zone, start, end in windows:
                t = utc.astimezone(ZoneInfo(zone))
                if t.weekday() < 5 and start <= t.hour < end:
                    names.append(name)
        return tuple(names)
    sessions = active(WINDOWS)
    iso = local.isocalendar()
    return TemporalContext(utc, local, local.year, local.month, local.day,
                           local.weekday(), iso.year, iso.week,
                           (local.month-1)//3+1, sessions, active(KILLZONES),
                           weekend, len(sessions)>1)

def current_context(display_zone: str = "UTC") -> TemporalContext:
    """Wall-clock context for UI only; replay must pass its own event time."""
    return temporal_context(datetime.now(timezone.utc), display_zone)
