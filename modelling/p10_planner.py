"""Planner study of the web platform with the hybrid ensemble: intervals (4.1), next batch (4.3), simulated closed loop (4.4), feedback dry run (4.5).
Writes backend/module4_results in the layout that the planner pages read."""
from p5_final import *
import shutil, math
from datetime import datetime
from scipy.stats import norm, spearmanr
M4=BACKEND/"module4_results"; sys.path.insert(0,str(BACKEND))
Z=np.load("final_v4.npy",allow_pickle=True).item(); NETS,RG=Z["nets"],Z["ridge"]; a,v,c,te=[np.where(sp==k)[0] for k in ("Train","Validation","Calibration","Test")]
MOD=["Hybrid","Large","Wide","Basic"]; NAME={"Hybrid":"Hybrid Ensemble","Large":"Large DNN","Wide":"Wide DNN","Basic":"Basic DNN"}; LV=[.95,.9,.8,.6827]; PL="Hybrid"
SD=np.nanstd(YB[a],0); ids=B.formulation_id.to_numpy(); prov=np.where(prof=="Factory","factory","literature"); REQ=dict(zip(T,(6.5,3.0,60.0))); TOL=np.array([.3,.15,3.]); now=lambda:datetime.now().isoformat(timespec="seconds")
def mem(m,x,nets=None,ridge_=None):   # member predictions, (members, rows, 3)
    Q=np.stack([fpred(q,x) for q in (nets or NETS["Large" if m=="Hybrid" else m])])
    if m=="Hybrid": Q[:,:,0]=(Q[:,:,0]+rpred(ridge_ or RG,x)[None])/2
    return Q
def q_(s,l): s=np.sort(s); k=min(len(s),math.ceil((len(s)+1)*l)); return float(s[k-1])
def conformal(P,y,known,levels=LV):
    mu,sg=P.mean(0),P.std(0,ddof=1); beta=np.array([.1*np.median(sg[known[:,j],j]) for j in range(3)])
    return dict(beta=beta,q={l:np.array([q_(abs(y[known[:,j],j]-mu[known[:,j],j])/(sg[known[:,j],j]+beta[j]),l) for j in range(3)]) for l in levels})
