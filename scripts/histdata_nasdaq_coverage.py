"""Frozen historical NSXUSD quote-only coverage; does not run any strategy."""
import argparse,json
from pathlib import Path
from zipfile import ZipFile
from ict_smc_quant.histdata_coverage import load_january_nsx,coverage_summary,STEM
from ict_smc_quant.tick_data import sha256_file

PLAN_SHA="2ae0599b0a285dc3dd434f5a690a24903b452b41a01839a504c197c9a83cc581"
ZIP_SHA="a05577d423f8ae81d36d203fb435eac7a6997b7377d52d843722e022cd1d2ce4"
STATUS_SHA="d96684d2643f66d31ccc500778c4924fe83886b22d86eb71bd0c7038101ce162"
REFERENCE_SHA="131f6f5d617fd88243065d352759ffb0f503421a96786805b8beaceb46ffeb79"

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("directory",type=Path);p.add_argument("output",type=Path)
    args=p.parse_args()
    if args.output.exists():raise FileExistsError(args.output)
    root=Path(__file__).resolve().parents[1]
    status=args.directory/"NSXUSD_202401_status.txt"
    archive=args.directory/"NSXUSD_202401.zip"
    ref=args.directory/"tickerlayer-reference.json"
    if any(sha256_file(path)!=digest for path,digest in (
           (root/"docs/research/2027-01-01-nsx-coverage-plan.md",PLAN_SHA),
           (archive,ZIP_SHA),(status,STATUS_SHA),(ref,REFERENCE_SHA))):
        raise ValueError("frozen evidence hash mismatch")
    reference=json.loads(ref.read_text())
    if any(r["response"]["results_count"]!=0 or r["response"]["results"]
           for r in reference["requests"]):
        raise ValueError("reference receipt changed; review required")
    a=load_january_nsx(archive,ZIP_SHA)
    result=coverage_summary(a)
    with ZipFile(archive) as z:
        sidecar_matches=z.read(STEM+".txt")==status.read_bytes()
    result.update(plan_sha256=PLAN_SHA,vendor_status_sha256=STATUS_SHA,
                  vendor_status_matches_embedded=sidecar_matches,
                  reference_sha256=REFERENCE_SHA,reference_matched_minutes=0,reference_aligned=False,
                  reference_status="TickerLayer US100 empty for both requested date ranges",
                  independent_bid_ask_status="Dukascopy XAUUSD and USATECHIDXUSD HTTP 429; not decoded",
                  source_url="https://www.histdata.com/download-free-forex-historical-data/?/ascii/tick-data-quotes/nsxusd/2024/1",
                  code_sha256=sha256_file(root/"src/ict_smc_quant/histdata_coverage.py"),
                  runner_sha256=sha256_file(Path(__file__)),holdout_accessed=False)
    with args.output.open("x",encoding="utf-8") as f:
        json.dump(result,f,indent=2,sort_keys=True,allow_nan=False);f.write("\n")
    print({k:v for k,v in result.items() if k!="gap_review"})
    print("gaps",result["gap_review"]["gap_count"],result["gap_review"]["milliseconds_by_state"])

if __name__=="__main__":main()
