"""Additional learning-family diagnostic on already observed BTC windows."""
from scripts.hybrid_adaptive_replay import DEV_START,DEV_END,TEST_START,TEST_END,past
from scripts.protected_horizon_validation import load
from scripts.protected_meta_validation import eligible_rows
from ict_smc_quant.protected_horizon import replay
from ict_smc_quant.ml_catalogue import supervised_unsupervised_review
from ict_smc_quant.hardware_profile import detect,budget
from pathlib import Path
import argparse,json

def main(root):
    train,fr,src=load(root,"BTCUSDT",DEV_START,DEV_END)
    test,ft,st=load(root,"BTCUSDT",TEST_START,TEST_END)
    a=past(eligible_rows(train,replay(train,fr,"1h","scanner")),DEV_END,False)
    b=eligible_rows(test,replay(test,ft,"1h","scanner"))
    result=supervised_unsupervised_review(a,b,cutoff=TEST_START,resources=budget(detect()))
    result["sources"]=src+st
    result["development_window"]=[DEV_START.isoformat(),DEV_END.isoformat()]
    result["evaluation_window"]=[TEST_START.isoformat(),TEST_END.isoformat()]
    result["prior_evaluated_data"]=True
    return result

if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("root",type=Path);p.add_argument("output",type=Path);a=p.parse_args()
    with a.output.open("x") as f:json.dump(main(a.root),f,indent=2,allow_nan=False)
