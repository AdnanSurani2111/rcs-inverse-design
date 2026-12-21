from p2_export import *
from p3_select_joint import dev
def r(s,a,b):
    t=a[KB[a,0]]; o={}
    for nm in ("ridge","mlp"):
        for kind in (("raw","phys") if nm=="ridge" else ("phys",)):
            D=DES.copy(); 
            Z=(lambda x:phys(x)) if kind=="phys" else (lambda x:x); A=Z(XB[t]); m,sd,k=scale(A); A=(A-m)/sd*k; y=YB[t,0]; z=(y-y.mean())/y.std(); Bb=np.clip((Z(XB[b])-m)/sd,-8,8)*k
            p=Ridge(1.).fit(A,z).predict(Bb) if nm=="ridge" else np.mean([MLP((64,64),alpha=.1,max_iter=600,learning_rate_init=3e-3,batch_size=32,random_state=q).fit(A,z).predict(Bb) for q in range(5)],0)
            o[nm+kind]=p*y.std()+y.mean()
    return s,b,o
if __name__=="__main__":
    Q=np.load("dev_joint.npy",allow_pickle=True).item(); R={}
    for s,b,o in Parallel(30)(delayed(r)(s,dev[a],dev[b]) for s in range(100,106) for a,b in folds(len(dev),s)):
        for k,p in o.items(): R.setdefault((s,k),np.full(n,np.nan))[b]=p
    m=dev[KB[dev,0]]; y=YB[m,0]
    for nm,f in {"L5":lambda s:Q[s,"Large5"][:,0],"ridge raw":lambda s:R[s,"ridgeraw"],"ridge phys":lambda s:R[s,"ridgephys"],"mlp":lambda s:R[s,"mlpphys"],"L5+ridge raw":lambda s:(Q[s,"Large5"][:,0]+R[s,"ridgeraw"])/2,"L5+ridge phys":lambda s:(Q[s,"Large5"][:,0]+R[s,"ridgephys"])/2,"2 L5+ridge phys":lambda s:(2*Q[s,"Large5"][:,0]+R[s,"ridgephys"])/3,"L5+PW":lambda s:(Q[s,"Large5"][:,0]+Q[s,"PW"][:,0])/2,"L5+mlp+ridge raw":lambda s:(Q[s,"Large5"][:,0]+R[s,"mlpphys"]+R[s,"ridgeraw"])/3,"L5+mlp":lambda s:(Q[s,"Large5"][:,0]+R[s,"mlpphys"])/2}.items():
        print(f"{nm:18s}",round(np.mean([r2(y,f(s)[m]) for s in range(100,106)]),4),"MAE",round(np.mean([abs(y-f(s)[m]).mean() for s in range(100,106)]),4))
