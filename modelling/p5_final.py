"""Final scores of the locked hybrid ensemble next to all other models: fixed test rows, 10 x 5-fold CV, near-identical samples together (par), whole sources held out (src)."""
from p2_export import *
def ridge(a):
    t=a[KB[a,0]]; m,s,k=scale(XB[t]); y=YB[t,0]; f=Ridge(1.).fit((XB[t]-m)/s*k,(y-y.mean())/y.std()); return dict(m=m,s=s,k=k,coef=f.coef_*y.std(),icpt=f.intercept_*y.std()+y.mean())
def rpred(R,x): return np.clip((x-R["m"])/R["s"],-8,8)*R["k"]@R["coef"]+R["icpt"]
def hybrid(L,R,x): p=np.mean([fpred(q,x) for q in L],0); p[:,0]=(p[:,0]+rpred(R,x))/2; return p
def members(a,groups=None):
    k=max(20,len(a)*15//100); L=[]
    for q in range(5): g=np.random.default_rng(42+q).permutation(a); L.append(forward("Large",g[k:],g[:k],42+q))
    return L
def job(tag,a,b):
    L=members(a); o={"Hybrid ensemble":hybrid(L,ridge(a),XB[b]),"Large network":fpred(L[0],XB[b]),"Five networks":np.mean([fpred(q,XB[b]) for q in L],0)}
    for z in ("Basic","Wide"): g=np.random.default_rng(42).permutation(a); k=max(20,len(a)*15//100); o[z+" network"]=fpred(forward(z,g[k:],g[:k],42),XB[b])
    return tag,b,o
def gfolds(gr,s,k):
    u=np.unique(gr); pm=np.random.default_rng(s).permutation(len(u)); return [(np.where(~np.isin(gr,u[pm[f::k]]))[0],np.where(np.isin(gr,u[pm[f::k]]))[0]) for f in range(k)]
if __name__=="__main__":
    P=np.load("final_v2.npy",allow_pickle=True).item(); P={(t,"Property-wise" if m=="Proposed" else m):v for (t,m),v in P.items() if not m.startswith("OLD")}
    par=B.parent.to_numpy(); pr=np.load("groups.npy"); row=dict(zip(D.formulation_id,range(379))); src=np.array([B.patent[i] if B.patent[i]!="factory" else str(pr[row[par[i]]]) for i in range(n)]).astype(str)
    J=[(f"cv{s}",a,b) for s in range(10) for a,b in folds(n,s)]+[(f"par{s}",a,b) for s in range(5) for a,b in gfolds(par,s,5)]
    J+=[(f"src{s}",a,b) for s in range(5) for a,b in gfolds(np.array([B.patent[i] if B.patent[i]!="factory" else pr[row[par[i]]] for i in range(n)]),s,10)]
    for t,b,o in Parallel(30)(delayed(job)(*j) for j in J):
        for k,p in o.items(): P.setdefault((t,k),np.full((n,3),np.nan))[b]=p
    a,v,te=[np.where(sp==k)[0] for k in ("Train","Validation","Test")]; nets={k:[forward(k,a,v,42+q) for q in range(5)] for k in SIZES}; R=ridge(np.sort(np.r_[a,v]))
    for k in SIZES: P["test",k+" network"]=fpred(nets[k][0],XB)
    P["test","Hybrid ensemble"]=hybrid(nets["Large"],R,XB); P["test","Five networks"]=np.mean([fpred(q,XB) for q in nets["Large"]],0)
    np.save("final_v4.npy",dict(P=P,nets=nets,ridge=R),allow_pickle=True)
