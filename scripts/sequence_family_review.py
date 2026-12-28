"""Bounded actual historical sequence regression on already examined BTC data."""
from pathlib import Path
from math import log
from datetime import datetime,timedelta,timezone
import argparse,json
from ict_smc_quant.sequence_backend import SequenceConfig,SequenceExample,fit_sequence,fit_lora,evaluate_sequence
from ict_smc_quant.protected_horizon import replay
from scripts.protected_horizon_validation import load
from scripts.hybrid_adaptive_replay import DEV_START,DEV_END,TEST_START,TEST_END

WINDOW=128
GAP=timedelta(hours=24)
ADAPT=datetime(2025,5,1,tzinfo=timezone.utc)

def examples(bars,funding):
    f=[(log(b.close/(bars[i-1].close if i else b.open)),
        log(b.high/b.low),log(b.close/b.open)) for i,b in enumerate(bars)]
    out=[]
    for r in replay(bars,funding,"1h","scanner"):
        i=r["signal_index"]
        if i<WINDOW:continue
        # Net closed risk proxy in basis points, same matched causal opportunities.
        out.append(SequenceExample(tuple(f[i-WINDOW+1:i+1]),tuple(b.received_at for b in bars[i-WINDOW+1:i+1]),
                                  10000*r["log_account_proxy"]["20"],r["at"]+timedelta(seconds=2)))
    return out

def run(root):
    a,af,src=load(root,"BTCUSDT",DEV_START,DEV_END)
    b,bf,st=load(root,"BTCUSDT",TEST_START,TEST_END)
    dev=examples(a,af);test=examples(b,bf)
    tr=[e for e in dev if e.label_available_at<ADAPT-GAP]
    ad=[e for e in dev if e.feature_available_at[-1]>=ADAPT and e.label_available_at<DEV_END-GAP]
    base_models={};out={}
    for arch in ("gru","lstm","cnn"):
        config=SequenceConfig(architecture=arch,window=WINDOW,feature_count=3,hidden_size=8,epochs=2,batch_size=32)
        model=fit_sequence(tr,config,cutoff=ADAPT-GAP,model_id=arch+"-btc",version="1",feature_schema_version="ohlc-log-v1")
        base_models[arch]=model
        score=evaluate_sequence(model,test,cutoff=TEST_END+timedelta(seconds=2))
        out[arch]=dict(score,weights_sha256=model.card.weights_digest,development_sha256=model.card.training_dataset_digest)
    adapted=fit_lora(base_models["gru"],ad,cutoff=DEV_END-GAP,model_id="gru-lora-btc",version="1")
    out["gru_lora"]=dict(evaluate_sequence(adapted,test,cutoff=TEST_END+timedelta(seconds=2)),
                        weights_sha256=adapted.card.weights_digest,adaptation_sha256=adapted.card.training_dataset_digest)
    return dict(window=WINDOW,epochs=2,training_n=len(tr),adaptation_n=len(ad),evaluation_n=len(test),
                trained_architectures=out,sources=src+st,prior_evaluated_data=True,
                prediction_target="20bps plus adverse funding, closed risk-capped proxy log return bps",
                promotion_allowed=False,execution_authorized=False)

if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("root",type=Path);p.add_argument("output",type=Path);args=p.parse_args()
    with args.output.open("x") as f:json.dump(run(args.root),f,indent=2,allow_nan=False)
