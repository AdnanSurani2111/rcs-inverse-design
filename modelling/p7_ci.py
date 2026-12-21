"""Paired bootstrap over formulations: lead of the hybrid ensemble, averaged over the ten repeats in every resample."""
import numpy as np, pandas as pd
P=np.load("final_v4.npy",allow_pickle=True).item()["P"]; B=pd.read_csv("formulations_v2.csv"); Y=B[["bending_strength_MPa","loi_pct","afs_fn"]].to_numpy(float); n=len(B); rng=np.random.default_rng(0); W=np.array([np.bincount(rng.integers(0,n,n),minlength=n) for _ in range(4000)],float)
def R(m):
    o=np.zeros((4000,3,2))
    for j in range(3):
        k=~np.isnan(Y[:,j]); y=Y[k,j]; w=W[:,k]; s=w.sum(1); var=(w@y**2)/s-((w@y)/s)**2
        for q in range(10): e=P[f"cv{q}",m][k,j]-y; o[:,j,0]+=(1-(w@e**2)/s/var)/10; o[:,j,1]+=(w@abs(e))/s/10
    return o
H=R("Hybrid ensemble"); out=[]
for m in ["Five networks","Large network","Wide network","Basic network","GB","Deeper network","RF","SVR","Ridge","KNN"]:
    d=H-R(m); r=dict(model=m)
    for nm,x in (("mean R2",d[:,:,0].mean(1)),("R2 BS",d[:,0,0]),("R2 LOI",d[:,1,0]),("R2 GFN",d[:,2,0]),("MAE BS",d[:,0,1]),("MAE LOI",d[:,1,1]),("MAE GFN",d[:,2,1])): r[nm]=f"{x.mean():+.4f} [{np.percentile(x,2.5):+.4f},{np.percentile(x,97.5):+.4f}]"
    out.append(r)
pd.DataFrame(out).to_csv("lead_ci.csv",index=False); pd.set_option("display.width",300,"display.max_columns",9,"display.max_colwidth",40); print(pd.DataFrame(out).to_string(index=False))
