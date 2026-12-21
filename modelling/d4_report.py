from common import *
B=pd.read_csv("formulations_v2.csv"); YB=B[T].to_numpy(float); KB=~np.isnan(YB); n=len(B); sp=B.split.to_numpy()
P=np.load("final_v2.npy",allow_pickle=True).item(); pat=(B.patent!="factory").to_numpy(); rng=np.random.default_rng(1); rows=[]
def S_(p,k): return np.array([r2(YB[k[:,j],j],p[k[:,j],j]) for j in range(3)])
def E_(p,k,h): return np.array([h(YB[k[:,j],j]-p[k[:,j],j]) for j in range(3)])
rmse=lambda e:np.sqrt((e**2).mean()); mae=lambda e:abs(e).mean()
for tag,ss,ti in(("cv",range(10),"5-fold CV, 10 repeats"),("test",[""],"fixed test rows"),("par",range(5),"5-fold CV, samples of one old formulation kept together"),("src",range(5),"whole patents / products held out")):
    k=KB&(sp=="Test")[:,None] if tag=="test" else KB; print("\n",ti,k.sum(0),"| R2 x3, mean, sd | RMSE | MAE | RMSE patent rows")
    for m in dict.fromkeys(q[1] for q in P if q[0].startswith(tag)):
        L=[P[f"{tag}{s}",m] for s in ss]; a=np.array([S_(p,k) for p in L]); e=np.mean([E_(p,k,rmse) for p in L],0); f=np.mean([E_(p,k,mae) for p in L],0); g=np.mean([E_(p,k&pat[:,None],rmse) for p in L],0)
        print(f"{m:26s}",a.mean(0).round(3),a.mean().round(4),a.mean(1).std().round(3),e.round(3),f.round(3),g.round(2)); rows.append([ti,m,*a.mean(0),a.mean(),*e,*f])
pd.DataFrame(rows,columns=["test","model","R2_strength","R2_LOI","R2_GFN","R2_mean","RMSE_strength","RMSE_LOI","RMSE_GFN","MAE_strength","MAE_LOI","MAE_GFN"]).round(4).to_csv("results_v2.csv",index=False)
print("\npaired, CV 10 repeats: wins of 10 (strength, LOI, GFN, mean) | mean difference and 95% interval over formulations"); W_=np.stack([np.bincount(rng.integers(0,n,n),minlength=n) for _ in range(1000)]).astype(float)
def bt(m):
    o=np.zeros((1000,3))
    for j in range(3):
        u=KB[:,j]; w=W_[:,u]; y=YB[u,j]; mu=(w@y)/w.sum(1); tot=w@(y**2)-w.sum(1)*mu**2
        for q in range(10): o[:,j]+=1-(w@((y-P[f"cv{q}",m][u,j])**2))/tot
    return o/10
b0=bt("Proposed")
ALL=["Proposed","Ridge","SVR","KNN","RF","GB","Deeper network"]
for m in ALL[1:]:
    d=np.array([S_(P[f"cv{s}","Proposed"],KB)-S_(P[f"cv{s}",m],KB) for s in range(10)]); z=b0-bt(m); print(f"{m:14s}",(d>0).sum(0),(d.mean(1)>0).sum(),"mean %.4f [%.4f, %.4f]"%(d.mean(),*np.percentile(z.mean(1),[2.5,97.5])),[f"{d[:,j].mean():+.4f} [{np.percentile(z[:,j],2.5):+.4f},{np.percentile(z[:,j],97.5):+.4f}]" for j in range(3)])
