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
