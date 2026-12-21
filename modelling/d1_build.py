"""Corrected data: patent samples kept apart, errors fixed and missing descriptors added, each with its source."""
from common import *
L=pd.read_csv(DATA/"patents_150_original.csv"); L["n"]=L.formulation_id.str[4:].astype(int); L=L.set_index("n"); log=[]
rg=lambda a,b:list(range(a,b+1)); K1=.0980665
P={"US 4,157,993":rg(7,13),"US 4,418,161":rg(14,34),"US 4,529,751":rg(35,42),"US 3,962,491":rg(55,60),"US 8,586,698":rg(77,85),"US 4,196,114":rg(86,98),"US 3,944,514":[99,100],
   "US 4,460,716":rg(106,114),"US 7,951,454":rg(115,129),"US 7,919,179":rg(130,140),"US 9,890,295":rg(141,171),"JP H04-164952":rg(174,179),"US 4,089,837":rg(43,47)+[172,173],"US 4,310,045":[1,2,3],"US 4,713,294":[4,5,6]}
L["patent"]="other"
for k,v in P.items(): L.loc[[i for i in v if i in L.index],"patent"]=k
def put(rows,col,val,why):
    val=val if isinstance(val,(list,tuple)) else [val]*len(rows)
    for i,v in zip(rows,val):
        if i not in L.index: continue
        o=L.at[i,col]
        if not (o==v): log.append(dict(sample=L.at[i,"formulation_id"],patent=L.at[i,"patent"],column=col,old=o,new=v,source=why)); L.at[i,col]=v
# --- extra rows that state a full recipe and a strength but were not in the table
def add(i,like,**k):
    L.loc[i]=L.loc[like]; L.at[i,"formulation_id"]=f"ADD-{i}"
    for c,v in k.items(): L.at[i,c]=v
    log.append(dict(sample=f"ADD-{i}",patent=L.at[i,"patent"],column="row",old="not recorded",new="added",source=k and str(k)))
add(201,99,bending_strength_MPa=98*K1); add(202,99,bending_strength_MPa=83*K1)          # Examples 4, 5: 10 and 30 % novolac
add(203,58,bending_strength_MPa=57.1*K1); add(204,58,bending_strength_MPa=55.9*K1)      # Comparison examples 3, 4
# --- new descriptors (defaults describe an ordinary silica sand and an unmodified resin)
for c,v in dict(sand_sphericity=.84,novolac_share=np.nan,bisphenol_share=0.,lubricant_in_resin=0,add_bisphenol_bromide=0,add_other_bromide=0,add_silicate_silane=0,add_blowing_agent=0,test_VDG=0,raw_sand_gfn=np.nan).items(): L[c]=v
L["novolac_share"]=L.resin_family_novolac.astype(float)
base=log; log=[]   # defaults are not logged as corrections
put([7,8,11],"novolac_share",250/900,"Table 1"); put([9,10],"novolac_share",350/900,"Table 1"); put([12],"novolac_share",.35,"Table 1"); put([111],"novolac_share",.6,"Example 6"); put([201],"novolac_share",.1,"Example 4"); put([202],"novolac_share",.3,"Example 5")
for i in (201,202):
    for c,v in (("resin_family_resole",0),("resin_family_novolac_resole_blend",1)): put([i],c,v,"Examples 4, 5")