def js(p,o): p.parent.mkdir(parents=True,exist_ok=True); p.write_text(json.dumps(o,indent=1,default=lambda v:v.tolist() if hasattr(v,"tolist") else str(v)),encoding="utf-8")
def csv(p,d): p.parent.mkdir(parents=True,exist_ok=True); pd.DataFrame(d).to_csv(p,index=False)
def txt(p,s): p.parent.mkdir(parents=True,exist_ok=True); p.write_text(s,encoding="utf-8")
def mt(y,p): e=p-y; return dict(n=len(y),r2=1-(e**2).sum()/((y-y.mean())**2).sum(),rmse=np.sqrt((e**2).mean()),mae=abs(e).mean())
def uncertainty():
    allm,reg=[],{"models":{}}; CF={}
    for m in MOD:
        d=M4/"4.1_Uncertainty"/m; Pc,Pt=mem(m,XB[c]),mem(m,XB[te]); cf=conformal(Pc,YB[c],KB[c]); CF[m]=cf; mu,sg=Pt.mean(0),Pt.std(0,ddof=1); w=sg+cf["beta"]; scal=cf["q"][.6827]*w; y,k=YB[te],KB[te]
        single=mem(m,XB)[0] if m!="Hybrid" else Z["P"]["test","Hybrid ensemble"]; res=[np.sort(abs(YB[c][KB[c,j],j]-single[c][KB[c,j],j])) for j in range(3)]
        R1=[dict(model=f"{m}_m{i}",target=t,**mt(y[k[:,j],j],Pt[i][k[:,j],j]),member=f"{m}_m{i}") for i in range(5) for j,t in enumerate(T)]
        R2=[dict(model=n_,split=s,target=t,**mt(YB[i][KB[i,j],j],p[KB[i,j],j])) for n_,f in ((f"{NAME[m]}, mean of 5 networks",lambda i:mem(m,XB[i]).mean(0)),(f"{NAME[m]} of the inverse design module",lambda i:single[i])) for s,i in (("Train",a),("Validation",v),("Test",te)) for p in (f(i),) for j,t in enumerate(T)]
        if m=="Hybrid": R2=[r for r in R2 if "mean of 5" in r["model"]]
        R3,R4=[],[]
        for meth in ("Ensemble + normalised conformal (SELECTED)","Ensemble raw Gaussian (uncalibrated)","Module 2 single model + constant conformal"):
            for l in LV:
                for j,t in enumerate(T):
                    h=cf["q"][l][j]*w[:,j] if "SELECTED" in meth else norm.ppf(.5+l/2)*sg[:,j] if "raw" in meth else np.full(len(te),q_(res[j],l)); cen=mu[:,j] if "Module 2" not in meth else single[te][:,j]; q=k[:,j]
                    R3.append(dict(method=meth,nominal_coverage=l,target=t,test_coverage=(abs(y[q,j]-cen[q])<=h[q]).mean(),mean_width=2*h[q].mean(),median_width=2*np.median(h[q]),width_min=2*h[q].min(),width_max=2*h[q].max(),spearman_sigma_vs_abs_error=spearmanr(h[q],abs(y[q,j]-mu[q,j]))[0] if "Module 2" not in meth else np.nan))
        for j,t in enumerate(T): q=k[:,j]; R4.append(dict(method="Ensemble calibrated sigma",target=t,test_gaussian_nll=-norm.logpdf(y[q,j],mu[q,j],scal[q,j]).mean()))
        R5={"formulation_id":ids[te],"source_provenance":prov[te]}
        for j,t in enumerate(T):
            h=cf["q"][.9][j]*w[:,j]; R5.update({f"{t}_actual":y[:,j],f"{t}_pred_mean":mu[:,j],f"{t}_ensemble_std":sg[:,j],f"{t}_calibrated_sigma":scal[:,j],f"{t}_pi90_low":mu[:,j]-h,f"{t}_pi90_high":mu[:,j]+h,f"{t}_inside_pi90":abs(y[:,j]-mu[:,j])<=h})
        for nm,r in (("01_member_test_metrics",R1),("02_point_prediction_metrics",R2),("03_uncertainty_method_comparison",R3),("04_test_nll",R4),("05_test_predictions_with_intervals",R5)): csv(d/f"Tables/{nm}.csv",r)
        (d/"Graphs").mkdir(exist_ok=True); r3=pd.DataFrame(R3); r1=pd.DataFrame(R1); row={"model":m,"version":f"{m}_v0"}; s=f"PREDICTION UNCERTAINTY OF THE {NAME[m].upper()}\nFive networks with seeds 42 to 46; Train fit, Validation early stopping, Calibration intervals, Test evaluation only.\nTrain/Validation/Calibration/Test = {len(a)}/{len(v)}/{len(c)}/{len(te)} formulations; only known property values are scored.\n\n"
        for j,t in enumerate(T):
            sel=r3[(r3.target==t)&(r3.nominal_coverage==.9)].set_index("method"); A,C_=sel.loc["Ensemble + normalised conformal (SELECTED)"],sel.loc["Module 2 single model + constant conformal"]; q=k[:,j]; g=r1[r1.target==t].r2; rr=mt(y[q,j],mu[q,j])["r2"]
            row.update({f"test_r2_{t}":rr,f"single_seed_r2_min_{t}":g.min(),f"single_seed_r2_max_{t}":g.max(),f"cov90_{t}":A.test_coverage,f"median_width90_{t}":A.median_width,f"module2_constant_cov90_{t}":C_.test_coverage,f"module2_constant_width90_{t}":C_.median_width}); s+=f"{t}: test R2 {rr:.3f} (single networks {g.min():.3f} to {g.max():.3f}); 90% interval covers {100*A.test_coverage:.0f}% of the test values, median width {A.median_width:.3f}\n"
        allm.append(row); txt(d/"run_summary.txt",s); cfj={"beta":cf["beta"],"n_calibration":int(len(c)),"quantiles":{f"{l:.4f}":cf["q"][l] for l in LV}}
        js(d/"run_config.json",{"part":"4.1_Uncertainty","created_at":now(),"model":m,"ensemble":{"architecture":list(SIZES["Large" if m=="Hybrid" else m]),"members":5,"seeds_base":42,"epochs":[q["best_epoch"] for q in NETS["Large" if m=="Hybrid" else m]],"best_val_loss":[q["best"] for q in NETS["Large" if m=="Hybrid" else m]],"training":{"learning_rate":.001,"batch_size":16,"max_epochs":600,"patience":60,"min_delta":1e-5}},"conformal":cfj,"data_roles":{"Train":"fit","Validation":"early stopping","Calibration":"conformal quantiles only","Test":"evaluation only"}})
        reg["models"][m]={"current":f"{m}_v0","versions":[{"version":f"{m}_v0","model":m,"created_at":now(),"n_train_rows":int(len(a)),"conformal":cfj,"test_r2":{t:row[f"test_r2_{t}"] for t in T}}]}; print(s)
    csv(M4/"4.1_Uncertainty/00_all_models_summary.csv",allm); txt(M4/"4.1_Uncertainty/00_all_models_summary.txt","\n".join(f"{NAME[r['model']]}: test R2 "+", ".join(f"{r['test_r2_'+t]:.3f}" for t in T)+"; coverage of the 90% intervals "+", ".join(f"{100*r['cov90_'+t]:.0f}%" for t in T) for r in allm)); js(M4/"model_registry.json",reg); return CF
