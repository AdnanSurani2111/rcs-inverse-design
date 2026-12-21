"""Network training on the corrected data (forward and inverse networks, NumPy weights), imported by the later steps.
Run on its own it writes backend/models_v4 for the earlier property-wise design; p8_platform.py writes the models of the hybrid ensemble.
Roles: Train = fit; Validation = early stopping of the networks, fit for the property-wise model; Calibration = intervals only; Test = scores only."""
import sys, json, shutil, warnings; warnings.filterwarnings("ignore")
from common import *; import torch
from joblib import Parallel,delayed
from models import S,GP,C,W,Matern,DotProduct,Ridge,MLP
NEW=["sand_sphericity","novolac_share","bisphenol_share","lubricant_in_resin","add_bisphenol_bromide","add_other_bromide","add_silicate_silane","add_blowing_agent","test_VDG","raw_sand_gfn","raw_sand_gfn_missing"]
FF=F+NEW; OUT=BACKEND/"models_v4"; OLD=DATA
B=pd.read_csv("formulations_v2.csv"); B["formulation_id"]=[f"F_{i+1:04d}" for i in range(len(B))]
XB=B[FF].to_numpy(float); YB=B[T].to_numpy(float); KB=~np.isnan(YB); sp=B.split.to_numpy(); n=len(B)
SIZES={"Basic":(32,),"Large":(64,64),"Wide":(128,)}; FLAGS=["ca_stearate_missing","coating_temp_missing","factory_process_missing"]
CONT=["resin_pct","hexa_pct_of_resin","organic_content_pct","additive_pct_of_resin","ca_stearate_pct","coating_temp_C","mixing_capacity_kg","cooling_water_pct","total_liquid_pct","stca_mixing_time_s","sand_sphericity","novolac_share","bisphenol_share","raw_sand_gfn"]
FLAG_OF={"ca_stearate_pct":FLAGS[0],"coating_temp_C":FLAGS[1],**{c:FLAGS[2] for c in ("mixing_capacity_kg","cooling_water_pct","total_liquid_pct","stca_mixing_time_s","stca_mixing_stages")},"raw_sand_gfn":"raw_sand_gfn_missing"}
PROF={"Factory":(1,1,0),"Literature_A":(0,0,1),"Literature_B":(1,0,1),"Literature_C":(0,1,1)}
prof=np.array([next(k for k,v in PROF.items() if v==tuple(r)) for r in B[FLAGS].to_numpy(int)])
ci=[FF.index(c) for c in CONT]
def scalers(a):
    m,s,cnt=[],[],{}
    for c in CONT:
        v=XB[a][:,FF.index(c)]; 
        if c in FLAG_OF: v=v[XB[a][:,FF.index(FLAG_OF[c])]==0]
        m.append(v.mean()); s.append(v.std() if v.std()>1e-9 else 1.); cnt[c]=len(v)
    return np.array(m),np.array(s),np.nanmean(YB[a],0),np.nanstd(YB[a],0),cnt
def tr(x,m,s): x=x.copy(); x[:,ci]=np.clip((x[:,ci]-m)/s,-8,8); return x
def forward(size,a,v,seed):
    torch.set_num_threads(1); torch.manual_seed(seed); m,s,my,sy,cnt=scalers(a)
    f=lambda i:torch.tensor(tr(XB[i],m,s),dtype=torch.float32); h=lambda i:(torch.tensor(np.nan_to_num((YB[i]-my)/sy),dtype=torch.float32),torch.tensor(KB[i],dtype=torch.float32))
    L=[]; d=len(FF)
    for u in SIZES[size]: L+=[torch.nn.Linear(d,u),torch.nn.ReLU()]; d=u
    net=torch.nn.Sequential(*L,torch.nn.Linear(d,3))
    for q in net:
        if hasattr(q,"weight"): torch.nn.init.xavier_uniform_(q.weight); torch.nn.init.zeros_(q.bias)
    op=torch.optim.Adam(net.parameters(),1e-3); xt,(yt,kt)=f(a),h(a); xv,(yv,kv)=f(v),h(v); ls=lambda o,y,k:((o-y)**2*k).sum()/k.sum(); ab=lambda o,y,k:float((abs(o-y)*k).sum()/k.sum())
    best,bs,w,H=1e9,None,0,[]
    for e in range(600):
        for b in torch.randperm(len(a)).split(16): op.zero_grad(); ls(net(xt[b]),yt[b],kt[b]).backward(); op.step()
        with torch.no_grad(): ot,ov=net(xt),net(xv); vl=float(ls(ov,yv,kv)); H.append((e+1,float(ls(ot,yt,kt)),ab(ot,yt,kt),vl,ab(ov,yv,kv)))
        if vl<best-1e-5: best,w,be=vl,0,e+1; bs=[p.detach().double().numpy().copy() for p in net.parameters()]
        else:
            w+=1
            if w>=60: break
    return dict(W=[x.T for x in bs[0::2]],b=bs[1::2],m=m,s=s,my=my,sy=sy,cnt=cnt,hist=H,best=best,best_epoch=be)
