from s7_final import *; from sklearn.cluster import DBSCAN
pr=pd.read_csv(DATA/"products.csv"); fac=~LIT; g=np.empty(379,object)
N=pr.drop_duplicates(["r","h","st"]).reset_index(drop=True)   # products with the same nominal recipe are kept together
q=np.array([[((X[i,0]/a.r-1)/.01)**2+((X[i,1]/a.h-1)/.01)**2+(100 if X[i,I["stca_mixing_stages"]]!=a.st else 0) for a in N.itertuples()] for i in np.where(fac)[0]])
g[np.where(fac)[0]]=[f"P{i}" for i in q.argmin(1)]; print("batches per recipe",np.bincount(q.argmin(1)),"largest distance (sd)",np.sqrt(q.min(1)).max().round(1))
s=S().fit_transform(X[LIT]); l=DBSCAN(eps=1.0,min_samples=1).fit(s).labels_; g[np.where(LIT)[0]]=[f"L{q}" for q in l]; print("literature clusters",len(set(l)))
np.save("groups.npy",g.astype(str))
# estimate of the highest reachable R2: the simulated batches of one factory product differ only by the random scatter of
# Section 2.2 of the paper (ingredient amounts and properties), so the product mean serves as the reference predictor
# (leave-one-out free variance estimate)
for j in range(3):
    u=KN[:,j]; sse=0.; dof=0
    for q in set(g[fac]):
        v=Y[(g==q)&u,j]; sse+=((v-v.mean())**2).sum()*len(v)/(len(v)-1)
    tot=((Y[u,j]-Y[u,j].mean())**2).sum(); print(T[j],"factory scatter alone costs R2 of",round(sse/tot,4),"-> ceiling if every patent row were predicted perfectly",round(1-sse/tot,4))
from sklearn.model_selection import GroupKFold
rng=np.random.default_rng(0); J=[]; R=5; ug=np.unique(g)
for s_ in range(R):
    pm=rng.permutation(len(ug))
    for f in range(10):
        b=np.where(np.isin(g,ug[pm[f::10]]))[0]; a=np.setdiff1d(np.arange(379),b); J+=[(s_,nm,a,b,j) for nm in names[:7] for j in range(3)]
Pg={}
for t,nm,b,j,p in Parallel(30)(delayed(run)(*q) for q in J): Pg.setdefault((t,nm),np.full((379,3),np.nan))[b,j]=p
np.save("grouped.npy",Pg,allow_pickle=True); print("\nwhole products / patent recipe families held out: R2 x3, mean, sd | MAE")
for nm in names[:7]:
    a=np.array([score(Y,Pg[s_,nm],KN) for s_ in range(R)]); print(f"{nm:14s}",a.mean(0).round(2),a.mean().round(2),a.mean(1).std().round(2),np.mean([[abs(Y[KN[:,j],j]-Pg[s_,nm][KN[:,j],j]).mean() for j in range(3)] for s_ in range(R)],0).round(3))