def phit(mu,s,req): y=np.array([req[t] for t in T]); return np.prod(norm.cdf((y+TOL-mu)/s)-norm.cdf((y-TOL-mu)/s),1)
def dist(y,req): return np.sqrt((((y-np.array([req[t] for t in T]))/TOL)**2).sum(1))
def ei(mu,s,best,req,rng,k=256):
    D=(((mu[None]+s[None]*rng.standard_normal((k,len(mu),3))-np.array([req[t] for t in T]))/TOL)**2).sum(2); return np.maximum(best**2-D,0).mean(0)
def greedy(score,X,k,taken,ls=.2):
    s=score.copy(); out=[]
    for i in taken: s*=1-np.exp(-((X-X[i])**2).sum(1)/2/ls**2)
    for _ in range(k): i=int(np.argmax(s)); out.append(i); s=s*(1-np.exp(-((X-X[i])**2).sum(1)/2/ls**2)); s[i]=-1
    return out
def next_batch(CF):
    from app.pipeline import optimize_v3 as o; from app.pipeline import part11_core as p
    rng=np.random.default_rng(42); tr_=o.train_only(); fac=tr_[tr_.factory_process_missing==0].reset_index(drop=True); sur=o.forward_surrogate("Hybrid"); sup=p.TrainSupport(fac,sur.preprocessor); pre=sur.preprocessor
    vary=["resin_pct","hexa_pct_of_resin","cooling_water_pct","total_liquid_pct","stca_mixing_time_s"]; lo,hi=fac[vary].min().to_numpy(),fac[vary].max().to_numpy(); N=0; keep=[]; par=[]; test_f=XB[te][prof[te]=="Factory"]
    Xf=p.forward_transform(fac[list(p.FEATURES)].to_numpy(float),pre); dt=np.sort(p.cdist(p.forward_transform(test_f,pre),Xf).min(1))
    while N<20000:
        i=rng.integers(0,len(fac),20000); x=fac[list(p.FEATURES)].to_numpy(float)[i]; ix=[p.FEATURES.index(q) for q in vary]; x[:,ix]=np.clip(x[:,ix]+rng.normal(0,.18,(len(x),len(vary)))*(hi-lo),lo,hi)
        j=p.FEATURES.index("additive_pct_of_resin"); x[:,j]=np.where(x[:,j]>0,x[:,j]*rng.normal(1,.05,len(x)),0); x[:,2]=x[:,0]*(1+x[:,1]/100)
        d=p.cdist(p.forward_transform(x,pre),Xf).min(1); ok=(d<=sup.threshold)&(d>1e-3); keep.append(np.c_[x[ok],d[ok]]); par+=list(fac.formulation_id.to_numpy()[i[ok]]); N+=ok.sum()
    x=np.vstack(keep)[:20000]; par=par[:20000]; d=x[:,-1]; x=x[:,:-1]; P=mem("Hybrid",x); cf=CF["Hybrid"]; mu=P.mean(0); w=P.std(0,ddof=1)+cf["beta"]; s=cf["q"][.6827]*w; h=cf["q"][.9]*w
    full=KB.all(1); dm=dist(YB[full],REQ); best=float(dm.min()); ex=B[full][(abs(YB[full]-np.array(list(REQ.values())))<=TOL).all(1)]
    S=p.forward_transform(x,pre); ph=phit(mu,s,REQ); E=ei(mu,s,best,REQ,rng); u=(s/SD).mean(1); bo=greedy(ph,S,4,[]); xp=greedy(u,S,2,bo)
    F_=pd.DataFrame(x,columns=list(p.FEATURES)); F_.insert(0,"parent_formulation_id",par); F_.insert(0,"candidate_id",[f"POOL_{i:05d}" for i in range(len(x))]); F_["expected_improvement"]=E; F_["p_hit"]=ph; F_["uncertainty_score"]=u; F_["predicted_target_distance"]=dist(mu,REQ)
    for j,t in enumerate(T): F_[f"{t}_pred_mean"],F_[f"{t}_pi90_low"],F_[f"{t}_pi90_high"]=mu[:,j],mu[:,j]-h[:,j],mu[:,j]+h[:,j]
    F_["nn_distance_percentile_vs_test"]=np.searchsorted(dt,d)/len(dt)*100; D_=M4/f"4.3_Next_DOE/{PL}/default"; csv(D_/"Tables/01_pool_top200_by_EI.csv",F_.sort_values(["expected_improvement","p_hit"],ascending=False).head(200))
    Q=F_.iloc[bo+xp].copy(); Q.insert(0,"doe_id",[f"DOE_default_{i+1:02d}" for i in range(6)]); Q.insert(0,"doe_priority",range(1,7)); Q["purpose"]=["BO_PROB_HIT"]*4+["EXPLORE_MAX_UNCERTAINTY"]*2; Q["forward_model"]=PL; Q["model_version"]=f"{PL}_v0"; Q["request"]=str(REQ); Q["approved_for_lab"]=False; Q["materials_team_approval"]="PENDING"; Q["prediction_source"]="Hybrid ensemble of the platform; model values, not laboratory data"; csv(D_/"Tables/02_next_doe_batch.csv",Q)
    e=ex[["formulation_id","split",*T]].copy(); e.insert(2,"source_provenance",prov[ex.index]); csv(D_/"Tables/03_existing_recipes_meeting_request.csv",e)
    fb=Q[["doe_id",*F]].rename(columns={"doe_id":"candidate_id"}); fb.insert(0,"protocol_id",""); fb.insert(2,"replicate_id",1); fb.insert(3,"test_date",""); fb.insert(4,"lab_operator","")
    for q in (*T,"recipe_as_made_matches_request","test_methods_used","notes"): fb[q]=""
    csv(D_/"lab_feedback_template_default.csv",fb); (D_/"Graphs").mkdir(exist_ok=True)
    js(D_/"run_config.json",{"part":"4.3_Next_DOE","created_at":now(),"forward_model":PL,"model_version":f"{PL}_v0","request":REQ,"tolerance_ASSUMED":dict(zip(T,TOL)),"best_measured_target_distance":best,"n_measured_rows_meeting_request":int(len(ex)),"pool_requested":20000,"pool_after_filters":int(len(x)),"acquisition_used":"phit","regime":"factory","k_bo":4,"k_explore":2,"acquisition":{"bo":"probability that all three properties meet the tolerance, calibrated sigma","explore":"mean calibrated sigma / Train standard deviation","batch":"greedy local penalisation, length scale 0.2 (scaled inputs)"},"bounds":"Train-observed factory ranges"})
    sh=Q[["doe_id","purpose","resin_pct","hexa_pct_of_resin",*[t+"_pred_mean" for t in T],"p_hit","uncertainty_score"]].round(3).to_string(index=False); txt(D_/"run_summary.txt",f"NEXT BATCH OF SIX RECIPES ({NAME[PL]})\nRequest {REQ}; tolerance {dict(zip(T,TOL))}\nKnown formulations that already meet the request: {len(ex)}\nPool: {len(x)} recipes inside the range of the factory training data; {int((ph>=.5).sum())} of them have P(hit) >= 0.5\n\n{sh}\n"); print(sh,len(ex),(ph>=.5).sum()); return Q,s[bo+xp],mu[bo+xp]
