from models import *; from joblib import Parallel,delayed; import sys
from sklearn.model_selection import GridSearchCV,KFold; from sklearn.pipeline import Pipeline; from sklearn.compose import TransformedTargetRegressor as TT
def proposed(a,b,j):
    u=a[KN[a,j]]; y=Y[u,j]; f=lambda n,k:base(n,k,X[u],y,X[b])
    return f("gpm0","raw") if j==0 else (f("gpm_lin","phys")+f("gpm1","raw"))/2 if j==1 else (f("svr10","raw")+f("mlp.1","raw"))/2
G={"Ridge":(Ridge(),{"alpha":[.01,.1,1,10,100]}),"SVR":(SVR(),{"C":[1,3,10,30,100],"epsilon":[.02,.05,.1],"gamma":["scale",.02,.1]}),
 "KNN":(KNN(),{"n_neighbors":[1,2,3,5,8],"weights":["uniform","distance"]}),"RF":(RF(200,random_state=42),{"max_features":[.33,.6,1.],"min_samples_leaf":[1,3]}),
 "GB":(GB(random_state=42),{"n_estimators":[100,300],"learning_rate":[.03,.1],"max_depth":[2,3],"subsample":[.7,1.]}),
 "Deeper network":(MLP((256,128,64,32),alpha=.001,learning_rate_init=.001,batch_size=32,max_iter=500,n_iter_no_change=50,random_state=42),{})}
def comp(nm,a,b,j,imp):
    u=a if imp else a[KN[a,j]]; m,g=G[nm]; p=Pipeline([("s",S()),("m",m)])
    if g: p=GridSearchCV(p,{"m__"+q:v for q,v in g.items()},cv=KFold(5,shuffle=True,random_state=0),scoring="neg_mean_squared_error")
    return TT(p,transformer=S()).fit(X[u],Y[u,j]).predict(X[b])
def run(tag,nm,a,b,j):
    return tag,nm,b,j,(proposed(a,b,j) if nm=="Proposed" else comp(nm[:-4],a,b,j,True) if nm.endswith("+imp") else comp(nm,a,b,j,False))
names=["Proposed"]+list(G)+[g+"+imp" for g in G]
if __name__=="__main__":
    tv=np.where(np.isin(SPLIT,["Train","Validation"]))[0]; tr=np.where(SPLIT=="Train")[0]; te=np.where(SPLIT=="Test")[0]
    J=[("test275",nm,tv,te,j) for nm in names for j in range(3)]+[("test228",nm,tr,te,j) for nm in names for j in range(3)]
    J+=[(f"cv{s}",nm,a,b,j) for nm in names for s in range(10) for a,b in folds(379,s) for j in range(3)]
    P={}
    for t,nm,b,j,p in Parallel(30)(delayed(run)(*q) for q in J): P.setdefault((t,nm),np.full((379,3),np.nan))[b,j]=p
    np.save("final.npy",P,allow_pickle=True)
