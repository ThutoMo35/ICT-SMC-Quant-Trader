"""Read-only local MT5 snapshot adapter. No assumed historical receipt timestamps."""
import csv
import hashlib
import io
import json
import os
from datetime import datetime, timedelta
from pathlib import Path
from .contracts import MarketBar

def load_series(folder, entry, retrieved):
    name = entry["file"]
    if Path(name).name != name or not name.endswith(".csv"):
        raise ValueError("Invalid snapshot filename")
    path = folder / name
    if path.is_symlink() or path.stat().st_size > 64*1024*1024:
        raise ValueError("Unsafe snapshot file")
    raw = path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != entry["sha256"]:
        raise ValueError("Snapshot checksum mismatch")
    periods = {"M1":1,"M5":5,"M15":15,"M30":30,"H1":60,"H4":240,"D1":1440}
    minutes = periods[entry["timeframe"]]
    bars = []
    for row in csv.DictReader(io.StringIO(raw.decode("utf-8"))):
        stamp = datetime.fromisoformat(row["time_utc"])
        bar = MarketBar(entry["broker_symbol"],"MT5",f"{minutes}m",stamp,retrieved,
            *(float(row[k]) for k in ("open","high","low","close")),
            volume=float(row["tick_volume"]),volume_type="tick",source_id=entry["sha256"])
        if min(bar.open,bar.high,bar.low,bar.close)<=0 or stamp+timedelta(minutes=minutes)>retrieved:
            raise ValueError("Invalid or unclosed historical bar")
        if min(int(row["spread_points"]),int(row["real_volume"]))<0 or (bars and stamp<=bars[-1].timestamp):
            raise ValueError("Invalid ordering or volume/spread")
        bars.append(bar)
    if len(bars)!=entry["rows"] or not bars or bars[0].timestamp.isoformat()!=entry["first"] or bars[-1].timestamp.isoformat()!=entry["last"]:
        raise ValueError("Manifest row coverage mismatch")
    return bars

def audit_history(checkpoint=lambda **kw: None):
    configured = os.environ.get("ICT_SMC_DATA_DIR")
    if not configured:
        raise ValueError("MT5 history data directory is not configured")
    root = Path(configured)/"historical"/"mt5"
    manifests = sorted(root.glob("*/manifest.json"))
    if not manifests:
        raise ValueError("No MT5 snapshot manifests in configured data directory")
    results=[]
    for manifest in manifests:
        if manifest.is_symlink() or manifest.parent.is_symlink():
            raise ValueError("Snapshot symlink refused")
        doc=json.loads(manifest.read_text(encoding="utf-8"))
        retrieved=datetime.fromisoformat(doc["retrieved_at"])
        for entry in doc["datasets"]:
            checkpoint(series_checked=len(results))
            if entry["status"]!="saved":
                continue
            bars=load_series(manifest.parent,entry,retrieved)
            results.append({"symbol":entry["broker_symbol"],"timeframe":entry["timeframe"],"rows":len(bars),"sha256":entry["sha256"]})
    return {"series":results,"rows":sum(x["rows"] for x in results),"historical_availability_verified":False,"trades":[],"execution_blocked":"Historical receipt times and executable bid/ask quotes not verified"}