REQS={"module2_request":REQ,"rare_request":dict(zip(T,(5.929,2.77,59.39)))}
def loop_job(rk,strat,rep,rounds=12):
    rng=np.random.default_rng(1000+rep); req=REQS[rk]; full=KB.all(1); lab=list(rng.choice(a,20,replace=False)); free=[i for i in a if i not in lab]; init=set(lab); m,s_,my,sy,_=scalers(a); S=tr(XB,m,s_); rows=[]; hit=lambda i:full[i] and (abs(YB[i]-np.array([req[t] for t in T]))<=TOL).all(); n0=sum(hit(i) for i in lab)
    for r in range(rounds+1):
        L=np.array(lab); nets=[forward("Large",L,v,42+q) for q in range(3)]; R=ridge(L); Pc=mem("Hybrid",XB[c],nets,R); cf=conformal(Pc,YB[c],KB[c],[.9,.6827]); P=mem("Hybrid",XB[te],nets,R); mu=P.mean(0); w=P.std(0,ddof=1)+cf["beta"]; k=KB[te]; y=YB[te]; o=dict(n_labelled=len(lab)); rr=[]
        for j,t in enumerate(T):
            q=k[:,j]; z=mt(y[q,j],mu[q,j]); rr.append(z["r2"]); h=cf["q"][.9][j]*w[q,j]; o.update({f"test_r2_{t}":z["r2"],f"test_rmse_{t}":z["rmse"],f"test_sigma_{t}":(cf["q"][.6827][j]*w[q,j]).mean(),f"test_pi90_width_{t}":2*h.mean(),f"test_cov90_{t}":(abs(y[q,j]-mu[q,j])<=h).mean()})
        acq=[i for i in lab if i not in init]; lf=[i for i in lab if full[i]]; o.update(test_min_r2=min(rr),test_mean_sigma_norm=(cf["q"][.6827]*w/SD).mean(),hits_acquired=sum(hit(i) for i in acq),best_target_distance=dist(YB[lf],req).min(),forward_model=PL,strategy=strat,request=rk,rep=rep,round=r,n_initial_hits=n0); rows.append(o)
        if r==rounds: break
        fr=np.array(free); Pf=mem("Hybrid",XB[fr],nets,R); muf=Pf.mean(0); sf=cf["q"][.6827]*(Pf.std(0,ddof=1)+cf["beta"]); u=(sf/SD).mean(1); ac=phit(muf,sf,req) if any(hit(i) for i in lab) else ei(muf,sf,o["best_target_distance"],req,rng)
        pick=list(rng.choice(len(fr),6,replace=False)) if strat=="random" else greedy(u,S[fr],6,[]) if strat=="uncertainty" else greedy(ac,S[fr],6,[]) if strat=="bo" else (lambda b:b+greedy(u*(~np.isin(np.arange(len(fr)),b)),S[fr],2,b))(greedy(ac,S[fr],4,[]))
        new=[int(fr[i]) for i in dict.fromkeys(pick)]; lab+=new; free=[i for i in free if i not in new]
    return rows
