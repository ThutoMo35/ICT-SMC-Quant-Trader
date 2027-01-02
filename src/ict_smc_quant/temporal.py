"""Point-in-time calendar and FX session context; advisory only."""
from dataclasses import dataclass
from datetime import datetime, time, timezone
from zoneinfo import ZoneInfo
from .timezone_preferences import DEFAULT_DISPLAY_ZONE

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

def current_context(display_zone: str = DEFAULT_DISPLAY_ZONE) -> TemporalContext:
    """Wall-clock context for UI only; replay must pass its own event time."""
    return temporal_context(datetime.now(timezone.utc), display_zone)


# Indicative ORB clocks, shared across replay and chart context.
SESSION_OPENINGS = (("sydney","Australia/Sydney","08:00"),("tokyo","Asia/Tokyo","09:00"),
                    ("london","Europe/London","08:00"),("new_york","America/New_York","08:30"))

# Predeclared research windows on local market clocks. Crypto itself stays 24/7.
OPENING_WINDOWS = (("london_open", "Europe/London", time(8), time(10)),
                   ("new_york_open", "America/New_York", time(8,30), time(11)))


def opening_session_active(at: datetime) -> bool:
    """Indicative weekday liquidity windows: no holiday/venue certification."""
    if at.tzinfo is None or at.utcoffset() is None:
        raise ValueError("explicit timezone required")
    return any((local := at.astimezone(ZoneInfo(zone))).weekday() < 5
               and begin <= local.time() < finish for _,zone,begin,finish in OPENING_WINDOWS)


def session_schedule(at: datetime, display_zone: str = DEFAULT_DISPLAY_ZONE) -> dict:
    """Local session open/close boundaries as UTC and display-zone timestamps.

    This is an indicative FX liquidity clock, not an exchange holiday calendar,
    broker permission, actual venue availability or a crypto trading restriction.
    """
    ctx=temporal_context(at,display_zone)
    output=[]
    display=ZoneInfo(display_zone)
    for name,zone,begin,finish in WINDOWS:
        tz=ZoneInfo(zone); day=ctx.utc.astimezone(tz).date()
        opened=datetime.combine(day,time(begin),tzinfo=tz).astimezone(timezone.utc)
        closed=datetime.combine(day,time(finish),tzinfo=tz).astimezone(timezone.utc)
        active=name in ctx.sessions
        output.append(dict(name=name,open_utc=opened.isoformat(),close_utc=closed.isoformat(),
                           open_local=opened.astimezone(display).isoformat(),close_local=closed.astimezone(display).isoformat(),
                           active=active,minutes_to_close=(closed-ctx.utc).total_seconds()/60 if active else None))
    return dict(as_of=ctx.utc.isoformat(),display_zone=display_zone,sessions=output,
                active_killzones=list(ctx.killzones),fx_weekend=ctx.fx_weekend,
                opening_research_window=opening_session_active(ctx.utc),
                broker_calendar_verified=False,crypto_24h_context=True,
                session_profile=session_profile(at,crypto=False),execution_authorized=False)


def session_profile(at: datetime, *, crypto=False) -> dict:
    """Exclusive session bucket with separate, potentially overlapping killzone tags."""
    ctx=temporal_context(at,"Africa/Gaborone")
    ny=ctx.utc.astimezone(ZoneInfo("America/New_York"))
    tags=[]
    if not ctx.fx_weekend:
        h=ny.hour+ny.minute/60
        for name,begin,end in (("ict_asia",20,24),("ict_london",2,5),("ict_new_york",7,10),("ict_london_close",10,12)):
            if begin<=h<end:tags.append(name)
    session=("crypto_weekend" if crypto else "fx_closed") if ctx.fx_weekend else ("+".join(ctx.sessions) or "off_session")
    return dict(session=session,active_sessions=list(ctx.sessions),overlap=ctx.session_overlap,
                killzones=sorted(set([f"{x}_local" for x in ctx.killzones]+tags)),
                cat_hour=ctx.local.hour,cat_weekday=ctx.local.weekday(),execution_authorized=False)