def fpred(q,x):
    h=tr(x,q["m"],q["s"])
    for i,(w,b) in enumerate(zip(q["W"],q["b"])): h=h@w+b; h=np.maximum(h,0) if i<len(q["W"])-1 else h
    return h*q["sy"]+q["my"]
# ---- property-wise model, exactly the locked design of d3_final.py, stored as plain arrays
def phys(x): r,a=x[:,0],x[:,3]; return np.column_stack([np.delete(x,3,1),np.log(r),a*r/100,np.log1p(a)])
def scale(Z): 
    k=Z.std(0)<1e-9; return Z.mean(0),np.where(k,1.,Z.std(0)),np.where(k,0.,1.)
DES={0:[("ridge","raw"),("mlp","phys")],1:[("gp25lin","phys"),("gp15lin","phys"),("gp15","phys")],2:[("gp25lin","raw")]}
def propwise(a,seed=0):
    parts=[]
    for j in range(3):
        t=a[KB[a,j]]; y=YB[t,j]; my,sy=y.mean(),y.std(); z=(y-my)/sy
        for nm,kind in DES[j]:
            Z=phys(XB[t]) if kind=="phys" else XB[t]; m,s,k=scale(Z); A=(Z-m)/s*k; P=dict(j=j,name=nm,kind=kind,m=m,s=s,k=k,my=my,sy=sy,w=1/len(DES[j]))
            if nm=="ridge": f=Ridge(1.).fit(A,z); P.update(coef=f.coef_,icpt=f.intercept_)
            elif nm=="mlp":
                g=[MLP((64,64),alpha=.1,max_iter=600,learning_rate_init=3e-3,batch_size=32,random_state=seed+q).fit(A,z) for q in range(5)]; P.update(nets=[(h.coefs_,h.intercepts_) for h in g])
            else:
                nu=2.5 if "25" in nm else 1.5; ker=C(1.,(1e-2,1e2))*Matern(5.,(.3,100 if nu==2.5 else 300),nu=nu)+W(.02,(1e-4,1.))
                if "lin" in nm: ker=ker+C(.1,(1e-4,1e2))*DotProduct(1.,(1e-2,1e2))
                f=GP(ker,alpha=1e-8,n_restarts_optimizer=1,random_state=seed).fit(A,z); q=f.kernel_.get_params()
                kk=f.kernel_; mat=kk.k1.k1 if "lin" in nm else kk.k1; noise=kk.k1.k2 if "lin" in nm else kk.k2
                P.update(X=A,alpha=f.alpha_,L=f.L_,nu=nu,c=mat.k1.constant_value,ell=mat.k2.length_scale,noise=noise.noise_level,clin=kk.k2.k1.constant_value if "lin" in nm else 0.,s0=kk.k2.k2.sigma_0 if "lin" in nm else 0.)
            parts.append(P)
    return parts
def kern(P,B_,A): 
    d=np.sqrt(np.maximum(((B_[:,None]-A[None])**2).sum(-1),0))*np.sqrt(3 if P["nu"]==1.5 else 5)/P["ell"]
    return P["c"]*((1+d) if P["nu"]==1.5 else (1+d+d*d/3))*np.exp(-d)+P["clin"]*(P["s0"]**2+B_@A.T)
def ppred(parts,x,std=False):
    from scipy.linalg import solve_triangular
    out=np.zeros((len(x),3)); mem={0:[],1:[],2:[]}
    for P in parts:
        Z=phys(x) if P["kind"]=="phys" else x; A=np.clip((Z-P["m"])/P["s"],-8,8)*P["k"]
        if P["name"]=="ridge": v=A@P["coef"]+P["icpt"]
        elif P["name"]=="mlp":
            v=0
            for c,i in P["nets"]: v=v+((np.maximum(np.maximum(A@c[0]+i[0],0)@c[1]+i[1],0)@c[2]+i[2]).ravel())/5
        else: v=kern(P,A,P["X"])@P["alpha"]
        out[:,P["j"]]+=P["w"]*(v*P["sy"]+P["my"])
    return out
