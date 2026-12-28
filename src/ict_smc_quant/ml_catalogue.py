"""Research-only model catalogue; no execution authority."""
CATALOGUE = (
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
    from sklearn.ensemble import RandomForestRegressor, GradientBoostingRegressor, AdaBoostClassifier, IsolationForest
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
        model.set_params(batch_size=min(128,int(tr.sum())),shuffle=False)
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
