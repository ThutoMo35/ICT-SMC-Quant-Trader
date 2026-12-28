from datetime import datetime, timezone
from importlib.util import spec_from_file_location, module_from_spec
from pathlib import Path
from zipfile import ZipFile

spec = spec_from_file_location("lean_zones", Path(__file__).resolve().parents[1] /
                               "scripts" / "lean_zone_snapshot.py")
lean = module_from_spec(spec)
spec.loader.exec_module(lean)


def test_lean_timezone_and_skip_incomplete(tmp_path):
    path = tmp_path / "test.zip"
    with ZipFile(path, "w") as archive:
        archive.writestr("20140509_eurusd_minute_quote.csv", "".join(
            f"{m*60000},1,2,1,2,0,1.1,2.1,1.1,2.1,0\n" for m in range(45) if m != 21))
    for venue, hour in (("oanda", 0), ("fxcm", 5)):
        b = lean.load_day(path, venue)
        assert len(b) == 2 and len(list(lean.segments(b))) == 2
        assert b[0].timestamp == datetime(2014, 5, 9, hour, tzinfo=timezone.utc)
        assert b[0].venue == venue.upper()+"-BID"