# ---- inverse networks
CH=["resin_pct","hexa_pct_of_resin","additive_pct_of_resin","ca_stearate_pct","coating_temp_C","cooling_water_pct","total_liquid_pct","stca_mixing_time_s"]
RES=[c for c in F if c.startswith("resin_family_")]; SAN=[c for c in F if c.startswith("sand_family_")]
def reverse(size,a,v,seed,YF):
    torch.set_num_threads(1); torch.manual_seed(seed); pm,ps=YF[a].mean(0),YF[a].std(0); cm={c:(B[c].to_numpy(float)[a].mean(),max(B[c].to_numpy(float)[a].std(),1e-9)) for c in CH}
    sh=[]; d=3
    for u in SIZES[size]: sh+=[torch.nn.Linear(d,u),torch.nn.ReLU()]; d=u
    sh=torch.nn.Sequential(*sh); H={"has_additive":1,"resin_family":4,"sand_family":4,"mixing_capacity":2,"mixing_stages":2,"source_profile":4}
    hd=torch.nn.ModuleDict({**{"cont_"+c:torch.nn.Linear(d,1) for c in CH},**{k:torch.nn.Linear(d,u) for k,u in H.items()}})
    tx=lambda i:torch.tensor((YF[i]-pm)/ps,dtype=torch.float32)
    cls={"resin_family":B[RES].to_numpy(float).argmax(1),"sand_family":B[SAN].to_numpy(float).argmax(1),"mixing_capacity":(B.mixing_capacity_kg>475).to_numpy(int),"mixing_stages":(B.stca_mixing_stages>1.5).to_numpy(int),"source_profile":np.array([list(PROF).index(p) for p in prof])}
    yc=torch.tensor(np.column_stack([(B[c]-cm[c][0])/cm[c][1] for c in CH]),dtype=torch.float32); ha=torch.tensor(B.has_additive.to_numpy(float),dtype=torch.float32); cl={k:torch.tensor(np.asarray(q,np.int64)) for k,q in cls.items()}
    nll=torch.nn.functional
    def loss(i):
        h=sh(tx(i)); i=torch.as_tensor(i); l=sum(((hd["cont_"+c](h).ravel()-yc[i,q])**2).mean() for q,c in enumerate(CH))/len(CH)*4
        l=l+nll.binary_cross_entropy_with_logits(hd["has_additive"](h).ravel(),ha[i]); return l+sum(nll.cross_entropy(hd[k](h),cl[k][i]) for k in cls)
    ps_=list(sh.parameters())+list(hd.parameters()); op=torch.optim.Adam(ps_,1e-3); best,w=1e9,0; g=np.random.default_rng(seed)
    for e in range(600):
        q=g.permutation(a)
        for i in range(0,len(q),16): op.zero_grad(); loss(q[i:i+16]).backward(); op.step()
        with torch.no_grad(): vl=float(loss(v))
        if vl<best-1e-5: best,w=vl,0; sd=({k:x.clone() for k,x in sh.state_dict().items()},{k:x.clone() for k,x in hd.state_dict().items()})
        else:
            w+=1
            if w>=60: break
    z={"n_shared":np.array([len(SIZES[size])]),"heads":np.array(list(hd.keys()))}
    for i in range(len(SIZES[size])): z[f"shared{i}_W"]=sd[0][f"{2*i}.weight"].numpy().T; z[f"shared{i}_b"]=sd[0][f"{2*i}.bias"].numpy(); z[f"shared{i}_act"]=np.array(["relu"])
    for k in hd: z[f"head_{k}_W"]=sd[1][f"{k}.weight"].numpy().T; z[f"head_{k}_b"]=sd[1][f"{k}.bias"].numpy(); z[f"head_{k}_act"]=np.array(["linear" if k.startswith("cont_") else "sigmoid" if k=="has_additive" else "softmax"])
    return size,seed,z,dict(pm=pm,ps=ps,cm=cm)
def met(y,p):
    e=p-y; return dict(n_samples=len(y),r2=1-(e**2).sum()/((y-y.mean())**2).sum() if len(y)>2 else np.nan,rmse=np.sqrt((e**2).mean()) if len(y) else np.nan,mae=abs(e).mean() if len(y) else np.nan,mbe=e.mean() if len(y) else np.nan)
