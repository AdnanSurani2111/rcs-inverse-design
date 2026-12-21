"""Repeated cross-validation of the three platform networks (same training as p2_export.forward) on the folds of d3_final.py."""
from p2_export import *
def job(size,s,a,b):
    g=np.random.default_rng(42).permutation(a); k=max(20,len(a)*15//100); return size,s,b,fpred(forward(size,g[k:],g[:k],42),XB[b])
if __name__=="__main__":
    P=np.load("final_v2.npy",allow_pickle=True).item()
    for size,s,b,p in Parallel(30)(delayed(job)(z,s,a,b) for z in SIZES for s in range(10) for a,b in folds(n,s)): P.setdefault((f"cv{s}",f"{size} network"),np.full((n,3),np.nan))[b]=p
    np.save("final_v3.npy",P,allow_pickle=True); R=[]; rng=np.random.default_rng(0)
    q=lambda p,i: np.mean([1-np.nansum((p[i,j]-YB[i,j])**2)/np.nansum((YB[i,j]-np.nanmean(YB[i,j]))**2) for j in range(3)])
    I=[rng.integers(0,n,n) for _ in range(1000)]; M0=np.mean([P[f"cv{s}","Proposed"] for s in range(10)],0)
    for m in ["Proposed"]+[z+" network" for z in SIZES]+["Deeper network","GB","RF","SVR","Ridge","KNN"]:
        L=[P[f"cv{s}",m] for s in range(10)]; a=np.array([score(YB,p,KB) for p in L]); e=lambda h:np.mean([[h(YB[KB[:,j],j]-p[KB[:,j],j]) for j in range(3)] for p in L],0)
        r=[m,*a.mean(0),a.mean(),*a.std(0),a.mean(1).std(),*e(lambda q:np.sqrt((q**2).mean())),*e(lambda q:abs(q).mean())]
        d=[np.mean([q(P[f"cv{s}","Proposed"],i)-q(L[s],i) for s in range(0,10,3)]) for i in I] if m!="Proposed" else [0]
        r+=[np.mean(d),*np.percentile(d,[2.5,97.5])]; R.append(r); print(f"{m:16s}",a.mean(0).round(3),a.mean().round(3),"+-",a.mean(1).std().round(3),np.round(r[9:15],3),"lead",np.round(r[15:],3))
    pd.DataFrame(R,columns=["model","r2_BS","r2_LOI","r2_GFN","r2_mean","sd_BS","sd_LOI","sd_GFN","sd_mean","rmse_BS","rmse_LOI","rmse_GFN","mae_BS","mae_LOI","mae_GFN","lead","lead_lo","lead_hi"]).to_csv("cv_table.csv",index=False)