def loop():
    R=[r for x in Parallel(30)(delayed(loop_job)(k,s,q) for k in REQS for s in ("random","uncertainty","bo","hybrid") for q in range(5)) for r in x]; R=pd.DataFrame(R); d=M4/f"4.4_Simulated_Loop/{PL}"; csv(d/"Tables/01_all_rounds_all_replicates.csv",R); (d/"Graphs").mkdir(exist_ok=True)
    cols=["test_min_r2"]+[f"test_{q}_{t}" for q in ("r2","rmse") for t in T]+["test_mean_sigma_norm"]+[f"test_cov90_{t}" for t in T]+["hits_acquired","best_target_distance"]; G=R.groupby(["request","strategy","round"]); L=G.n_labelled.mean().round().astype(int).reset_index()
    for q in cols: L[q+"_mean"],L[q+"_std"]=G[q].mean().to_numpy(),G[q].std().to_numpy()
    csv(d/"Tables/02_learning_curves_mean_std.csv",L); S_=[]
    for (rq,st),g in R.groupby(["request","strategy"]):
        f=g[g["round"]==12]; i0=g[g["round"]==0]; reach=[x[x.test_min_r2>=.88].n_labelled.min() for _,x in g.groupby("rep")]; first=[x[x.hits_acquired>0]["round"].min() for _,x in g.groupby("rep")]
        S_.append({"request":rq,"strategy":st,"n_labelled_to_reach_all_R2>=0.88_mean":np.nanmean(reach) if np.isfinite(reach).any() else np.nan,"reps_reaching_R2_target":f"{int(np.isfinite(reach).sum())}/5","final_min_R2_mean":f.test_min_r2.mean(),**{f"final_R2_{t}":f[f"test_r2_{t}"].mean() for t in T},"R2_gain_min_target":f.test_min_r2.mean()-i0.test_min_r2.mean(),"uncertainty_reduction_pct":100*(1-f.test_mean_sigma_norm.mean()/i0.test_mean_sigma_norm.mean()),"new_hits_acquired_mean":f.hits_acquired.mean(),"doe_hit_rate_pct":100*f.hits_acquired.mean()/72,"final_cov90_mean":f[[f"test_cov90_{t}" for t in T]].mean().mean(),"rounds_to_first_new_hit_mean":np.nanmean(first) if np.isfinite(first).any() else np.nan})
    S_=pd.DataFrame(S_).round(3); csv(d/"Tables/03_strategy_summary.csv",S_); full=KB.all(1); nm={k:int(((abs(YB[a][full[a]]-np.array([q[t] for t in T]))<=TOL).all(1)).sum()) for k,q in REQS.items()}
    js(d/"run_config.json",{"part":"4.4_Simulated_Loop","created_at":now(),"requests":REQS,"train_recipes_meeting_request":nm,"tolerance_ASSUMED":dict(zip(T,TOL)),"n_initial":20,"batch":6,"rounds":12,"reps":5,"forward_model":PL,"members":3,"hybrid_k_explore":2,"strategies":["random","uncertainty","bo","hybrid"],"roles":{"Train":"virtual lab pool","Validation":"early stopping","Calibration":"conformal each round","Test":"frozen evaluation"}})
    txt(d/"run_summary.txt",f"SIMULATED CLOSED LOOP ({NAME[PL]})\nStart with 20 formulations, 12 rounds of 6, 5 repeats, 4 strategies. Train formulations that meet each request: {nm}\n\n"+S_.T.to_string()); print(S_.to_string())