LAB={"bending_strength_MPa":("Bending Strength (MPa)","MPa"),"loi_pct":("LOI (%)","%"),"afs_fn":("AFS FN","AFS FN")}
def tables(d,name,P,hist):
    q=d/"Tables"; q.mkdir(parents=True,exist_ok=True); R,G=[],[]
    for s in ("Train","Validation","Test"):
        i=np.where(sp==s)[0]; t=B.loc[i,["formulation_id","split"]].copy(); t["source_provenance"]=np.where(prof[i]=="Factory","factory","literature"); t["data_profile"]=prof[i]
        for j,c in enumerate(T): t["actual_"+c]=YB[i,j]; t["predicted_"+c]=P[i,j]; t["error_"+c]=P[i,j]-YB[i,j]
        t.to_csv(q/f"{s.lower()}_predictions.csv",index=False)
        for j,c in enumerate(T):
            for src,mk in (("ALL",KB[i,j]),("Factory",KB[i,j]&(prof[i]=="Factory")),("Literature",KB[i,j]&(prof[i]!="Factory"))):
                if mk.sum(): m=met(YB[i][mk,j],P[i][mk,j]); R.append(dict(architecture=name,split=s.lower(),source=src,target=c,target_label=LAB[c][0],unit=LAB[c][1],**m))
            for g in PROF:
                mk=KB[i,j]&(prof[i]==g)
                if mk.sum(): G.append(dict(architecture=name,split=s.lower(),source=g,target=c,target_label=LAB[c][0],unit=LAB[c][1],**met(YB[i][mk,j],P[i][mk,j])))
    pd.DataFrame(R).to_csv(q/"model_performance.csv",index=False); pd.DataFrame(G).to_csv(q/"metrics_by_profile.csv",index=False)
    pd.DataFrame(hist,columns=["epoch","loss","mae","val_loss","val_mae"]).to_csv(q/"training_history.csv",index=False)
