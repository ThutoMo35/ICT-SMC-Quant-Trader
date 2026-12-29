"""Research-only model catalogue; no execution authority."""
CATALOGUE = (
("random_forest_classifier","classification"),("extra_trees_classifier","classification"),("gradient_boosting_classifier","classification"),
("linear_regression","forecast"),("logistic_regression","classification"),
("decision_tree","classification"),("random_forest","forecast"),
("svm","classification"),("knn","classification"),("naive_bayes","classification"),
("gradient_boosting","forecast"),("adaboost","classification"),("xgboost","forecast"),
("kmeans","regime"),("hierarchical","research"),("dbscan","research"),
("pca","features"),("tsne","visualization"),("q_learning","simulation"),
("sarsa","simulation"),("dqn","simulation"),("policy_gradient","simulation"),
("actor_critic","simulation"),("neural_network","classification"),("cnn","sequence"),
("rnn","sequence"),("lstm","sequence"),("transformer","sequence"),
("kmeans_plus_plus","initialization"),("autoencoder","anomaly"),
("isolation_forest","anomaly"),("mdp","simulation_environment"),("genetic_algorithm","optimization"))

def build(name, resources, seed=42):
    if resources.get("training_allowed") is not True:
        raise RuntimeError("training deferred")
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler
    from sklearn.linear_model import LinearRegression, LogisticRegression
    from sklearn.tree import DecisionTreeClassifier
    from sklearn.ensemble import RandomForestRegressor, GradientBoostingRegressor, AdaBoostClassifier, IsolationForest, RandomForestClassifier, ExtraTreesClassifier, GradientBoostingClassifier
    from sklearn.svm import SVC
    from sklearn.neighbors import KNeighborsClassifier
    from sklearn.naive_bayes import GaussianNB
    from sklearn.cluster import KMeans, AgglomerativeClustering, DBSCAN
    from sklearn.decomposition import PCA
    from sklearn.manifold import TSNE
    from sklearn.neural_network import MLPClassifier
    workers=max(1,min(8,int(resources["workers"])))
    factories={
      "linear_regression":lambda:make_pipeline(StandardScaler(),LinearRegression(n_jobs=workers)),
      "logistic_regression":lambda:make_pipeline(StandardScaler(),LogisticRegression(max_iter=300,random_state=seed)),
      "decision_tree":lambda:DecisionTreeClassifier(max_depth=4,min_samples_leaf=30,random_state=seed),
      "random_forest_classifier":lambda:RandomForestClassifier(n_estimators=100,max_depth=3,min_samples_leaf=20,n_jobs=workers,random_state=seed),
      "extra_trees_classifier":lambda:ExtraTreesClassifier(n_estimators=100,max_depth=3,min_samples_leaf=20,n_jobs=workers,random_state=seed),
      "gradient_boosting_classifier":lambda:GradientBoostingClassifier(n_estimators=60,max_depth=2,min_samples_leaf=20,random_state=seed),
      "random_forest":lambda:RandomForestRegressor(n_estimators=100,max_depth=4,min_samples_leaf=30,n_jobs=workers,random_state=seed),
      "svm":lambda:make_pipeline(StandardScaler(),SVC(cache_size=max(1,min(128,resources["memory_bytes"]//(4*2**20))))),
      "knn":lambda:make_pipeline(StandardScaler(),KNeighborsClassifier(n_jobs=workers)),
      "naive_bayes":GaussianNB,
      "gradient_boosting":lambda:GradientBoostingRegressor(max_depth=2,random_state=seed),
      "adaboost":lambda:AdaBoostClassifier(random_state=seed),
      "kmeans":lambda:make_pipeline(StandardScaler(),KMeans(n_clusters=3,init="k-means++",n_init=10,random_state=seed)),
      "hierarchical":lambda:make_pipeline(StandardScaler(),AgglomerativeClustering(n_clusters=3)),
      "dbscan":lambda:make_pipeline(StandardScaler(),DBSCAN(n_jobs=workers)),
      "pca":lambda:make_pipeline(StandardScaler(),PCA(n_components=.95)),
      "tsne":lambda:TSNE(random_state=seed,n_jobs=workers),
      "neural_network":lambda:make_pipeline(StandardScaler(),MLPClassifier(hidden_layer_sizes=(32,),max_iter=200,random_state=seed)),
      "isolation_forest":lambda:IsolationForest(n_estimators=100,n_jobs=workers,random_state=seed),
    }
    if name=="kmeans_plus_plus": name="kmeans"
    if name=="xgboost":
        from xgboost import XGBRegressor
        return XGBRegressor(n_estimators=100,max_depth=3,n_jobs=workers,random_state=seed)
    if name not in factories: raise NotImplementedError(name)
    return factories[name]()


def backprop_walk_forward(bars, *, resources, epochs=20, seed=42):
    """Bounded MLP shadow challenger, fitting only matured, nonoverlapping labels.

    Standardization is fit on training only. Each fold has a separate validation
    window and one-day embargo on either side; untouched test outcomes are
    report-only. No model artifact is promoted or used in execution.
    """
    if resources.get("training_allowed") is not True:
        return {"status":"deferred_resource_limits","execution_authorized":False}
    if type(epochs) is not int or not 1<=epochs<=50:raise ValueError("bounded epochs required")
    import numpy as np
    from collections import defaultdict
    from datetime import timedelta
    from math import log,isfinite
    from sklearn.metrics import brier_score_loss,log_loss
    from threadpoolctl import threadpool_limits
    from .scanner import scan_bars
    from .risk_advanced import closed_replay_metrics
    b=list(bars);step=timedelta(minutes=15)
    if len(b)>50000 or not b:raise ValueError("bounded history required")
    if len({(x.instrument,x.venue,x.timeframe) for x in b})!=1 or any(not x.is_closed or x.timeframe.lower() not in ("15m","m15") or x.received_at<x.timestamp+step or not all(isfinite(v) and v>0 for v in (x.open,x.high,x.low,x.close)) for x in b):
        raise ValueError("invalid training series")
    if any(y.timestamp-x.timestamp!=step for x,y in zip(b,b[1:])):raise ValueError("discontinuous training series")
    by=defaultdict(list)
    for c in scan_bars(b):by[c.detected_at].append(c)
    ids=[];features=[];gross=[];next_i=20
    for i in range(20,len(b)-5):
        cs=by[b[i].timestamp]
        if i<next_i or not cs or len({c.direction for c in cs})!=1:continue
        c=min(cs,key=lambda c:(-c.evidence_score,c.setup_type,c.setup_id))
        d=1 if c.direction=="bullish" else -1
        # Assume simulated historical close receipt; reject late features relative
        # to the second-next-open entry, never learn from a not-yet-observable label.
        if max(x.received_at for x in b[i-20:i+1])>=b[i+2].timestamp:continue
        vol=sum(abs(log(b[j].close/b[j-1].close)) for j in range(i-13,i+1))/14
        features.append([c.evidence_score,vol,d*log(b[i].close/b[i-20].close),d])
        ids.append(i);gross.append(d*log(b[i+5].close/b[i+2].open));next_i=i+6
    ids=np.asarray(ids);x=np.asarray(features);g=np.asarray(gross)
    if len(ids)<100:return {"status":"insufficient_data","samples":len(ids),"execution_authorized":False}
    y=(g>.0012).astype(int);folds=[];aggregated={6:[],12:[]}
    for start in range(2880,len(b)-1343,1344):
        val_start=start-672
        tr=np.array([i+5<val_start-96 and b[i+5].received_at<b[val_start-96].timestamp for i in ids])
        va=np.array([val_start<=i and i+5<start-96 and b[i+5].received_at<b[start-96].timestamp for i in ids])
        te=(ids>=start)&(ids+5<start+1344)
        if min(tr.sum(),va.sum(),te.sum())<20:continue
        pipeline=build("neural_network",resources,seed=seed)
        scaler,model=pipeline.steps[0][1],pipeline.steps[1][1]
        train_x=scaler.fit_transform(x[tr]);valid_x=scaler.transform(x[va]);test_x=scaler.transform(x[te])
        model.set_params(batch_size=min(128,max(1,int(resources.get("batch_size",128))),int(tr.sum())),shuffle=False)
        curve=[]
        with threadpool_limits(limits=1):
            for epoch in range(epochs):
                model.partial_fit(train_x,y[tr],classes=np.array([0,1]))
                vp=model.predict_proba(valid_x)[:,1]
                curve.append({"epoch":epoch+1,"train_loss":float(model.loss_),"validation_log_loss":float(log_loss(y[va],vp,labels=[0,1]))})
            pp=model.predict_proba(test_x)[:,1]
        validation_selected=g[va][vp>=.60]
        gate=len(validation_selected)>=10 and float(np.mean(validation_selected-.0012))>0
        selected=pp>=.60 if gate else np.zeros(len(pp),dtype=bool)
        metrics={}
        for cost in (6,12):
            outcomes=[(b[i+5].timestamp+step,float(r-cost/10000)) for i,r in zip(ids[te][selected],g[te][selected])]
            aggregated[cost].extend(outcomes)
            metrics[str(cost)]=closed_replay_metrics(outcomes,b[start].timestamp.date(),b[start+1343].timestamp.date())
        folds.append(dict(start=b[start].timestamp.isoformat(),train=int(tr.sum()),validation=int(va.sum()),test=int(te.sum()),
            curve=curve,validation_selected=int(len(validation_selected)),validation_net_mean_12bps=float(np.mean(validation_selected-.0012)) if len(validation_selected) else None,
            validation_gate=bool(gate),test_brier=float(brier_score_loss(y[te],pp)),
            base_rate_brier=float(brier_score_loss(y[te],np.full(len(pp),np.mean(y[tr])))),test_selected=int(selected.sum()),metrics=metrics))
    aggregate={str(c):closed_replay_metrics(v,b[2880].timestamp.date(),b[min(2880+1344*len(folds)-1,len(b)-1)].timestamp.date()) for c,v in aggregated.items()} if folds else {}
    return dict(status="research_only" if folds else "insufficient_data",version="mlp-backprop-shadow-v1",epochs=epochs,
                seed=seed,nonoverlapping_samples=len(ids),folds=folds,aggregate=aggregate,
                promotion_allowed=False,execution_authorized=False,
                limitations="Previously inspected historical bars; fixed second-next-open proxy; no broker fills or funding; validation screening not proof of positive edge.")


def session_feature_ablation(bars, *, start, validation, holdout, end, resources, crypto=False, epochs=12):
    """Same nonoverlapping baseline setups across three frozen feature variants.
    Local research only, chronological split/embargo, independent asset models.
    """
    if resources.get("training_allowed") is not True:return {"status":"deferred_resource_limits","execution_authorized":False}
    if type(epochs) is not int or not 1<=epochs<=30:raise ValueError("bounded epochs required")
    from datetime import timedelta
    from math import log,sin,cos,pi
    from statistics import mean
    from collections import defaultdict
    from .session_matrix import _segments,_signals,channel_signals,STRATEGIES
    from .temporal import session_profile
    from .scanner import scan_bars
    from .risk_advanced import closed_replay_metrics
    import numpy as np
    from sklearn.metrics import brier_score_loss,log_loss
    from threadpoolctl import threadpool_limits
    b=list(bars);step=timedelta(minutes=15)
    if not b or len(b)>50000 or not start<validation<holdout<end:raise ValueError("invalid data/split")
    if len({(x.instrument,x.venue,x.timeframe) for x in b})!=1 or any(not x.is_closed or x.received_at<x.timestamp+step for x in b) or any(y.timestamp<=x.timestamp for x,y in zip(b,b[1:])):raise ValueError("invalid series")
    rows=[]
    for seg in _segments(b):
        if len(seg)<30:continue
        by=defaultdict(list)
        for c in scan_bars(seg):by[c.detected_at].append(c)
        all_signals=_signals(seg)
        channels={r["timestamp"]:r for r in channel_signals(seg)}
        nxt=24
        for i in range(24,len(seg)-5):
            current=seg[i];cs=by[current.timestamp]
            if i<nxt or not cs or len({c.direction for c in cs})!=1:continue
            c=min(cs,key=lambda c:(-c.evidence_score,c.setup_type,c.setup_id));d=1 if c.direction=="bullish" else -1
            entry=seg[i+2];ex=seg[i+5];p=session_profile(current.received_at,crypto=crypto);pe=session_profile(entry.timestamp,crypto=crypto)
            if p["session"]=="fx_closed" or (p["session"],p["killzones"])!=(pe["session"],pe["killzones"]) or pe["session"]!=session_profile(ex.timestamp,crypto=crypto)["session"]:continue
            if current.received_at>=entry.timestamp or max(x.received_at for x in seg[i-20:i+1])>=entry.timestamp:continue
            stamp=entry.timestamp;resolved=ex.received_at
            if start<=stamp and resolved<validation-timedelta(days=1):fold="train"
            elif validation<=stamp and resolved<holdout-timedelta(days=1):fold="validation"
            elif holdout+timedelta(days=1)<=stamp and resolved<end:fold="test"
            else:continue
            ch=channels.get(current.timestamp)
            if not ch or ch["atr"]<=0 or ch["stoch_d"] is None:continue
            baseline=[c.evidence_score,mean(abs(log(seg[j].close/seg[j-1].close)) for j in range(i-13,i+1)),d*log(current.close/seg[i-20].close),d]
            hour=p["cat_hour"]
            time_features=[sin(hour*2*pi/24),cos(hour*2*pi/24),p["cat_weekday"]/6,
              *[int(name in p["active_sessions"]) for name in ("sydney","tokyo","london","new_york")],int(p["overlap"]),len(p["killzones"]),int(p["session"]=="crypto_weekend")]
            indicator=[d*(current.close-ch["mid"])/ch["atr"],ch["atr"]/current.close,d*(ch["stoch_k"]-ch["stoch_d"])/100,
                *[int(d in all_signals[k].get(current.timestamp,set())) for k in STRATEGIES],
                *[int(-d in all_signals[k].get(current.timestamp,set())) for k in STRATEGIES]]
            rows.append((fold,ex.timestamp+step-timedelta(microseconds=1),d*log(ex.close/entry.open),baseline,time_features,indicator));nxt=i+6
    splits={k:[r for r in rows if r[0]==k] for k in ("train","validation","test")}
    if min(map(len,splits.values()))<20:return {"status":"insufficient_data","counts":{k:len(v) for k,v in splits.items()},"execution_authorized":False}
    variants={}
    for kind in ("baseline","session","session_indicators","regularized_logistic"):
        def vector(r):return r[3]+(r[4] if kind!="baseline" else [])+(r[5] if kind in ("session_indicators","regularized_logistic") else [])
        xs={k:np.asarray([vector(r) for r in v]) for k,v in splits.items()}
        gross={k:np.asarray([r[2] for r in v]) for k,v in splits.items()}
        ys={k:(v>.0012).astype(int) for k,v in gross.items()}
        pipe=build("logistic_regression" if kind=="regularized_logistic" else "neural_network",resources,seed=42);scaler,model=pipe.steps[0][1],pipe.steps[1][1]
        train=scaler.fit_transform(xs["train"]);valid=scaler.transform(xs["validation"]);test=scaler.transform(xs["test"])
        curve=[]
        with threadpool_limits(limits=1):
            if kind=="regularized_logistic":
                if len(set(ys["train"]))<2:continue
                model.set_params(C=.1)
                model.fit(train,ys["train"])
                vp=model.predict_proba(valid)[:,1]
                curve.append({"epoch":0,"train_loss":float(log_loss(ys["train"],model.predict_proba(train)[:,1],labels=[0,1])),"validation_log_loss":float(log_loss(ys["validation"],vp,labels=[0,1]))})
            else:
                model.set_params(batch_size=min(128,max(1,int(resources.get("batch_size",128))),len(train)),shuffle=False)
                for epoch in range(epochs):
                    model.partial_fit(train,ys["train"],classes=np.array([0,1]))
                    vp=model.predict_proba(valid)[:,1]
                    curve.append({"epoch":epoch+1,"train_loss":float(model.loss_),"validation_log_loss":float(log_loss(ys["validation"],vp,labels=[0,1]))})
            tp=model.predict_proba(test)[:,1]
        sel=gross["validation"][vp>=.60]
        gate=len(sel)>=10 and float(np.mean(sel-.0012))>0
        mask=tp>=.60 if gate else np.zeros(len(tp),dtype=bool)
        metrics={}
        for cost in (6,12):
            outcomes=[(r[1],r[2]-cost/10000) for r,on in zip(splits["test"],mask) if on]
            metrics[str(cost)]=closed_replay_metrics(outcomes,holdout.date(),(end-timedelta(seconds=1)).date())
        variants[kind]={"curve":curve,"validation_gate":bool(gate),"validation_selected":len(sel),
          "validation_mean_12bps":float(np.mean(sel-.0012))*10000 if len(sel) else None,"test_selected":int(mask.sum()),
          "test_brier":float(brier_score_loss(ys["test"],tp)),"base_rate_brier":float(brier_score_loss(ys["test"],np.full(len(tp),np.mean(ys["train"])))), "metrics":metrics}
    return dict(status="research_only",instrument=b[0].instrument,venue=b[0].venue,
        counts={k:len(v) for k,v in splits.items()},variants=variants,epochs=epochs,promotion_allowed=False,execution_authorized=False)


def supervised_unsupervised_review(train, test, *, cutoff, resources):
    """Research-only learning comparison on resolved, chronological feature rows.

    Each row contains (signal/exit receipt dict, features, binary cost-net label).
    Unsupervised transforms fit only on prior rows. No trade authority or
    automatic model promotion. SVM margins are not treated as probabilities.
    """
    from datetime import timedelta
    from math import isfinite
    if resources.get("training_allowed") is not True:
        return {"status":"deferred_resource_limits","execution_authorized":False}
    if cutoff.utcoffset() != timedelta(0) or not 100<=len(train)<=50000 or not 30<=len(test)<=50000:
        raise ValueError("invalid review window or sample size")
    from sklearn.metrics import accuracy_score,balanced_accuracy_score,brier_score_loss,log_loss
    from threadpoolctl import threadpool_limits
    import numpy as np
    def unpack(rows, training):
        last=None
        for r,x,y in rows:
            t,e=r["signal_available_at"],r["at"]
            if (t.utcoffset()!=timedelta(0) or e.utcoffset()!=timedelta(0) or e<t
                or last is not None and t<=last
                or training and e>=cutoff-timedelta(hours=24)
                or not training and t<cutoff or y not in (0,1)
                or not x or not all(isfinite(v) for v in x)):
                raise ValueError("unresolved, overlapping cutoff, invalid or unordered sample")
            last=t
        x=np.asarray([v for _,v,_ in rows],dtype=float)
        if x.ndim!=2 or not 1<=x.shape[1]<=64:
            raise ValueError("invalid feature shape")
        return x,np.asarray([y for _,_,y in rows],dtype=int)
    a,ya=unpack(train,True);b,yb=unpack(test,False)
    if a.shape[1]!=b.shape[1] or len(set(ya))!=2 or len(set(yb))!=2:
        raise ValueError("two-class matched evaluation required")
    prior=float(ya.mean());threshold=.55
    def score(p,label):
        result=dict(accuracy=float(accuracy_score(yb,label)),balanced_accuracy=float(balanced_accuracy_score(yb,label)))
        if p is not None:
            from .sequence_intelligence import binary_entropy_summary
            result.update(brier=float(brier_score_loss(yb,p)),log_loss=float(log_loss(yb,p,labels=[0,1])),
                          accepted=int(np.sum(p>=threshold)),probability_entropy=binary_entropy_summary(p))
        return result
    def evaluate(name,model,x,z):
        model.fit(x,ya)
        pred=model.predict(z)
        if hasattr(model,"predict_proba"):
            pp=model.predict_proba(z)[:,list(model.classes_).index(1)]
        else:pp=None
        result=dict(score=score(pp,pred),positive_predictions=int(sum(pred==1)))
        if name=="neural_network":
            result["iterations"]=int(model.steps[-1][1].n_iter_)
            result["iteration_cap_reached"]=bool(model.steps[-1][1].n_iter_>=50)
        return result
    with threadpool_limits(limits=1):
        supervised={}
        for key in ("svm","knn","neural_network","logistic_regression"):
            model=build(key,resources,seed=17)
            if key=="neural_network":
                model.set_params(mlpclassifier__activation="relu",mlpclassifier__max_iter=50,
                                 mlpclassifier__batch_size=min(64,resources.get("batch_size",64),len(a)),
                                 mlpclassifier__shuffle=False)
            supervised[key]=evaluate(key,model,a,b)
        # Fit KMeans and PCA using the same training rows, never recompute
        # centroids or normalization on evaluation data.
        clusters=build("kmeans",resources,seed=17).fit(a)
        pca=build("pca",resources,seed=17).fit(a)
        anomaly=build("isolation_forest",resources,seed=17).fit(a)
        ca,cb=clusters.predict(a),clusters.predict(b)
        pa,pb=pca.transform(a),pca.transform(b)
        counts_a=np.bincount(ca,minlength=3);counts_b=np.bincount(cb,minlength=3)
        # Cluster identity is a regime descriptor, never a trade direction.
        unsupervised=dict(train_cluster_counts=counts_a.tolist(),test_cluster_counts=counts_b.tolist(),
             cluster_distribution_l1=float(np.abs(counts_a/len(a)-counts_b/len(b)).sum()),
             pca_components=int(pa.shape[1]),pca_explained_variance=float(pca.steps[-1][1].explained_variance_ratio_.sum()),
             train_anomaly_count=int((anomaly.predict(a)==-1).sum()),test_anomaly_count=int((anomaly.predict(b)==-1).sum()))
        za=np.column_stack([a,pa,np.eye(3)[ca]])
        zb=np.column_stack([b,pb,np.eye(3)[cb]])
        hybrid=evaluate("regime_logistic",build("logistic_regression",resources,seed=17),za,zb)
    from .mathematical_diagnostics import group_comparison,causal_vector_trajectory,set_diagnostics
    # Train-fitted clusters are descriptive group labels, not trading signals.
    math_report={}
    if all("log_account_proxy" in r and "entry_at" in r for r,_,_ in test):
        names=[str(int(v)) for v in cb]
        net=[r["log_account_proxy"]["20"] for r,_,_ in test]
        duration=[(r["at"]-r["entry_at"]).total_seconds() for r,_,_ in test]
        try:
            math_report["anova"]=group_comparison(names,net)
            math_report["manova"]=group_comparison(names,list(zip(net,duration)),multivariate=True)
        except ValueError as exc:
            math_report["group_statistics_unavailable"]=str(exc)
    keys=[f"feature_{i}" for i in range(a.shape[1])]
    scales=dict(zip(keys,map(float,np.maximum(np.std(a,axis=0),1e-12))))
    recent=[(r["signal_available_at"],r["signal_available_at"],dict(zip(keys,x))) for r,x,_ in test[-10:]]
    math_report["feature_trajectory"]=causal_vector_trajectory(recent,as_of=recent[-1][0],feature_scales=scales)
    base_brier=float(brier_score_loss(yb,np.full(len(b),prior)))
    req={"matched_history","prior_relative_predictive_improvement","positive_independent_profit","broker_demo_verified"}
    obs={"matched_history"}
    if hybrid["score"]["brier"]<base_brier:obs.add("prior_relative_predictive_improvement")
    math_report["evidence_sets"]=set_diagnostics(req,obs,{"live_authority"})
    return dict(status="research_only",training_samples=len(a),evaluation_samples=len(b),
        prior=prior,baseline=score(np.full(len(b),prior),np.full(len(b),int(prior>=.5))),
        supervised=supervised,unsupervised=unsupervised,hybrid=hybrid,mathematics=math_report,
        promotion_allowed=False,execution_authorized=False,
        limitations="Historical diagnostic; predictive scores not trade profit. SVM uses class labels only, not calibrated probabilities.")
