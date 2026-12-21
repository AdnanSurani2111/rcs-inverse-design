"""Tables from final_v4.npy; loads only NumPy and pandas."""
import numpy as np, pandas as pd
d=np.load("final_v4.npy",allow_pickle=True).item(); P=d["P"]; B=pd.read_csv("formulations_v2.csv"); T=["bending_strength_MPa","loi_pct","afs_fn"]; Y=B[T].to_numpy(float); K=~np.isnan(Y); n=len(B); te=np.where(B.split=="Test")[0]
NM=["Hybrid ensemble","Five networks","Property-wise","Large network","Wide network","Basic network","GB","Deeper network","RF","SVR","Ridge","KNN"]; rows=[]
def s(p,i):
    o=[]
    for j in range(3):
        q=i[K[i,j]]; y=Y[q,j]; e=p[q,j]-y; o.append((1-float(np.sum(e**2))/float(np.sum((y-y.mean())**2)),float(np.sqrt(np.mean(e**2))),float(np.mean(abs(e)))))
    return np.array(o)
allr=np.arange(n); rng=np.random.default_rng(0); I=[rng.integers(0,n,n) for _ in range(2000)]
for tag,k,i in (("cv",10,allr),("test",0,te),("par",5,allr),("src",5,allr)):
    print("==",tag)
    for m in NM:
        L=[P[(tag if not k else f"{tag}{q}"),m] for q in range(max(k,1))]; a=np.array([s(p,i) for p in L]); M=a.mean(0); r=dict(protocol=tag,model=m,**{f"{x}_{t}":M[j,q] for q,x in enumerate(("r2","rmse","mae")) for j,t in enumerate(("BS","LOI","GFN"))},r2_mean=M[:,0].mean(),sd_mean=a[:,:,0].mean(1).std())
        for j,t in enumerate(("BS","LOI","GFN")): r["sd_"+t]=a[:,j,0].std()
        if tag=="cv" and m!="Hybrid ensemble":
            H=[P[f"cv{q}","Hybrid ensemble"] for q in range(10)]; d_=np.array([s(H[b%10],x)[:,0].mean()-s(L[b%10],x)[:,0].mean() for b,x in enumerate(I)]); r.update(lead=d_.mean(),lo=np.percentile(d_,2.5),hi=np.percentile(d_,97.5))
        rows.append(r); print(f"{m:16s} R2",M[:,0].round(3),round(r["r2_mean"],3),"+-",round(r["sd_mean"],3),"RMSE",M[:,1].round(3),"MAE",M[:,2].round(4),"lead",np.round([r.get("lead",0),r.get("lo",0),r.get("hi",0)],3))
pd.DataFrame(rows).to_csv("results_v4.csv",index=False)
