"""A bounded read-only HistData January NSXUSD archive coverage diagnostic.

January fixed EST is unambiguous. Do not reuse this source-specific clock
for a summer month, a broker server, or a different instrument.
"""
from datetime import datetime, timedelta, timezone
from math import isfinite
from pathlib import Path
import re
from zipfile import ZipFile

from .poi_development import ArchiveQuotes, build_frames, _stamp
from .quote_calendar_coverage import review_quote_gaps
from .tick_data import TickQuote, sha256_file

STEM="DAT_ASCII_NSXUSD_T_202401"
EST=timezone(timedelta(hours=-5))
UTC=timezone.utc
START=datetime(2024,1,1,tzinfo=EST).astimezone(UTC)
END=datetime(2024,2,1,tzinfo=EST).astimezone(UTC)
STAMP=re.compile(rb"202401\d{2} \d{9}")
MAX_RAW=512*1024*1024
MAX_ZIP=128*1024*1024


def load_january_nsx(path, expected_sha256):
    """Exact caller-reviewed archive hash; no filesystem extraction or fill-forward."""
    path=Path(path)
    if (not re.fullmatch(r"[a-f0-9]{64}",expected_sha256)
            or not 0<path.stat().st_size<=MAX_ZIP
            or sha256_file(path)!=expected_sha256):
        raise ValueError("archive hash or size mismatch")
    with ZipFile(path) as z:
        names=z.namelist()
        if (names.count(STEM+".csv")!=1 or len(names)!=len(set(names))
                or not set(names)<={STEM+".csv",STEM+".txt"}
                or not 0<z.getinfo(STEM+".csv").file_size<=MAX_RAW
                or (STEM+".txt" in names and z.getinfo(STEM+".txt").file_size>65536)):
            raise ValueError("unexpected ZIP members or size")
        def quotes():
            minute_key=None;minute=None
            with z.open(STEM+".csv") as source:
                i=0
                while line:=source.readline(257):
                    if len(line)>256:raise ValueError("oversize archive row")
                    fields=line.rstrip(b"\r\n").split(b",")
                    if len(fields)!=4 or STAMP.fullmatch(fields[0]) is None:
                        raise ValueError("invalid January NSXUSD row")
                    raw,bid,ask,volume=fields
                    key=raw[:13]
                    if key!=minute_key:
                        minute=datetime.strptime(key.decode("ascii"),"%Y%m%d %H%M").replace(tzinfo=EST).astimezone(UTC)
                        minute_key=key
                    ts=minute.replace(second=int(raw[13:15]),microsecond=int(raw[15:])*1000)
                    v=float(volume)
                    if not isfinite(v) or v<0:raise ValueError("invalid vendor volume")
                    yield TickQuote("NSXUSD","HistData",ts,float(bid),float(ask),0.,0.,i,expected_sha256)
                    i+=1
        a=ArchiveQuotes(quotes(),instrument="NSXUSD",venue="HistData",source_id="HistData",
                        file_sha256=expected_sha256,start=START,end=END)
    if not len(a.times):raise ValueError("empty archive")
    return a


def coverage_summary(archive):
    """Strict F66 frame eligibility, F68 gap logic, and quote-only spread statistics."""
    import numpy as np
    if (type(archive) is not ArchiveQuotes or
            (archive.instrument,archive.venue,archive.source_id)!=("NSXUSD","HistData","HistData") or
            _stamp(archive.start)!=START or _stamp(archive.end)!=END or not len(archive.times)):
        raise ValueError("unexpected archive diagnostic scope")
    spread=(archive.asks-archive.bids)/(archive.asks/2+archive.bids/2)*1e4
    if not np.isfinite(spread).all():raise ValueError("invalid spread distribution")
    return dict(instrument=archive.instrument,venue=archive.venue,source_id=archive.source_id,
                source_sha256=archive.file_sha256,tick_count=len(archive.times),
                start_utc=START.isoformat(),end_utc=END.isoformat(),
                first_quote_utc=_stamp(archive.times[0]).isoformat(),
                last_quote_utc=_stamp(archive.times[-1]).isoformat(),
                completed_bid_bars={tf:len(b) for tf,b in build_frames(archive).items()},
                spread_bps=dict(min=float(spread.min()),median=float(np.median(spread)),
                                p95=float(np.quantile(spread,.95)),max=float(spread.max())),
                gap_review=review_quote_gaps(archive),
                clock_basis="provider_fixed_EST_in_January",broker_parity_verified=False,
                quote_volume_type="unknown",strategy_retested=False,
                execution_authorized=False,promotion_allowed=False)
