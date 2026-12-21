from s7_final import *
B=pd.read_csv("formulations_v2.csv"); from d2_select import NEW
XB=B[F+NEW].to_numpy(float); YB=B[T].to_numpy(float); KB=~np.isnan(YB); n=len(B); par=B.parent.to_numpy(); sp=B.split.to_numpy(); fid=D.formulation_id.to_numpy(); row=dict(zip(fid,range(379)))
DES={0:[("ridge","raw"),("mlp.1","phys")],1:[("gpm_lin","phys"),("gpm1_lin","phys"),("gpm1","phys")],2:[("gpm_lin","raw")]}
OLD={0:[("gpm0","raw")],1:[("gpm_lin","phys"),("gpm1","raw")],2:[("svr10","raw"),("mlp.1","raw")]}
def new(nm,a,b,j):
    a=a[KB[a,j]]
    if nm=="Proposed": return np.mean([base(*q,XB[a],YB[a,j],XB[b]) for q in DES[j]],0)
    m,g=G[nm]; p=Pipeline([("s",S()),("m",m)])
    if g: p=GridSearchCV(p,{"m__"+q:v for q,v in g.items()},cv=KFold(5,shuffle=True,random_state=0),scoring="neg_mean_squared_error")
    return TT(p,transformer=S()).fit(XB[a],YB[a,j]).predict(XB[b])
def old(nm,a,b,j):   # same truth and same folds, but the original 379-row table as training data and inputs
    t=np.array([i for i in range(379) if fid[i] not in set(par[b]) and KN[i,j]]); q=np.array([row[p] for p in par[b]])
    if nm=="Proposed(old design)": return np.mean([base(*z,X[t],Y[t,j],X[q]) for z in OLD[j]],0)
    return comp(nm,t,q,j,False)
def run(tag,nm,a,b,j): return tag,nm,b,j,(old(nm[4:],a,b,j) if nm.startswith("OLD ") else new(nm,a,b,j))
def gfolds(gr,s,k):
    u=np.unique(gr); pm=np.random.default_rng(s).permutation(len(u)); return [(np.where(~np.isin(gr,u[pm[f::k]]))[0],np.where(np.isin(gr,u[pm[f::k]]))[0]) for f in range(k)]
ALL=["Proposed"]+list(G)
if __name__=="__main__":
    J=[]
    tv=np.where(np.isin(sp,["Train","Validation"]))[0]; te=np.where(sp=="Test")[0]
    J+=[("test",m,tv,te,j) for m in ALL for j in range(3)]
    J+=[(f"cv{s}",m,a,b,j) for m in ALL for s in range(10) for a,b in folds(n,s) for j in range(3)]
    J+=[(f"par{s}",m,a,b,j) for m in ALL+["OLD Proposed(old design)","OLD SVR","OLD GB","OLD RF"] for s in range(5) for a,b in gfolds(par,s,5) for j in range(3)]
    pr=np.load("groups.npy"); src=np.array([B.patent[i] if B.patent[i]!="factory" else pr[row[par[i]]] for i in range(n)])
    J+=[(f"src{s}",m,a,b,j) for m in ALL for s in range(5) for a,b in gfolds(src,s,10) for j in range(3)]
    P={}
    for t,m,b,j,p in Parallel(30)(delayed(run)(*q) for q in J): P.setdefault((t,m),np.full((n,3),np.nan))[b,j]=p
    np.save("final_v2.npy",P,allow_pickle=True)
