from models import *; import models, itertools; from joblib import Parallel,delayed
B=pd.read_csv("formulations_v2.csv"); NEW=["sand_sphericity","novolac_share","bisphenol_share","lubricant_in_resin","add_bisphenol_bromide","add_other_bromide","add_silicate_silane","add_blowing_agent","test_VDG","raw_sand_gfn","raw_sand_gfn_missing"]
dev=B[B.split!="Test"].reset_index(drop=True); x=dev[F+NEW].to_numpy(float); y=dev[T].to_numpy(float); k=~np.isnan(y); n=len(dev); R=5
names=[(a,b) for a in("ridge","svr3","svr10","svr30","knn","rf","et","gb","gpm0","gpm1","gpm","gpm_lin","gpm1_lin","mlp.1","mlp.3") for b in("raw","phys")]
def job(s,f,j,nm):
    a,b=folds(n,s)[f]; a=a[k[a,j]]; return s,j,nm,b,base(*nm,x[a],y[a,j],x[b])
if __name__=="__main__":
    Q={}
    for s,j,nm,b,p in Parallel(30)(delayed(job)(s,f,j,nm) for s in range(R) for f in range(5) for j in range(3) for nm in names): Q.setdefault((nm,s),np.full((n,3),np.nan))[b,j]=p
    for j in range(3):
        u=k[:,j]; r=lambda L:np.mean([r2(y[u,j],np.mean([Q[q,s][u,j] for q in L],0)) for s in range(R)])
        S1=sorted([(r([q]),q) for q in names],reverse=True); print("\n",T[j],"n",u.sum()); print("  best singles",[(round(a,4),"/".join(q)) for a,q in S1[:6]],"| others",{q[0]:round(a,3) for a,q in S1 if q[1]=="raw" and q[0] in("ridge","svr10","knn","rf","gb")})
        top=[q for a,q in S1 if q[0] not in("rf","et","gb","knn")][:9]
        for a,c in sorted([(r(c),c) for m in(2,3) for c in itertools.combinations(top,m)],reverse=True)[:4]: print("  blend",round(a,4),["/".join(q) for q in c])
