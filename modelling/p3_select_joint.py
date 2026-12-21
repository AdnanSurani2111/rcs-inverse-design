"""Should the property-wise model also contain the joint network (all three properties in one network)? Decided on the 340 non-test formulations only, seeds 100-105."""
from p2_export import *
dev=np.where(sp!="Test")[0]
def one(s,f,a,b):
    g=np.random.default_rng(42).permutation(a); k=max(20,len(a)*15//100); o={}
    for P in ("",): o["PW"]=ppred(propwise(np.sort(a)),XB[b])
    for z in ("Large","Wide"):
        L=[]
        for q in range(5): g=np.random.default_rng(42+q).permutation(a); L.append(fpred(forward(z,g[k:],g[:k],42+q),XB[b]))
        o[z+"1"]=L[0]; o[z+"5"]=np.mean(L,0)
    return s,b,o
if __name__=="__main__":
    J=[(s,f,dev[a],dev[b]) for s in range(100,106) for f,(a,b) in enumerate(folds(len(dev),s))]; Q={}
    for s,b,o in Parallel(30)(delayed(one)(*j) for j in J):
        for k,p in o.items(): Q.setdefault((s,k),np.full((n,3),np.nan))[b]=p
    S_=sorted({k[0] for k in Q}); 
    for s in S_:
        Q[s,"PW+L5"]=(Q[s,"PW"]+Q[s,"Large5"])/2; Q[s,"PW+W5"]=(Q[s,"PW"]+Q[s,"Wide5"])/2; Q[s,"PW+L5+W5"]=(2*Q[s,"PW"]+Q[s,"Large5"]+Q[s,"Wide5"])/4
    np.save("dev_joint.npy",Q,allow_pickle=True)
    for k in ["PW","Large1","Large5","Wide1","Wide5","PW+L5","PW+W5","PW+L5+W5"]:
        a=np.array([score(YB[dev],Q[s,k][dev],KB[dev]) for s in S_]); e=np.array([[abs(YB[dev][KB[dev][:,j],j]-Q[s,k][dev][KB[dev][:,j],j]).mean() for j in range(3)] for s in S_])
        print(f"{k:9s}",a.mean(0).round(4),a.mean().round(4),"sd",a.mean(1).std().round(3),"MAE",e.mean(0).round(4))