put(rg(7,10),"lubricant_in_resin",1,"Examples 2, 3"); put(rg(14,20)+[28]+rg(30,34),"lubricant_in_resin",1,"Preparation examples 1, 3; Table 1"); put(rg(35,42)+rg(106,114),"lubricant_in_resin",1,"Preparation examples"); put(rg(86,94)+[96],"lubricant_in_resin",1,"Examples 1-9, control C")
put([35,37,39,40,41,42],"bisphenol_share",1.,"Preparation examples 1, 3, 5-8"); put([36],"bisphenol_share",.5,"Preparation example 2")
put(rg(14,17)+rg(21,24)+rg(30,33),"add_bisphenol_bromide",1,"Compounds I-IV"); put(rg(18,20)+rg(25,27),"add_other_bromide",1,"Compounds V-VII"); put([106,107,108,109,110,111,113],"add_other_bromide",1,"Bromophenols, Table 1")
put([89,94],"add_silicate_silane",1,"Examples 4, 9: aminosilane A-1100"); put([89,94],"additive_pct_of_resin",.45,"Examples 4, 9: 10 parts in 2200"); put([89,94],"has_additive",1,"Examples 4, 9")
teos={141:0,142:2.4,143:0,144:2.4,145:0,146:2.4,163:0,164:2.8,165:0,166:2.4,167:0,168:2.44,169:2.4,170:2.4,171:2.4,**{i:0 for i in rg(147,150)},**{i:.99 for i in rg(151,154)},**{i:2.44 for i in rg(155,158)},**{i:4.76 for i in rg(159,162)}}
for i,v in teos.items(): put([i],"additive_pct_of_resin",float(v),"Tables 4, 8-14: tetraethyl orthosilicate"); put([i],"has_additive",int(v>0),"same"); put([i],"add_silicate_silane",int(v>0),"same")
put(rg(141,146)+[163,164,167,168,169,170,171],"test_VDG",1,"Test method 2 (VDG P-74)")
put([58,59,60],"additive_pct_of_resin",[3.,10.,10.],"Examples 13-15: blowing agent"); put([58,59,60],"add_blowing_agent",1,"Examples 13-15"); put([203,204],"additive_pct_of_resin",0.,"Comparison examples 3, 4"); put([203,204],"has_additive",0,"same")
put([55,56,57],"bending_strength_MPa",[72.5*K1,67.5*K1,52.5*K1],"Examples 10-12 give a range; the lower end had been entered, now the middle")
put([130,131,132,133,134,135,136,138,140],"additive_pct_of_resin",10.,"Tables 1, 2: aromatic amine")
# US 4,310,045 and US 4,713,294: the old table carried a column median (9.29 %) where it had no entry
put([1,2,3],"additive_pct_of_resin",1.05,"Examples 1, 2: 3.35 oz of wax on 20 lb of resin"); put([1],"lubricant_in_resin",1,"Example 1: wax mixed into the resin")
put([4],"additive_pct_of_resin",0.,"Example 1: control without additive"); put([4],"has_additive",0,"same"); put([4],"lubricant_in_resin",1,"Example 1: ethylene bis-stearamide dissolved in the resin")
put([5],"additive_pct_of_resin",3.86,"Example 2: 1.5 g of stearamide wax and 0.2 g of ammonium nitrate on 44 g of resin"); put([6],"additive_pct_of_resin",2.32,"Example 3: 0.9 g of salicylic acid and 0.12 g of copper chloride on 44 g of resin")
put([115,116,121,124],"sand_sphericity",.99,"Tables 1, 5: flame-fused sand"); put([119,120],"sand_sphericity",.97,"Table 1: electrically fused sand"); put([117,125,126],"sand_sphericity",.91,"Table 1: sintered mullite"); put([122,123],"sand_sphericity",.88,"Table 5: sintered mullite B")
put(rg(130,140)+[145,146,167,168],"sand_sphericity",.91,"sintered ceramic sand; value of sintered mullite in US 7,951,454 (assumption)")
for i,s in ((127,.99),(128,.91),(129,.97)):
    put([i],"sand_family_silica",1,"Example 8: 80 parts silica sand + 20 parts"); put([i],"sand_family_synthetic_spherical",0,"same"); put([i],"sand_sphericity",round(.8*.84+.2*s,3),"mass average of the two sands")
# --- grain fineness: most patents state the fineness of the bare sand; only US 7,919,179 measured the coated sand
raw=L.afs_fn.where(L.patent!="US 7,919,179"); 
for i in L.index[raw.notna()]: put([i],"raw_sand_gfn",float(L.at[i,"afs_fn"]),"fineness stated for the sand before coating"); put([i],"afs_fn",np.nan,"not a measurement of coated sand")
put([i for i in rg(130,138)],"raw_sand_gfn",130.,"Cerabeads 1450"); put([140],"raw_sand_gfn",65.,"Cerabeads 650")
L["organic_content_pct"]=L.resin_pct*(1+L.hexa_pct_of_resin/100)
pd.DataFrame(base+log).to_csv("data_changes.csv",index=False,encoding="utf-8-sig")
# --- parent formulation of every patent sample in the old table (same recipe key)
R=D[LIT]; key=[c for c in F if c.startswith(("resin_","sand_fam"))]+["hexa_pct_of_resin"]; O=pd.read_csv(DATA/"patents_150_original.csv")
O["additive_pct_of_resin"]=O.additive_pct_of_resin.fillna(9.29)
q=["resin_pct","hexa_pct_of_resin","additive_pct_of_resin","has_additive"]+[c for c in F if c.startswith(("resin_family","sand_family"))]
w=np.array([1/.02,1/.1,1/.2,50]+[50]*8); par=[]
for _,r in O.iterrows():
    e=(np.abs(R[q].to_numpy(float)-r[q].to_numpy(float))*w).sum(1); m=np.where(e<e.min()+.5)[0]
    if len(m)>1:   # same recipe, different stearate or temperature
        e2=abs(R.ca_stearate_pct.to_numpy()[m]-(r.ca_stearate_pct if r.ca_stearate_pct==r.ca_stearate_pct else .1))*100+abs(R.coating_temp_C.to_numpy()[m]-(r.coating_temp_C if r.coating_temp_C==r.coating_temp_C else 135))/20; m=m[[e2.argmin()]]
    par.append((R.formulation_id.to_numpy()[m[0]],e.min()))