def js(p,o): p.write_text(json.dumps(o,indent=1,default=lambda v:v.tolist() if hasattr(v,"tolist") else str(v)),encoding="utf-8")
def prep(m,s,my,sy,cnt): return {"preprocessing_policy":"OBSERVED_TRAIN_SCALING_PRESERVE_STORED_VALUES_AND_FLAGS","observed_train_n_by_continuous_feature":cnt,"missing_flag_by_feature":FLAG_OF,"input_features":FF,"continuous_inputs":CONT,"targets":T,"input_scaler":{"mean":m,"scale":s,"features":CONT},"target_scaler":{"mean":my,"scale":sy,"features":T},"clip_standardized_inputs":8.0}
if __name__=="__main__":
    a,v,c,te=[np.where(sp==k)[0] for k in ("Train","Validation","Calibration","Test")]; OUT.mkdir(exist_ok=True); g=lambda h:(h,YB)
    pw=propwise(np.sort(np.r_[a,v])); Pp=ppred(pw,XB)
    ref=np.load("final_v2.npy",allow_pickle=True).item()["test","Proposed"]; print("export equals the locked model on the test rows, largest difference:",np.nanmax(abs(Pp[te]-ref[te])))
    nets={k:forward(k,a,v,42) for k in SIZES}; YF=np.where(KB,YB,Pp)   # property requests for the inverse networks: unknown values come from the property-wise model
    split={"split_counts":{k:int((sp==k).sum()) for k in ("Train","Validation","Calibration","Test")},"input_features_order":FF,"targets_order":T,"note":"Corrected dataset of 2026-12-17: 318 factory and 73 patent formulations; unknown property values are left empty."}; js(OUT/"split_meta.json",split)
    R=B.assign(source_factory=(prof=="Factory").astype(int),source_literature=(prof!="Factory").astype(int),source_provenance=np.where(prof=="Factory","factory","literature"),replicate_count=B.n_samples,factory_row_count=(prof=="Factory").astype(int),literature_row_count=np.where(prof=="Factory",0,B.n_samples))
    R[["formulation_id","source_factory","source_literature","source_provenance","replicate_count","factory_row_count","literature_row_count","split",*FF,*T]].to_csv(OUT/"reference_391_formulations.csv",index=False)
    B.loc[a,["formulation_id",*FF,*T]].to_csv(OUT/"train_only.csv",index=False)
    rev=Parallel(15)(delayed(reverse)(z,a,v,s,YF) for z in SIZES for s in (42,52,62,72,82))
    fills={**{k:float(B.loc[B[FLAG_OF[k]]==1,k].iloc[0]) for k in ("ca_stearate_pct","coating_temp_C","mixing_capacity_kg","cooling_water_pct","total_liquid_pct","stca_mixing_time_s","stca_mixing_stages")}}; print("fills",fills)
    def wrev(d,size):
        for z,s,w,q in rev:
            if z!=size: continue
            np.savez(d/f"reverse_seed_{s}.npz",**w); js(d/f"reverse_preprocessor_seed_{s}.json",{"property_inputs":T,"forward_feature_order":FF,"independent_continuous_outputs":CH,"resin_categories":RES,"sand_categories":SAN,"capacity_values":[450.,500.],"stage_values":[1,2],"seed":s,"valid_source_profiles":PROF,"filled_source_encodings":fills,"property_input_scaler":{"mean":q["pm"],"scale":q["ps"],"features":T},"continuous_output_scalers":{k:{"mean":[x[0]],"scale":[x[1]],"features":[k]} for k,x in q["cm"].items()}})
    for k,q in nets.items():
        d=OUT/k; d.mkdir(exist_ok=True); z={"n_layers":np.array([len(q["W"])])}
        for i,(w,b) in enumerate(zip(q["W"],q["b"])): z[f"W{i}"],z[f"b{i}"],z[f"act{i}"]=w,b,np.array(["relu" if i<len(q["W"])-1 else "linear"])
        np.savez(d/"forward_weights.npz",**z); js(d/"forward_preprocessor.json",prep(q["m"],q["s"],q["my"],q["sy"],q["cnt"]))
        js(d/"forward_model_config.json",{"model_name":f"{k} DNN","architecture":{"input_dimension":34,"hidden_layers":list(SIZES[k]),"hidden_activation":"relu","output_dimension":3,"output_activation":"linear","total_parameters":int(sum(w.size+b.size for w,b in zip(q["W"],q["b"])))},"training":{"optimizer":"Adam","learning_rate":.001,"loss":"mean squared error over known property values","batch_size":16,"maximum_epochs":600,"epochs_completed":len(q["hist"]),"best_epoch":q["best_epoch"],"early_stopping_patience":60,"best_validation_loss":q["best"],"random_seed":42}})
        wrev(d,k); tables(d,k,fpred(q,XB),q["hist"])
    d=OUT/"PropertyWise"; d.mkdir(exist_ok=True); m,s,my,sy,cnt=scalers(a); z={}; spec=[]
    for i,P in enumerate(pw):
        spec.append({k:P[k] for k in ("j","name","kind","my","sy","w") if k in P}|{k:float(P[k]) for k in ("icpt","nu","c","ell","noise","clin","s0") if k in P})
        for k in ("m","s","k","coef","X","alpha"): 
            if k in P: z[f"p{i}_{k}"]=np.asarray(P[k])
        if "nets" in P:
            for u,(co,ic) in enumerate(P["nets"]):
                for l in range(3): z[f"p{i}_n{u}_W{l}"]=co[l]; z[f"p{i}_n{u}_b{l}"]=ic[l]
    np.savez(d/"property_wise_weights.npz",**z); js(d/"property_wise_parts.json",spec); js(d/"forward_preprocessor.json",prep(m,s,my,sy,cnt))
    js(d/"forward_model_config.json",{"model_name":"Property-Wise Model","architecture":{"input_dimension":34,"hidden_layers":None,"parts":{"bending_strength_MPa":"mean of ridge regression and five networks (64-64)","loi_pct":"mean of three Gaussian processes","afs_fn":"one Gaussian process with a linear trend"}},"training":{"rows":"Train and Validation, only formulations whose property is known"}})
    wrev(d,"Large"); tables(d,"PropertyWise",Pp,[])
    cv=pd.read_csv("cv_table.csv"); cv.to_csv(OUT/"cross_validation.csv",index=False)
    np.save("platform_models.npy",dict(nets=nets,pw=pw,P={**{k:fpred(q,XB) for k,q in nets.items()},"PropertyWise":Pp},rev=rev,YF=YF),allow_pickle=True)
    for k in [*SIZES,"PropertyWise"]:
        t=pd.read_csv(OUT/k/"Tables/model_performance.csv"); print(k,t[(t.split=="test")&(t.source=="ALL")][["target","n_samples","r2","rmse","mae"]].round(3).to_string(index=False,header=False))