def feedback(Q,s,mu):
    rng=np.random.default_rng(7); d=M4/f"4.5_Feedback_Retrain/{PL}/dry_run"; rows=[]
    for i in range(6):
        true=mu[i]+rng.normal(0,.6,3)*s[i]
        for r in range(3): q=Q.iloc[i]; rows.append({"protocol_id":"SYNTHETIC_"+q.doe_id,"candidate_id":q.doe_id,"replicate_id":r+1,"test_date":now()[:10],"lab_operator":"DRY_RUN",**{f:q[f] for f in F},**{t:true[j]+rng.normal(0,.01)*true[j] for j,t in enumerate(T)},"notes":"SYNTHETIC - generated by the dry run, NOT a lab result"})
    W=pd.DataFrame(rows); csv(d/"feedback_sandbox/DRY_RUN_synthetic_results.csv",W); g=W.groupby("candidate_id")[T].mean(); au=[]; global XB,YB,KB
    for i,q in enumerate(Q.itertuples()):
        z={"candidate_id":q.doe_id,"replicate_count":3,**{t:g.loc[q.doe_id,t] for t in T}}
        for t in T: z[t+"_predicted"]=getattr(q,t+"_pred_mean"); z[t+"_inside_pi90"]=bool(getattr(q,t+"_pi90_low")<=z[t]<=getattr(q,t+"_pi90_high"))
        au.append({**z,"model_version_at_prediction":f"{PL}_v0","source_file":"DRY_RUN_synthetic_results.csv"})
    csv(d/"Tables/01_prediction_audit.csv",au); csv(d/"feedback_sandbox/merged_feedback.csv",g.reset_index())
    import p2_export as e2, p5_final as e5
    X2=np.vstack([XB,Q[FF].to_numpy(float)]); Y2=np.vstack([YB,g.loc[Q.doe_id].to_numpy()]); a2=np.r_[a,np.arange(n,n+6)]
    for md in (e2,e5): md.XB,md.YB,md.KB=X2,Y2,~np.isnan(Y2)
    nets=[e2.forward("Large",a2,v,42+q) for q in range(5)]; p=mem("Hybrid",XB[te],nets,e5.ridge(np.sort(np.r_[a2,v]))).mean(0); oldp=Z["P"]["test","Hybrid ensemble"][te]; k=KB[te]
    cmp=[{"model":nm,"split":"Test","target":t,**mt(YB[te][k[:,j],j],q[k[:,j],j])} for nm,q in (("Before feedback",oldp),("After feedback (dry run)",p)) for j,t in enumerate(T)]
    r=lambda o:", ".join(f"{x['r2']:.3f}" for x in cmp if x["model"]==o); s_=f"FEEDBACK AND RETRAINING, DRY RUN WITH SYNTHETIC RESULTS ({NAME[PL]})\nCurrent model: {PL}_v0\n18 synthetic results (6 recipes, 3 replicates each)\n\nResults inside the 90% prediction interval: "+", ".join(f"{t} {100*np.mean([x[t+'_inside_pi90'] for x in au]):.0f}%" for t in T)+f"\nRetrained on {len(a)} Train formulations + 6 feedback recipes\nTest R2 before: {r('Before feedback')}\nTest R2 after: {r('After feedback (dry run)')}\nPromoted to current: no (a dry run never replaces the model)\n"; txt(d/"run_summary.txt",s_); print(s_); return au,cmp,s_
