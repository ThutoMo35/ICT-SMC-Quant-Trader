"""Packaged aggregate review. Historical references, never runtime readiness."""
from importlib.resources import files
import json

def validation_summary():
    r=json.loads(files("ict_smc_quant").joinpath("resources","validation_summary.json").read_text(encoding="utf-8"))
    if r.get("schema")!=1 or r.get("evidence_type")!="packaged_retrospective_reference":
        raise ValueError("invalid packaged validation receipt")
    for k in ("fresh_data_verified","forward_profitability_verified","promotion_allowed","execution_authorized"):
        if r.get(k) is not False:raise ValueError("invalid validation authority")
    return r
