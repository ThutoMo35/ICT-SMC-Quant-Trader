"""Bounded, research-only predictive tuning from user archive; no trading."""
import argparse, hashlib, io, json, zipfile
from pathlib import Path
import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.ensemble import RandomForestClassifier
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.metrics import log_loss, roc_auc_score
from threadpoolctl import threadpool_limits
from importlib.metadata import version
from ict_smc_quant.validation import binary_brier_score
from ict_smc_quant.sequence_intelligence import binary_entropy_summary
PAIRS=('AUDUSD','EURUSD','GBPUSD','NZDUSD','USDCAD','USDCHF','USDJPY')
FEATURES=['r1','r5','r20','vol20','true_range','body','sma20dist']
TRIALS=[('logistic',.01),('logistic',.1),('logistic',1.),('forest',2),('forest',4)]
FOLDS=[('2007-01-01','2010-01-01'),('2010-01-01','2013-01-01'),('2013-01-01','2016-01-01')]
END='2026-12-28'
def features(raw,pair,stop):
    d=raw.copy(); d['date']=pd.to_datetime(d.date,format='%Y-%m-%d')
    d=d.loc[(d.date>=pd.Timestamp('2000-01-01'))&(d.date<pd.Timestamp(stop))].copy()
    prices=d[['open','high','low','close']]
    if not d.date.is_monotonic_increasing or d.date.duplicated().any() or not np.isfinite(prices).all().all() or not ((prices>0).all().all() and (d.low<=prices[['open','close']].min(axis=1)).all() and (d.high>=prices[['open','close']].max(axis=1)).all()):
        raise ValueError('invalid OHLC/date')
    weekend=int((d.date.dt.dayofweek>=5).sum())
    d=d[d.date.dt.dayofweek<5].copy()
    logc=np.log(d.close)
    for w in (1,5,20): d['r'+str(w)]=logc.diff(w)
    d['vol20']=d.r1.rolling(20,min_periods=20).std()
    d['true_range']=pd.concat([d.high-d.low,(d.high-d.close.shift(1)).abs(),(d.low-d.close.shift(1)).abs()],axis=1).max(axis=1)/d.close
    d['body']=np.log(d.close/d.open)
    d['sma20dist']=d.close/d.close.rolling(20,min_periods=20).mean()-1
    d['entry_date']=d.date.shift(-1); d['label_end']=d.date.shift(-2)
    d['future_return']=np.log(d.open.shift(-2)/d.open.shift(-1))
    d['y']=(d.future_return>0).astype(int)
    gap=(d.entry_date-d.date).dt.days
    gap2=(d.label_end-d.entry_date).dt.days
    d=d.loc[(gap.between(1,4))&(gap2.between(1,4))].dropna(subset=FEATURES+['label_end','future_return']).copy()
    d['pair']=pair
    return d[['date','pair','entry_date','label_end','future_return','y']+FEATURES],weekend
def load(path,stop):
    frames=[]; sources={}
    if path.is_symlink() or not path.is_file() or path.stat().st_size>64*1024*1024:
        raise ValueError("invalid reference archive")
    with zipfile.ZipFile(path) as z:
        for pair in PAIRS:
            name='forex-intelligence/data/'+pair+'_D1.csv'
            matches=[i for i in z.infolist() if i.filename==name]
            if len(matches)!=1 or matches[0].file_size>16*1024*1024:
                raise ValueError("invalid daily reference member")
            b=z.read(matches[0]); raw=pd.read_csv(io.BytesIO(b))
            d,w=features(raw,pair,stop); frames.append(d)
            sources[pair]={'sha256':hashlib.sha256(b).hexdigest(),'raw_rows':len(raw),'weekend_rows_removed':w,'usable_rows':len(d),'first':str(d.date.min().date()),'last_signal':str(d.date.max().date())}
    return pd.concat(frames,ignore_index=True).sort_values(['date','pair']).reset_index(drop=True),sources
def split(d,start,stop):
    start=pd.Timestamp(start); stop=pd.Timestamp(stop)
    tr=d[(d.date<start-pd.Timedelta(days=7))&(d.label_end<start-pd.Timedelta(days=7))]
    va=d[(d.date>=start)&(d.date<stop)&(d.label_end<stop)]
    assert len(tr)>1000 and len(va)>100 and tr.label_end.max()<va.date.min()-pd.Timedelta(days=7)
    return tr,va
def fit_predict(spec,tr,va):
    if spec[0]=='prior': return va.pair.map(tr.groupby('pair').y.mean()).to_numpy()
    cols=['r1'] if spec[0]=='momentum_baseline' else FEATURES
    if spec[0] in ('logistic','momentum_baseline'):
        m=make_pipeline(StandardScaler(),LogisticRegression(C=spec[1],max_iter=300,random_state=17))
    else:
        m=RandomForestClassifier(n_estimators=120,max_depth=spec[1],min_samples_leaf=100,n_jobs=1,random_state=17)
    with threadpool_limits(limits=1):
        m.fit(tr[cols],tr.y); return m.predict_proba(va[cols])[:,1]
def losses(p,y):
    p=np.clip(p,1e-12,1-1e-12)
    return -(y*np.log(p)+(1-y)*np.log1p(-p))
