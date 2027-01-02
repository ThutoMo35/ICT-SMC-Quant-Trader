"""Build a small read-only projection from committed aggregate research receipts."""
import argparse,hashlib,json
from pathlib import Path

def build(root):
    names=["2026-12-29-locked-daily-reference.json","2026-12-29-trailing-plateau-reference.json","2026-12-29-fx-model-tuning-reference.json","2026-12-29-fx-entropy-reference.json"]
    docs=[]
    for name in names:
        # Git's Windows checkout may convert LF to CRLF. Hash the canonical
        # repository text bytes (LF), not platform line-ending materialization.
        raw=(root/"docs"/"research"/name).read_bytes().replace(b"\r\n",b"\n")
        docs.append((json.loads(raw),{"report":name,"sha256":hashlib.sha256(raw).hexdigest()}))
    daily,trailing,models,entropy=(r for r,_ in docs)
    combinations=[result for a in daily["assets"].values() for result in a["results"].values()]
    return {"schema":1,"evidence_type":"packaged_retrospective_reference","sources":[x for _,x in docs],
            "strategy":{"assets":len(daily["assets"]),"eligible_bars":sum(a["used_count"] for a in daily["assets"].values()),
                "tested_combinations":len(combinations),"qualified":sum(bool(x["reference_qualifies"]) for x in combinations)},
            "trailing":{"tested_cells":len(trailing["grid"])*len(trailing["selection"]),
                "qualified_plateaus":sum(sum(bool(x["plateau_qualified"]) for x in v["candidates"]) for v in trailing["selection"].values())},
            "predictive":{"trials":len(models["development"]["cells"])-2,"selected":models["development"]["selected"],
                "retrospective_n":models["retrospective"]["scores"][-1]["score"]["n"],
                "candidate_log_loss":models["retrospective"]["scores"][-1]["score"]["log_loss"],
                "prior_log_loss":models["retrospective"]["scores"][0]["score"]["log_loss"],
                "momentum_log_loss":models["retrospective"]["scores"][1]["score"]["log_loss"],
                "predictive_gate_passed":models["retrospective"]["predictive_evidence_gate"],
                "mean_normalized_entropy":entropy["retrospective"]["scores"][-1]["score"]["probability_entropy"]["mean_normalized_entropy"],
                "entropy_calibration_verified":False},
            "fresh_data_verified":False,"forward_profitability_verified":False,
            "promotion_allowed":False,"execution_authorized":False}

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--root",type=Path,default=Path(__file__).resolve().parent.parent);a=p.parse_args()
    out=a.root/"src"/"ict_smc_quant"/"resources"/"validation_summary.json"
    out.write_text(json.dumps(build(a.root),indent=2,allow_nan=False)+"\n",encoding="utf-8")
