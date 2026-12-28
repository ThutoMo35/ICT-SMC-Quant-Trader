"""Stage-1 model-only tuning on cost-aware protected labels.

No portfolio, risk, filters or threshold tuning; historical final two months
are isolated from all six development trials. Does not place orders.
"""
from datetime import datetime, timedelta, timezone
from math import log
from statistics import mean
from hashlib import sha256
from pathlib import Path
import argparse,json
from importlib.metadata import version

from ict_smc_quant.hardware_profile import detect,budget
from ict_smc_quant.protected_horizon import replay,metrics
from ict_smc_quant.validation import binary_brier_score
from scripts.protected_horizon_validation import load
from scripts.protected_meta_validation import eligible_rows,FEATURES

UTC=timezone.utc
START=datetime(2020,1,1,tzinfo=UTC)
LOCK=datetime(2020,11,1,tzinfo=UTC)
END=datetime(2021,1,1,tzinfo=UTC)
BOUNDARIES=[datetime(2020,m,1,tzinfo=UTC) for m in (5,7,9,11)]
SYMBOL="BTCUSDT"
GAP=timedelta(hours=24)
THRESHOLD=.65
TRIALS=(("logistic",.1),("logistic",1.),("forest",3),("forest",5),("mlp",8),("mlp",16))

def fingerprint():
    # Bind the protocol and the code that defines features, labels and risk proxy.
    here=Path(__file__).resolve().parents[1]
    paths=("scripts/independent_model_tuning.py","scripts/protected_meta_validation.py",
           "scripts/protected_horizon_validation.py","src/ict_smc_quant/protected_horizon.py",
           "src/ict_smc_quant/data_pipeline.py")
    return sha256(b"".join((here/p).read_bytes() for p in paths)).hexdigest()

def split(rows,start,stop):
    tr=[(r,x,y) for r,x,y in rows if r["signal_available_at"]<start-GAP and r["at"]<start-GAP]
    va=[(r,x,y) for r,x,y in rows if start<=r["signal_available_at"] and r["at"]<stop]
    if len(tr)<100 or len(va)<50 or len({y for _,_,y in tr})<2:
        raise ValueError("insufficient purged model-development sample")
    return tr,va

def fit(spec,train):
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler
    from sklearn.linear_model import LogisticRegression
    from sklearn.ensemble import RandomForestClassifier
    from sklearn.neural_network import MLPClassifier
    from threadpoolctl import threadpool_limits
    fam,param=spec
    resources=budget(detect())
    if not resources["training_allowed"]:
        raise RuntimeError("resource budget unavailable")
    if fam=="logistic":model=make_pipeline(StandardScaler(),LogisticRegression(C=param,max_iter=300,random_state=17))
    elif fam=="forest":model=RandomForestClassifier(n_estimators=100,max_depth=param,min_samples_leaf=20,n_jobs=1,random_state=17)
    elif fam=="mlp":
        if resources["batch_size"]<64:raise RuntimeError("fixed frozen batch not supported by resource budget")
        model=make_pipeline(StandardScaler(),MLPClassifier(hidden_layer_sizes=(param,),alpha=.01,
            max_iter=40,batch_size=min(64,len(train)),shuffle=False,random_state=17))
    else:raise ValueError("unknown model family")
    with threadpool_limits(limits=1):model.fit([x for _,x,_ in train],[y for _,_,y in train])
    return model,mean(y for _,_,y in train)

def scores(model,prior,rows):
    from threadpoolctl import threadpool_limits
    with threadpool_limits(limits=1):
        probs=model.predict_proba([x for _,x,_ in rows])[:,list(model.classes_).index(1)]
    ys=[y for _,_,y in rows]
    def loss(ps):
        clipped=[min(1-1e-12,max(1e-12,float(p))) for p in ps]
        return mean(-y*log(p)-(1-y)*log(1-p) for p,y in zip(clipped,ys))
    return dict(n=len(ys),log_loss=loss(probs),prior_log_loss=loss([prior]*len(ys)),
        brier=float(binary_brier_score(probs,ys)),prior_brier=float(binary_brier_score([prior]*len(ys),ys))),probs

def select(cells):
    selected=[]
    for fam in ("logistic","forest","mlp"):
        own=[c for c in cells if c["spec"][0]==fam and len(c["folds"])==3]
        if not own:continue
        best=min(own,key=lambda c:(c["mean_log_loss"],c["spec"][1]))
        folds=best["folds"]
        if (best["mean_log_loss"]<best["mean_prior_log_loss"] and best["mean_brier"]<best["mean_prior_brier"]
                and sum(f["log_loss"]<f["prior_log_loss"] and f["brier"]<f["prior_brier"] for f in folds)>=2):
            selected.append(best["spec"])
    return selected