def metrics(p,va):
    y=va.y.to_numpy()
    return {'n':len(y),'log_loss':float(log_loss(y,p,labels=[0,1])),'brier':float(binary_brier_score(p,y)),'auc':float(roc_auc_score(y,p)),'up_rate':float(y.mean()),'probability_entropy':binary_entropy_summary(p)}
def bootstrap_delta(p,baseline,va):
    """Shared date clusters retain cross-pair dependence; circular 20-day blocks."""
    diff=losses(p,va.y.to_numpy())-losses(baseline,va.y.to_numpy())
    g=pd.DataFrame({'date':va.date.to_numpy(),'diff':diff}).groupby('date')['diff'].agg(['sum','count'])
    n=len(g); rng=np.random.default_rng(17)
    starts=rng.integers(0,n,size=(2000,(n+19)//20))
    idx=((starts[:,:,None]+np.arange(20))%n).reshape(2000,-1)[:,:n]
    vals=g['sum'].to_numpy()[idx].sum(1)/g['count'].to_numpy()[idx].sum(1)
    return [float(x) for x in np.quantile(vals,[.025,.975])]
def develop(path):
    d,sources=load(path,'2016-01-01')
    specs=[('prior',None),('momentum_baseline',1.)]+TRIALS
    cells=[]; predictions={}
    for spec in specs:
        folds=[]; ps=[]; ys=[]
        for start,stop in FOLDS:
            tr,va=split(d,start,stop); p=fit_predict(spec,tr,va)
            folds.append(dict(metrics(p,va),train_n=len(tr),training_label_end=str(tr.label_end.max().date()),start=start,stop=stop))
            ps.append(p); ys.append(va)
        y=pd.concat(ys); p=np.concatenate(ps); predictions[str(spec)]=(p,y)
        cells.append({'spec':list(spec),'folds':folds,'aggregate':metrics(p,y)})
    winner=min(cells[2:],key=lambda c:c['aggregate']['log_loss'])
    p,y=predictions[str(tuple(winner['spec']))]
    ci={str(k[0]):bootstrap_delta(p,predictions[str(k)][0],y) for k in specs[:2]}
    return {'cells':cells,'selected':winner['spec'],'oof_selected_minus_baseline_logloss_CI95':ci,'development_sources':sources}
def evaluate(path,development):
    # Selection is fixed directly from sealed development result.
    d,sources=load(path,END); tr,va=split(d,'2016-01-01',END)
    specs=[('prior',None),('momentum_baseline',1.),tuple(development['selected'])]
    probs=[fit_predict(spec,tr,va) for spec in specs]
    rows=[{'spec':list(spec),'score':metrics(p,va),'by_pair':{pair:metrics(p[va.pair.to_numpy()==pair],va[va.pair==pair]) for pair in PAIRS}} for p,spec in zip(probs,specs)]
    ci={str(specs[i][0]):bootstrap_delta(probs[2],probs[i],va) for i in (0,1)}
    win=rows[2]['score']; qualified=all(win[k]<rows[i]['score'][k] for i in (0,1) for k in ('log_loss','brier')) and all(x[1]<0 for x in ci.values())
    return {'scores':rows,'selected_minus_baseline_logloss_CI95':ci,'train_n':len(tr),'training_label_end':str(tr.label_end.max().date()),'validation_sources':sources,'predictive_evidence_gate':qualified}
def run(path):
    d=develop(path); result=evaluate(path,d)
    return {'protocol':'fx-predictive-tuning-v1','script_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        'archive_sha256':hashlib.sha256(path.read_bytes()).hexdigest(),'environment':{x:version(x) for x in ('numpy','pandas','scikit-learn','threadpoolctl')},
        'method':{'features':FEATURES,'pairs':PAIRS,'start':'2000-01-01','development_folds':FOLDS,'retrospective':'2016-01-01 to 2026-12-27 (seen historical reference, NOT untouched or forward)',
        'label':'close t features; next observed weekday open t+1 to following open t+2 sign; ties non-up, no labels spanning >4 calendar days each leg; label known at t+2',
        'quality':'all weekday OHLC positive/finite/order/uniqueness validated; Sunday/weekend records excluded consistently due unknown broker session conventions; no 2026-12-28 partial data; no cross-asset joins or volume. Source timing/provenance unverified.',
        'split':'strict maturity before start minus seven calendar days; evaluation end purge. Fit scaler/model only on past training, no threshold/PnL/risk fit.',
        'selection':'lowest pooled OOF log loss among five predeclared candidates (Brier secondary diagnostic); compare per-pair training prior and one-feature logistic C=1.',
        'uncertainty':'2000 fixed-seed circular bootstrap draws of 20 dates, date-cluster all seven markets; differences model minus baseline (negative better).',
        'qualification':'retrospective log-loss and Brier below both baselines, plus both bootstrapped log-loss difference upper bounds <0; shadow evidence only. No deployment authorization.'},
        'development':d,'retrospective':result,'promotion_allowed':False,'execution_authorized':False}
if __name__=='__main__':
    p=argparse.ArgumentParser(); p.add_argument('--archive',type=Path,required=True); p.add_argument('--output',type=Path,required=True); a=p.parse_args()
    with a.output.open('x',encoding='utf-8') as f: json.dump(run(a.archive),f,indent=2,allow_nan=False)
