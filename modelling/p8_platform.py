"""Writes backend/models_v4: the three networks, the hybrid ensemble and the inverse networks, with their tables."""
from p2_export import *
if __name__=="__main__":
    a,v,c,te=[np.where(sp==k)[0] for k in ("Train","Validation","Calibration","Test")]; shutil.rmtree(OUT,ignore_errors=True); OUT.mkdir()
    Z4=np.load("final_v4.npy",allow_pickle=True).item(); RG=Z4["ridge"]; Pp=Z4["P"]["test","Hybrid ensemble"]
    nets={k:Z4["nets"][k][0] for k in SIZES}; YF=np.where(KB,YB,Pp)   # property requests for the inverse networks: unknown values come from the hybrid ensemble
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
    d=OUT/"Hybrid"; d.mkdir(exist_ok=True); m,s,my,sy,cnt=scalers(a); z={"n_members":np.array([5]),"ridge_m":RG["m"],"ridge_s":RG["s"],"ridge_k":RG["k"],"ridge_coef":RG["coef"],"ridge_icpt":np.array([RG["icpt"]]),"ridge_weight":np.array([.5,0.,0.])}
    for u,q in enumerate(Z4["nets"]["Large"]):
        for l,(w,b) in enumerate(zip(q["W"],q["b"])): z[f"m{u}_W{l}"],z[f"m{u}_b{l}"]=w,b
    np.savez(d/"hybrid_weights.npz",**z); js(d/"forward_preprocessor.json",prep(m,s,my,sy,cnt)); L5=Z4["nets"]["Large"]
    js(d/"forward_model_config.json",{"model_name":"Hybrid Ensemble","architecture":{"input_dimension":34,"hidden_layers":[64,64],"members":5,"output_dimension":3,"total_parameters":int(5*sum(w.size+b.size for w,b in zip(L5[0]["W"],L5[0]["b"]))+35),"ridge":"linear model for bending strength, averaged with the networks"},"training":{"optimizer":"Adam","learning_rate":.001,"loss":"mean squared error over known property values","batch_size":16,"maximum_epochs":600,"early_stopping_patience":60,"random_seeds":[42,43,44,45,46],"best_epochs":[q["best_epoch"] for q in L5]}})
    k=min(len(q["hist"]) for q in L5); H=np.mean([q["hist"][:k] for q in L5],0)
    wrev(d,"Large"); tables(d,"Hybrid",Pp,H)
    cv=pd.read_csv("results_v4.csv"); cv.to_csv(OUT/"cross_validation.csv",index=False)
    np.save("platform_models.npy",dict(nets=nets,P={**{k:fpred(q,XB) for k,q in nets.items()},"Hybrid":Pp},rev=rev,YF=YF),allow_pickle=True)
    for k in [*SIZES,"Hybrid"]:
        t=pd.read_csv(OUT/k/"Tables/model_performance.csv"); print(k,t[(t.split=="test")&(t.source=="ALL")][["target","n_samples","r2","rmse","mae"]].round(3).to_string(index=False,header=False))