def rows_for(root,start,end):
    bars,funding,sources=load(root,SYMBOL,start,end)
    matched=eligible_rows(bars,replay(bars,funding,"1h","scanner"))
    return matched,len(bars),len(funding),sources

def environment_versions():
    return {x:version(x) for x in ("numpy","scikit-learn","scipy","threadpoolctl")}

def develop(root):
    rows,nb,nf,sources=rows_for(root,START,LOCK)
    cells=[]
    for spec in TRIALS:
        folds=[]
        for start,stop in zip(BOUNDARIES,BOUNDARIES[1:]):
            tr,va=split(rows,start,stop)
            model,prior=fit(spec,tr)
            m,_=scores(model,prior,va)
            folds.append(dict(m,train_n=len(tr),start=start.isoformat(),stop=stop.isoformat()))
        cell=dict(spec=list(spec),folds=folds)
        for k in ("log_loss","prior_log_loss","brier","prior_brier"):
            cell["mean_"+k]=sum(f[k]*f["n"] for f in folds)/sum(f["n"] for f in folds)
        cells.append(cell)
    return dict(protocol="independent-model-stage1-v1",protocol_sha256=fingerprint(),stage="sealed_development",
                symbol=SYMBOL,features=FEATURES,environment_versions=environment_versions(),development_bars=nb,development_funding_events=nf,
                development_samples=len(rows),sources=sources,cells=cells,selected=select(cells),
                holdout_accessed=False,promotion_allowed=False,execution_authorized=False)

def evaluate(train_root,test_root,receipt_bytes,expected_sha):
    if sha256(receipt_bytes).hexdigest()!=expected_sha:raise ValueError("development receipt checksum mismatch")
    d=json.loads(receipt_bytes)
    if (d["protocol"]!="independent-model-stage1-v1" or d["protocol_sha256"]!=fingerprint()
        or d["stage"]!="sealed_development" or d["holdout_accessed"] is not False
        or d["environment_versions"]!=environment_versions()
        or [tuple(c["spec"]) for c in d["cells"]]!=list(TRIALS)
        or d["selected"]!=select(d["cells"])):raise ValueError("invalid sealed development receipt")
    if not d["selected"]:
        return dict(stage="not_qualified",holdout_accessed=False,selected=[],promotion_allowed=False,execution_authorized=False)
    train,nb,nf,sources=rows_for(train_root,START,LOCK)
    if sources!=d["sources"] or nb!=d["development_bars"] or nf!=d["development_funding_events"]:
        raise ValueError("development archive changed")
    tr=[(r,x,y) for r,x,y in train if r["at"]<LOCK-GAP and r["signal_available_at"]<LOCK-GAP]
    frozen=[(spec,*fit(spec,tr)) for spec in d["selected"]]
    test,nb,nf,sources=rows_for(test_root,LOCK,END)
    if len(test)<50:raise ValueError("insufficient final holdout samples")
    result=[]
    baseline=metrics([r for r,_,_ in test],LOCK,END)
    for spec,model,prior in frozen:
        score,probs=scores(model,prior,test)
        chosen=[r for (r,_,_),p in zip(test,probs) if p>=THRESHOLD]
        result.append(dict(spec=spec,score=score,chosen=len(chosen),
            stage1_predictive_gate=score["log_loss"]<score["prior_log_loss"] and score["brier"]<score["prior_brier"],
            fixed_threshold_diagnostic=metrics(chosen,LOCK,END)))
    return dict(stage="final_historical_holdout",development_sha256=expected_sha,holdout_accessed=True,
         holdout_bars=nb,holdout_funding_events=nf,holdout_samples=len(test),sources=sources,results=result,
         baseline=baseline,promotion_allowed=False,execution_authorized=False)

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("stage",choices=["develop","evaluate"]);p.add_argument("development",type=Path);p.add_argument("output",type=Path)
    p.add_argument("--holdout",type=Path);p.add_argument("--receipt",type=Path);p.add_argument("--sha256")
    a=p.parse_args()
    # Reserve output before the evaluation reads any archives. Interrupted
    # runs leave a reserved incomplete receipt for explicit investigation.
    with a.output.open("x",encoding="utf-8") as f:
        out=develop(a.development) if a.stage=="develop" else evaluate(a.development,a.holdout,a.receipt.read_bytes(),a.sha256)
        json.dump(out,f,indent=2,allow_nan=False)
    print(json.dumps({k:v for k,v in out.items() if k not in ("sources","cells","baseline")},indent=2))
