"""What each data-preparation step contributes: hybrid ensemble, 10 x 5-fold CV on identical folds, scored on known property values only.
Imputers and outlier limits are fitted on the training fold only."""
import p5_final as H, p2_export as E
from p5_final import *
from sklearn.ensemble import ExtraTreesRegressor
from sklearn.experimental import enable_iterative_imputer  # noqa
from sklearn.impute import IterativeImputer
PROC=["coating_temp_C","mixing_capacity_kg","cooling_water_pct","total_liquid_pct","stca_mixing_time_s","stca_mixing_stages","coating_temp_missing","factory_process_missing"]
fac=(B.patent=="factory").to_numpy(); X0,Y0,K0=XB.copy(),YB.copy(),KB.copy()
def scal(a):
    m,s_,cnt=[],[],{}
    for c in CONT:
        v=E.XB[a][:,FF.index(c)]
        if c in FLAG_OF:
            w=v[E.XB[a][:,FF.index(FLAG_OF[c])]==0]; v=w if len(w) else v   # a column no training record states: use its stored fill value
        m.append(v.mean()); s_.append(v.std() if v.std()>1e-9 else 1.); cnt[c]=len(v)
    return np.array(m),np.array(s_),np.nanmean(E.YB[a],0),np.nanstd(E.YB[a],0),cnt
def setd(x,y): E.XB=H.XB=x; E.YB=H.YB=y; E.KB=H.KB=~np.isnan(y); E.scalers=scal
def job(v,s,a,b):
    x,y=X0.copy(),Y0.copy()
    if v=="No process columns": x[:,[FF.index(c) for c in PROC]]=0
    if v=="No sand and resin descriptors": x[:,[FF.index(c) for c in NEW]]=0
    if v=="Factory records only": a=a[fac[a]]
    if v=="Unknown properties filled, column median": m=np.nanmedian(y[a],0); y[a]=np.where(np.isnan(y[a]),m,y[a])
    if v=="Unknown properties filled, joint imputer":
        Z=np.column_stack([x,y]); q=IterativeImputer(ExtraTreesRegressor(100,random_state=s,n_jobs=1),max_iter=5,random_state=s).fit(Z[a]); y[a]=q.transform(Z[a])[:,-3:]
    nrem=0
    if v=="Outliers screened over all records":
        lo,hi=np.nanpercentile(y[a],[25,75],axis=0); w=1.5*(hi-lo); bad=((y[a]<lo-w)|(y[a]>hi+w)).any(1); nrem=int(bad.sum()); a=a[~bad]
    setd(x,y); p=hybrid(members(a),ridge(a),x[b]); return v,s,b,p,nrem
V=["Full method","No process columns","No sand and resin descriptors","Factory records only","Unknown properties filled, column median","Unknown properties filled, joint imputer","Outliers screened over all records"]
if __name__=="__main__":
    P={}; R={}
    for v,s,b,p,r in Parallel(30)(delayed(job)(v,s,a,b) for v in V for s in range(10) for a,b in folds(n,s)):
        P.setdefault((v,s),np.full((n,3),np.nan))[b]=p; R.setdefault(v,[]).append(r)
    r2=lambda p,m:[1-((p[m&K0[:,j],j]-Y0[m&K0[:,j],j])**2).sum()/((Y0[m&K0[:,j],j]-Y0[m&K0[:,j],j].mean())**2).sum() for j in range(3)]
    rows=[]
    for v in V:
        A=np.array([r2(P[v,s],np.ones(n,bool)) for s in range(10)]); F_=np.array([r2(P[v,s],fac) for s in range(10)]); L=np.array([r2(P[v,s],~fac)[0] for s in range(10)])
        e=np.array([np.sqrt(np.mean((P[v,s][~fac&K0[:,0],0]-Y0[~fac&K0[:,0],0])**2)) for s in range(10)])
        rows.append(dict(variant=v,BS=A[:,0].mean(),LOI=A[:,1].mean(),GFN=A[:,2].mean(),mean=A.mean(),sd=A.mean(1).std(ddof=1),factory_mean=F_.mean(),patent_BS=L.mean(),patent_BS_sd=L.std(ddof=1),patent_BS_rmse=e.mean(),removed=np.mean(R[v])))
    d=pd.DataFrame(rows); d.to_csv("ablation.csv",index=False); np.save("ablation.npy",P,allow_pickle=True); print(d.round(3).to_string())