par=dict(zip(O.formulation_id,[p[0] for p in par])); worst=max(e.min() for _ in [0]); L["parent"]=L.formulation_id.map(par)
cnt=L.parent.value_counts(); chk=R.set_index("formulation_id").literature_row_count; print("parents",len(cnt),"of 61; row counts equal:",(cnt.reindex(chk.index).fillna(0)==chk).sum()); print(pd.DataFrame({"a":cnt.reindex(chk.index),"b":chk}).query("a!=b").T.to_string())
L.loc[[201,202],"parent"]=L.at[99,"parent"]; L.loc[[203,204],"parent"]=L.at[58,"parent"]
# --- factory rows: same batches, plus the descriptors
f=D[~LIT].copy(); f["parent"]=f.formulation_id; f["patent"]="factory"
pr=pd.read_csv(DATA/"products.csv"); N=pr.groupby(["r","h","st"],as_index=False).afs.mean()
a=f[["resin_pct","hexa_pct_of_resin","stca_mixing_stages"]].to_numpy(float); d=np.array([((a[:,0]/r.r-1)/.01)**2+((a[:,1]/r.h-1)/.01)**2+100*(a[:,2]!=r.st) for r in N.itertuples()]).argmin(0)
f["raw_sand_gfn"]=N.afs.to_numpy()[d]
for c,v in dict(sand_sphericity=.84,novolac_share=1.,bisphenol_share=0.,lubricant_in_resin=0,add_bisphenol_bromide=0,add_other_bromide=0,add_silicate_silane=0,add_blowing_agent=0,test_VDG=0).items(): f[c]=v
for j,t in enumerate(T): f.loc[~KN[~LIT][:,j],t]=np.nan
L["ca_stearate_pct"]=L.ca_stearate_pct.fillna(.1); L["coating_temp_missing"]=L.coating_temp_C.isna().astype(int); L["coating_temp_C"]=L.coating_temp_C.fillna(135.); u=L[L.additive_pct_of_resin.isna()]; print("no additive stated:",u[["formulation_id","patent","has_additive","resin_pct","bending_strength_MPa","loi_pct","afs_fn"]].to_string()); L["additive_pct_of_resin"]=L.additive_pct_of_resin.fillna(9.29)
A=pd.concat([f,L.reset_index(drop=True)],ignore_index=True); A["raw_sand_gfn_missing"]=A.raw_sand_gfn.isna().astype(int); A["raw_sand_gfn"]=A.raw_sand_gfn.fillna(58.)
NEW=["sand_sphericity","novolac_share","bisphenol_share","lubricant_in_resin","add_bisphenol_bromide","add_other_bromide","add_silicate_silane","add_blowing_agent","test_VDG","raw_sand_gfn","raw_sand_gfn_missing"]
A["split"]=A.parent.map(dict(zip(D.formulation_id,SPLIT)))
keep=A[T].notna().any(axis=1); print("rows",len(A),"with at least one known property",keep.sum()); A=A[keep]
g=A.groupby([A[c].round(4) for c in F+NEW],sort=False,dropna=False).ngroup()
B=A.groupby(g.to_numpy()).agg({**{c:"first" for c in ["formulation_id","parent","patent","split"]+F+NEW},**{t:"mean" for t in T}}); B["n_samples"]=A.groupby(g.to_numpy()).size()
A.to_csv("samples_v2.csv",index=False); B.to_csv("formulations_v2.csv",index=False)
print("formulations v2",len(B),"factory",(B.patent=="factory").sum(),"patent",(B.patent!="factory").sum(),"known",B[T].notna().sum().to_dict()); print(B.split.value_counts().to_dict()); print(len(base+log),"logged changes")