if __name__=="__main__":
    old=json.loads((M4/"4.0_API_Examples/4.5_ingest_feedback_dry_run.json").read_text(encoding="utf-8")) if (M4/"4.0_API_Examples").exists() else None
    if 0: print("old example keys:",{k:(list(v) if isinstance(v,dict) else type(v).__name__) for k,v in (old or {}).get("output",{}).items()})
    for q in ("4.0_API_Examples","4.1_Uncertainty","4.3_Next_DOE","4.4_Simulated_Loop","4.5_Feedback_Retrain"): shutil.rmtree(M4/q,ignore_errors=True)
    CF=uncertainty(); Q,s,mu=next_batch(CF); loop(); au,cmp,s_=feedback(Q,s,mu)
    ex={"input":{"dry_run":True,"model":None},"output":{"forward_model":PL,"dry_run":True,"run_summary":s_,"prediction_audit":au}}
    if True:
        pm=pd.read_csv(M4/f"4.1_Uncertainty/{PL}/Tables/02_point_prediction_metrics.csv"); rg=json.loads((M4/"model_registry.json").read_text(encoding="utf-8"))["models"][PL]["versions"][0]
        ex["output"]["model_status"]={"forward_model":PL,"current_version":f"{PL}_v0","versions":[{q:rg[q] for q in ("version","created_at","n_train_rows","test_r2")}],"tolerance_ASSUMED":dict(zip(T,TOL)),"default_target":REQ,"v0_test_metrics":pm.to_dict(orient="records")}; ex["output"]["comparison"]=cmp
    js(M4/"4.0_API_Examples/4.5_ingest_feedback_dry_run.json",ex)
