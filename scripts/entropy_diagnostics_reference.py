"""Add entropy diagnostics to a fixed previously selected historical model; no retuning."""
import argparse,hashlib,json
from pathlib import Path
from scripts.fx_predictive_tuning_reference import evaluate

def run(archive,receipt):
    previous=json.loads(receipt.read_text(encoding="utf-8"))
    if hashlib.sha256(archive.read_bytes()).hexdigest()!=previous["archive_sha256"]:
        raise ValueError("archive differs from frozen reference")
    observed=evaluate(archive,previous["development"])
    # This is an extension of an already seen reference, not a new holdout.
    return {"protocol":"fixed-classifier-entropy-reference-v1",
            "previous_receipt_sha256":hashlib.sha256(receipt.read_bytes().replace(b"\r\n",b"\n")).hexdigest(),
            "fixed_selected":previous["development"]["selected"],
            "historical_reference_only":True,"retrospective":observed,
            "promotion_allowed":False,"execution_authorized":False}

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--archive",type=Path,required=True)
    p.add_argument("--receipt",type=Path,required=True);p.add_argument("--output",type=Path,required=True);a=p.parse_args()
    with a.output.open("x",encoding="utf-8") as f:json.dump(run(a.archive,a.receipt),f,indent=2,allow_nan=False)
