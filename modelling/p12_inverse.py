"""Scores of the retrained inverse networks on the test rows (known values only) and the parity data of the hybrid ensemble."""
from p5_final import *
Z=np.load("platform_models.npy",allow_pickle=True).item(); print(type(Z),list(Z)[:5]); r=Z["rev"]; print(type(r),len(r)); 
L=r if isinstance(r,list) else list(r.values()); print(type(L[0]), L[0][:2] if isinstance(L[0],tuple) else list(L[0])[:6])
YF=Z["YF"]; te=np.where(sp=="Test")[0]
def run(z,q,y):
    h=(y-q["pm"])/q["ps"]
    for i in range(int(z["n_shared"][0])): h=np.maximum(h@z[f"shared{i}_W"]+z[f"shared{i}_b"],0)
    return {k:h@z[f"head_{k}_W"]+z[f"head_{k}_b"] for k in [str(x) for x in z["heads"]]}
fl={"ca_stearate_pct":"ca_stearate_missing","coating_temp_C":"coating_temp_missing","cooling_water_pct":"factory_process_missing","total_liquid_pct":"factory_process_missing","stca_mixing_time_s":"factory_process_missing"}
tab={}
for size,seed,z,q in L:
    if seed!=42: continue
    o=run(z,q,YF[te]); c={}
    for k in CH:
        ok=np.ones(len(te),bool) if k not in fl else B[fl[k]].to_numpy()[te]==0
        p=o["cont_"+k].ravel()*q["cm"][k][1]+q["cm"][k][0]; y=B[k].to_numpy(float)[te]; c[k]=p
        tab.setdefault(k,{"n":int(ok.sum())})[size]=1-((p[ok]-y[ok])**2).sum()/((y[ok]-y[ok].mean())**2).sum()
    y=B.organic_content_pct.to_numpy()[te]; p=c["resin_pct"]*(1+c["hexa_pct_of_resin"]/100); tab.setdefault("organic",{"n":len(te)})[size]=1-((p-y)**2).sum()/((y-y.mean())**2).sum()
    cls={"resin_family":B[RES].to_numpy(float).argmax(1),"sand_family":B[SAN].to_numpy(float).argmax(1),"mixing_capacity":(B.mixing_capacity_kg>475).to_numpy(int),"mixing_stages":(B.stca_mixing_stages>1.5).to_numpy(int),"source_profile":np.array([list(PROF).index(p) for p in prof])}
    for k,v in cls.items(): tab.setdefault(k,{"n":len(te)})[size]=(o[k].argmax(1)==v[te]).mean()
    tab.setdefault("has_additive",{"n":len(te)})[size]=((o["has_additive"].ravel()>0)==(B.has_additive.to_numpy()[te]>.5)).mean()
d=pd.DataFrame(tab).T; print(d.round(3)); d.to_csv("inverse_scores.csv")
P=np.load("final_v4.npy",allow_pickle=True).item()["P"]["test","Hybrid ensemble"]; f=(B.patent=="factory").to_numpy()
B.loc[te,["formulation_id"]].assign(factory=f[te],**{f"y{j}":YB[te,j] for j in range(3)},**{f"p{j}":P[te,j] for j in range(3)}).to_csv("parity_test.csv",index=False)
for j in range(3):
    for nm,mk in (("all",np.ones(n,bool)),("factory",f),("patent",~f)):
        i=te[mk[te]&KB[te,j]]; print(T[j],nm,len(i),{k:round(float(v),3) for k,v in met(YB[i,j],P[i,j]).items() if k in("r2","rmse","mae")})
print({k:int((sp==k).sum()) for k in np.unique(sp)}, [(k,int((prof==k).sum())) for k in PROF])
# ranges by source
for nm,mk in (("factory",f),("patent",~f)):
    for c in ["resin_pct","hexa_pct_of_resin","organic_content_pct","coating_temp_C","raw_sand_gfn","sand_sphericity","novolac_share",*T]:
        v=B.loc[mk,c]; 
        if c in FLAG_OF: v=v[B.loc[mk,FLAG_OF[c]]==0]
        v=v.dropna(); print(nm,c,len(v),*(round(float(x),3) for x in (v.min(),v.max(),v.median())) if len(v) else "")
print({c:int(B.loc[~f,c].sum()) for c in RES+SAN}, {c:int(B.loc[f,c].sum()) for c in RES+SAN}, {c:int((B[c]>0).sum()) for c in NEW})
print("patents contributing",B.patent[~f].nunique(), sorted(B.patent[~f].unique()))
