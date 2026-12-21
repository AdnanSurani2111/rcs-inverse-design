# -*- coding: utf-8 -*-
"""Core optimisation routines of the Part 11 single-model optimisation backend.

Extracted from Part_11_Single_Optimization_Backend.py. Since 2026-12-17 a recipe carries eleven further
material descriptors (sand shape, resin make-up, additive type, test method, raw-sand fineness); they are taken
together with the other discrete choices from a training formulation. TensorFlow-specific code (Keras loading / cross-check) is not
included: the networks run as NumPy Dense layers (see optimize_v3.py). Plotting is done by the GUI.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.optimize import minimize
from scipy.spatial.distance import cdist

MODEL_TYPES = ('Hybrid', 'Large', 'Wide', 'Basic')
SEEDS = (42, 52, 62, 72, 82)
EXPECTED = {'Train': 234, 'Validation': 54, 'Calibration': 52, 'Test': 51}
TARGETS = ('bending_strength_MPa', 'loi_pct', 'afs_fn')
RESIN = ('resin_family_novolac', 'resin_family_resole',
         'resin_family_novolac_resole_blend', 'resin_family_phenolic_furan')
SAND = ('sand_family_silica', 'sand_family_silica_slag_ceramic_blend',
        'sand_family_synthetic_spherical', 'sand_family_reclaimed')
FLAGS = ('ca_stearate_missing', 'coating_temp_missing', 'factory_process_missing')
DESCRIPTORS = ('sand_sphericity','novolac_share','bisphenol_share','lubricant_in_resin',
               'add_bisphenol_bromide','add_other_bromide','add_silicate_silane','add_blowing_agent',
               'test_VDG','raw_sand_gfn','raw_sand_gfn_missing')
FEATURES = (
    'resin_pct','hexa_pct_of_resin','organic_content_pct','additive_pct_of_resin',
    'ca_stearate_pct','ca_stearate_missing','has_additive',*RESIN,*SAND,
    'coating_temp_C','coating_temp_missing','mixing_capacity_kg',
    'cooling_water_pct','total_liquid_pct','stca_mixing_time_s',
    'stca_mixing_stages','factory_process_missing',*DESCRIPTORS
)
NF = len(FEATURES)
CONTINUOUS = ('resin_pct','hexa_pct_of_resin','additive_pct_of_resin',
              'ca_stearate_pct','coating_temp_C','cooling_water_pct',
              'total_liquid_pct','stca_mixing_time_s')
FORWARD_CONTINUOUS = ('resin_pct','hexa_pct_of_resin','organic_content_pct',
                      'additive_pct_of_resin','ca_stearate_pct','coating_temp_C',
                      'mixing_capacity_kg','cooling_water_pct','total_liquid_pct',
                      'stca_mixing_time_s','sand_sphericity','novolac_share',
                      'bisphenol_share','raw_sand_gfn')
DISCRETE = (*RESIN,*SAND,'has_additive','mixing_capacity_kg','stca_mixing_stages',*DESCRIPTORS)
PROFILES = {
    'Factory':(1,1,0),
    'Literature_A':(0,0,1),
    'Literature_B':(1,0,1),
    'Literature_C':(0,1,1),
}
FILL = {
    'ca_stearate_pct':0.1,'coating_temp_C':135.0,
    'mixing_capacity_kg':500.0,'cooling_water_pct':0.23445,
    'total_liquid_pct':1.919,'stca_mixing_time_s':5.0345,
    'stca_mixing_stages':1.0,
}
FLAG_OF = {
    'ca_stearate_pct':'ca_stearate_missing',
    'coating_temp_C':'coating_temp_missing',
    'mixing_capacity_kg':'factory_process_missing',
    'cooling_water_pct':'factory_process_missing',
    'total_liquid_pct':'factory_process_missing',
    'stca_mixing_time_s':'factory_process_missing',
    'stca_mixing_stages':'factory_process_missing',
}
POLICY = 'OBSERVED_TRAIN_SCALING_PRESERVE_STORED_VALUES_AND_FLAGS'


def require(ok, message):
    if not bool(ok):
        raise RuntimeError(message)


def json_value(v):
    if isinstance(v,(np.integer,)): return int(v)
    if isinstance(v,(np.floating,)): return float(v)
    if isinstance(v,np.ndarray): return v.tolist()
    if isinstance(v,Path): return str(v)
    raise TypeError(type(v).__name__)


def saved_scaler_transform(scaler, values):
    """Saved StandardScaler math, preserving fitted column order without re-fitting.

    This numeric equivalent avoids sklearn's cosmetic missing-feature-name warning
    during the many thousands of L-BFGS-B surrogate evaluations. Caller controls
    feature ordering; preflight verifies saved scaler feature names.
    """
    arr = np.asarray(values, dtype=np.float64)
    return (arr - np.asarray(scaler.mean_, dtype=np.float64)) / np.asarray(scaler.scale_, dtype=np.float64)


def saved_scaler_inverse(scaler, values):
    """Numerically equivalent to fitted StandardScaler.inverse_transform."""
    arr = np.asarray(values, dtype=np.float64)
    return arr * np.asarray(scaler.scale_, dtype=np.float64) + np.asarray(scaler.mean_, dtype=np.float64)


def forward_transform(values, prep):
    """Exactly Final Output 3 Forward transform; no masking flags/values."""
    x=np.asarray(values,dtype=float).reshape(-1,NF).copy()
    require(np.isfinite(x).all(), 'Nonfinite Forward input.')
    for c in FLAGS:
        v=x[:,FEATURES.index(c)]
        require(np.all(np.isin(v,[0,1])),f'Invalid flag: {c}')
    for r in x:
        require(tuple(int(r[FEATURES.index(c)]) for c in FLAGS) in PROFILES.values(),
                'Unsupported flag profile.')
    for col,fill in FILL.items():
        mask=x[:,FEATURES.index(FLAG_OF[col])].astype(int)==1
        require(np.allclose(x[mask,FEATURES.index(col)],fill,rtol=0,atol=1e-7),
                f'Source-filled {col} not preserved.')
    cont=list(prep['continuous_inputs'])
    ix=[FEATURES.index(c) for c in cont]
    x[:,ix]=saved_scaler_transform(prep['input_scaler'], x[:,ix])
    if prep.get('clip_standardized_inputs'):
        c=float(prep['clip_standardized_inputs']); x[:,ix]=np.clip(x[:,ix],-c,c)
    return x.astype(np.float64)


@dataclass
class DenseSurrogate:
    layers: list
    preprocessor: dict

    def infer(self, feature_row):
        x=forward_transform(np.asarray(feature_row,dtype=float).reshape(1,NF),
                            self.preprocessor).reshape(NF).astype(float)
        h=x
        for w,b,a in self.layers:
            h=h@w+b
            if a=='relu': h=np.maximum(h,0.)
        pred=saved_scaler_inverse(self.preprocessor['target_scaler'], h.reshape(1,3))[0]
        return np.asarray(pred,dtype=float)

    def infer_many(self, features):
        x=forward_transform(np.asarray(features).reshape(-1,NF),self.preprocessor).astype(float)
        for w,b,a in self.layers:
            x=x@w+b
            if a=='relu': x=np.maximum(x,0.)
        return saved_scaler_inverse(self.preprocessor['target_scaler'], x)

    def infer_with_jacobian(self, feature_row):
        """Return native targets + d(y)/d(native inputs) for L-BFGS-B."""
        x=forward_transform(np.asarray(feature_row,dtype=float).reshape(1,NF),
                            self.preprocessor).reshape(NF).astype(float)
        J=np.eye(NF,dtype=float)  # (NF original standardized inputs, current layer)
        h=x
        for w,b,a in self.layers:
            z=h@w+b
            J=J@w
            if a=='relu':
                J=J*(z>0)[None,:]
                h=np.maximum(0.,z)
            else:
                h=z
        scale=np.asarray(self.preprocessor['target_scaler'].scale_,float)
        predicted=np.asarray(saved_scaler_inverse(self.preprocessor['target_scaler'],
            h.reshape(1,3))[0],float)
        return predicted, J.T * scale[:,None]  # (3,NF), y-native / x-scaled


class EnsembleSurrogate:
    """Hybrid ensemble: average of several joint networks; for bending strength the average of that value and a
    ridge regression. Same interface as DenseSurrogate, with exact derivatives."""

    def __init__(self, members, preprocessor, ridge):
        self.members, self.preprocessor, self.ridge = members, preprocessor, ridge
        scale=np.ones(NF)
        for c,s in zip(FORWARD_CONTINUOUS, np.asarray(preprocessor['input_scaler'].scale_,float)):
            scale[FEATURES.index(c)]=s
        self._stack=[(np.stack([m.layers[i][0] for m in members]),np.stack([m.layers[i][1] for m in members]))
                     for i in range(len(members[0].layers))]
        self._dr=ridge['coef']*ridge['k']/ridge['s']*scale   # d(ridge)/d(scaled inputs)
        self._w=np.asarray(ridge['weight'],float)             # share of the ridge value per property

    def _ridge(self, x):
        r=self.ridge
        z=np.clip((np.asarray(x,float).reshape(-1,NF)-r['m'])/r['s'],-8,8)*r['k']
        return z@r['coef']+r['icpt']

    def member_predictions(self, features):
        return np.stack([m.infer_many(features) for m in self.members])

    def infer_many(self, features):
        x=forward_transform(np.asarray(features,float).reshape(-1,NF),self.preprocessor)
        h=x
        for i,(w,b) in enumerate(self._stack):            # (members, rows, units)
            h=np.matmul(h,w)+b[:,None,:]
            if i<len(self._stack)-1: h=np.maximum(h,0.)
        net=saved_scaler_inverse(self.preprocessor['target_scaler'],h.mean(axis=0))
        return net*(1-self._w)+self._ridge(features)[:,None]*self._w

    def infer(self, feature_row):
        return self.infer_many(np.asarray(feature_row,float).reshape(1,NF))[0]

    def infer_with_jacobian(self, feature_row):
        h=forward_transform(np.asarray(feature_row,float).reshape(1,NF),self.preprocessor)
        J=np.eye(NF)
        for i,(w,b) in enumerate(self._stack):
            z=np.matmul(h,w)+b[:,None,:]; J=np.matmul(J,w)
            if i<len(self._stack)-1:
                J=J*(z>0); h=np.maximum(z,0.)
            else: h=z
        tscale=np.asarray(self.preprocessor['target_scaler'].scale_,float)
        y=saved_scaler_inverse(self.preprocessor['target_scaler'],h.mean(axis=0))[0]
        Jn=J.mean(axis=0).T*tscale[:,None]
        return (y*(1-self._w)+self._ridge(feature_row)[0]*self._w,
                Jn*(1-self._w)[:,None]+self._w[:,None]*self._dr[None,:])


def discrete_signature(row):
    return tuple(float(row[c]) for c in DISCRETE)


def select_anchor(trainprofile, preferred):
    """Pick nearest Train-supported joint discrete combination to reverse predictions."""
    def penalty(r):
        a= int(np.argmax(np.asarray([r[c] for c in RESIN],float)))
        b= int(np.argmax(np.asarray([r[c] for c in SAND],float)))
        return (3*(a!=preferred['resin']) + 3*(b!=preferred['sand']) +
                2*(int(r['has_additive'])!=preferred['has_additive']) +
                (float(r['mixing_capacity_kg'])!=preferred['mixing_capacity_kg'])+
                (int(r['stca_mixing_stages'])!=preferred['stca_mixing_stages']))
    ix=min(range(len(trainprofile)), key=lambda i:penalty(trainprofile.iloc[i]))
    return trainprofile.iloc[ix]


def normalize_recipe(row,profile):
    """Forbid free flag tuning and preserve recorded encoded values wherever flag=1."""
    row=dict(row)
    for c,v in zip(FLAGS,PROFILES[profile]): row[c]=int(v)
    for c,fill in FILL.items():
        if row[FLAG_OF[c]]==1: row[c]=float(fill)
    if int(row['has_additive'])==0: row['additive_pct_of_resin']=0.
    row['organic_content_pct']=float(row['resin_pct'])*(1.+float(row['hexa_pct_of_resin'])/100.)
    return row


def active_bounds(trainprofile,signature_row):
    bounds={}
    for c in CONTINUOUS:
        if c in FLAG_OF and PROFILES[signature_row['source_profile']][FLAGS.index(FLAG_OF[c])]==1:
            continue
        if c=='additive_pct_of_resin' and int(signature_row['has_additive'])==0:
            continue
        values=np.asarray(trainprofile[c],float)
        if c=='additive_pct_of_resin':
            values=values[values>0]
        if c=='hexa_pct_of_resin':
            # Resin chemistry: hexamine stays in the range known for the chosen resin family
            # (novolac needs it, resole and phenolic-furan resins cure without it).
            family=next(k for k in RESIN if float(signature_row[k])>.5)
            values=values[np.asarray(trainprofile[family],float)>.5]
        require(len(values)>0, f'No Train support for {c} in {signature_row["source_profile"]}.')
        lo,hi=float(np.min(values)),float(np.max(values))
        if c in ('resin_pct','additive_pct_of_resin'):
            lo=max(lo,1e-8)
        if lo<hi-1e-12: bounds[c]=(lo,hi)
    return bounds


class TrainSupport:
    def __init__(self,trainprofile,preprocessor,multiplier=1.0):
        self.train=trainprofile
        self.preprocessor=preprocessor
        self.matrix=forward_transform(trainprofile[list(FEATURES)].to_numpy(float),
                                      preprocessor).astype(float)
        require(len(self.matrix)>=3,
                'At least 3 Train rows with selected profile needed for support audit.')
        ds=cdist(self.matrix,self.matrix)
        np.fill_diagonal(ds,np.inf)
        nn=np.min(ds,axis=1)
        self.threshold=float(np.quantile(nn,.95))*float(multiplier)
        require(np.isfinite(self.threshold) and self.threshold>0,
                'Train profile nearest-neighbour support threshold degenerate.')

    def nearest(self,row):
        x=forward_transform(np.array([[row[c] for c in FEATURES]],float),
                            self.preprocessor).astype(float)
        return float(cdist(x,self.matrix).min())


def quality_loss(predicted,desired,target_std,weights):
    err=(np.asarray(predicted)-desired)/target_std
    return float(np.sum(weights*err*err))


def optimize_one(seed_row,profile, bounds, surrogate, desired, tstd, weights,
                 regularization,maxiter,support,support_penalty):
    names=list(bounds)
    if not names:
        result=normalize_recipe(seed_row,profile)
        y=surrogate.infer([result[c] for c in FEATURES])
        return result,y,quality_loss(y,desired,tstd,weights),True
    lo=np.array([bounds[c][0] for c in names],float)
    hi=np.array([bounds[c][1] for c in names],float)
    width=np.maximum(hi-lo,1e-12)
    start=np.clip(np.array([seed_row[c] for c in names],float),lo,hi)
    def construct(z):
        item=dict(seed_row)
        for c,v in zip(names,z):item[c]=float(v)
        return normalize_recipe(item,profile)
    def fun(z):
        r=construct(z)
        y,Jx=surrogate.infer_with_jacobian([r[c] for c in FEATURES])
        error=(y-desired)/tstd
        value=float(np.sum(weights*error**2))
        # d(normalized feature vector)/d(native independent continuous variables)
        B=np.zeros((NF,len(names)),float)
        xscale=np.asarray(surrogate.preprocessor['input_scaler'].scale_,float)
        sigma={c:float(xscale[k]) for k,c in enumerate(FORWARD_CONTINUOUS)}
        for j,c in enumerate(names):
            B[FEATURES.index(c),j]=1./sigma[c]
            if c=='resin_pct':
                B[FEATURES.index('organic_content_pct'),j]=(1+r['hexa_pct_of_resin']/100.)/sigma['organic_content_pct']
            if c=='hexa_pct_of_resin':
                B[FEATURES.index('organic_content_pct'),j]=(r['resin_pct']/100.)/sigma['organic_content_pct']
        dy_dz=Jx@B
        grad=2*np.sum((weights*error/tstd)[:,None]*dy_dz,axis=0)
        if support_penalty>0:
            x=forward_transform([r[c] for c in FEATURES],surrogate.preprocessor)[0].astype(float)
            dif=support.matrix-x[None,:]
            dist2=np.einsum('ij,ij->i',dif,dif)
            ni=int(np.argmin(dist2))
            nd=float(np.sqrt(dist2[ni]))
            # Soft interior NN support penalty; final feasibility is checked separately.
            margin=0.85*support.threshold
            if nd>margin:
                delta=x-support.matrix[ni]
                excursion=(nd-margin)/support.threshold
                value+=support_penalty*excursion**2
                dd_dz=(delta@B)/max(nd,1e-12)
                grad+=2*support_penalty*excursion/support.threshold*dd_dz
        if regularization>0:
            d=(z-start)/width
            value+=regularization*float(np.mean(d*d))
            grad+=regularization*2*d/(width*len(names))
        return value,np.asarray(grad,float)
    result=minimize(fun,start,method='L-BFGS-B',jac=True,
                    bounds=[bounds[c] for c in names],
                    options={'maxiter':int(maxiter),'ftol':1e-11,'gtol':1e-8})
    r=construct(result.x)
    pred=surrogate.infer([r[c] for c in FEATURES])
    score=quality_loss(pred,desired,tstd,weights)
    # Nonconvergence can still yield valid improved candidate; record status.
    return r,pred,score,bool(result.success)


def restore_train_support(candidate,anchor,profile,support):
    """Trace a candidate back to its SAME discrete Train anchor if needed.

    The result is explicitly labelled a support-repaired candidate, not an
    unconstrained L-BFGS-B optimum. No new categories/flags are invented.
    """
    anchor=normalize_recipe(anchor,profile)
    assert support.nearest(anchor)<=support.threshold+1e-7
    adjustable=[c for c in CONTINUOUS if (c not in FLAG_OF or
                 PROFILES[profile][FLAGS.index(FLAG_OF[c])]==0) and
                 (c!='additive_pct_of_resin' or int(candidate['has_additive'])==1)]
    if support.nearest(candidate)<=support.threshold:
        return candidate,1.0,False
    left,right=0.0,1.0
    for _ in range(35):
        mid=(left+right)/2
        trial=dict(anchor)
        for c in adjustable:
            trial[c]=float(anchor[c]+mid*(candidate[c]-anchor[c]))
        trial=normalize_recipe(trial,profile)
        if support.nearest(trial)<=support.threshold*(1-1e-8):
            left=mid
        else:
            right=mid
    repaired=dict(anchor)
    for c in adjustable:
        repaired[c]=float(anchor[c]+left*(candidate[c]-anchor[c]))
    return normalize_recipe(repaired,profile),left,True


def validity(row,profile,trainprofile,support,bounds):
    f=tuple(int(row[c]) for c in FLAGS)
    if f!=PROFILES[profile]:return False,'invalid_profile',math.inf
    if not np.isclose(sum(row[c] for c in RESIN),1.):return False,'resin_onehot',math.inf
    if not np.isclose(sum(row[c] for c in SAND),1.):return False,'sand_onehot',math.inf
    if not np.isclose(row['organic_content_pct'],
                      row['resin_pct']*(1+row['hexa_pct_of_resin']/100.),atol=1e-8):
        return False,'organic_equation',math.inf
    if int(row['has_additive'])==0 and abs(row['additive_pct_of_resin'])>1e-9:
        return False,'additive_flag',math.inf
    if int(row['has_additive'])==1 and row['additive_pct_of_resin']<=0:
        return False,'additive_nonpositive',math.inf
    for c,fill in FILL.items():
        if row[FLAG_OF[c]]==1 and not np.isclose(row[c],fill,rtol=0,atol=1e-7):
            return False,'filled_encoding_'+c,math.inf
    if discrete_signature(row) not in {discrete_signature(r) for _,r in trainprofile.iterrows()}:
        return False,'unsupported_joint_discrete_combination',math.inf
    for c,(lo,hi) in bounds.items():
        if not lo-1e-7<=row[c]<=hi+1e-7:
            return False,'outside_train_profile_range_'+c,math.inf
    if not np.isfinite([row[c] for c in FEATURES]).all():
        return False,'nonfinite_features',math.inf
    dist=support.nearest(row)
    if dist>support.threshold+1e-7:
        return False,'outside_train_nn_support',dist
    return True,'pass',dist


def choose_source_balanced_qualified(candidates, desired, target_std, limit,
                                     min_separation, max_target_sd_error,
                                     target_min=None, target_max=None,
                                     require_converged=True):
    """Select only supported, individually target-quality-qualified candidates.

    The previous rule selected ONE recipe per profile and filled every remaining
    slot by GLOBAL score, so a single source could take 26/30 places. Here each
    round chooses the best available source whose current selected count is
    smallest. A source is skipped when it has no qualifying distinct candidates.

    The per-property cutoff is an explicit adjustable heuristic based on saved
    Train target standard deviations, NOT a laboratory or material tolerance.
    GLOBAL PARETO is calculated later and is never artificially rebalanced.
    """
    require(np.isfinite(max_target_sd_error) and max_target_sd_error > 0,
            '--max-target-sd-error must be a positive finite number.')
    desired=np.asarray(desired,float)
    target_std=np.asarray(target_std,float)
    require(desired.shape==(3,) and target_std.shape==(3,) and np.all(target_std>0),
            'Invalid desired targets or Train target SD for quality selection.')
    # Output-range validation is independent of input 23D Train-support validation.
    target_min=np.full(3,-np.inf) if target_min is None else np.asarray(target_min,float)
    target_max=np.full(3,np.inf) if target_max is None else np.asarray(target_max,float)
    require(target_min.shape==(3,) and target_max.shape==(3,) and
            np.all(target_min<=target_max),'Invalid Train target-output bounds.')
    by_profile={p:[] for p in PROFILES}
    for item in candidates:
        predicted=np.asarray(item['y'],float)
        relative=np.abs(predicted-desired)/target_std
        item['per_property_train_sd_errors']=relative
        item['max_property_train_sd_error']=float(np.max(relative))
        item['passes_predicted_train_range']=bool(np.isfinite(predicted).all() and
                np.all(predicted>=target_min-1e-9) and
                np.all(predicted<=target_max+1e-9))
        item['passes_convergence_gate']=bool(item.get('converged',True) or
                                              not require_converged)
        item['passes_per_property_quality_gate']=bool(
            np.isfinite(relative).all() and
            np.all(relative<=max_target_sd_error+1e-12))
        item['passes_target_quality_gate']=bool(
            item['passes_predicted_train_range'] and
            item['passes_convergence_gate'] and
            item['passes_per_property_quality_gate'])
        if item['passes_target_quality_gate']:
            by_profile[item['source_profile']].append(item)
    for group in by_profile.values():
        group.sort(key=lambda x:(x['score'],x['distance'],x['attempt']))

    selected=[]
    selected_attempts=set()
    counts={p:0 for p in PROFILES}
    while len(selected)<limit:
        available=[]
        for p,group in by_profile.items():
            # Always compare the best remaining independently supported recipe.
            candidate=next((item for item in group
                 if item['attempt'] not in selected_attempts and
                 all(np.linalg.norm(item['scaled']-other['scaled'])>=min_separation
                     for other in selected)),None)
            if candidate is not None:
                available.append(candidate)
        if not available:
            break
        # Source diversity first among QUALIFIED recipes, then surrogate score.
        winner=min(available,key=lambda x:(counts[x['source_profile']],x['score'],
                                          x['distance'],x['attempt']))
        selected.append(winner)
        selected_attempts.add(winner['attempt'])
        counts[winner['source_profile']]+=1
    selected.sort(key=lambda x:(x['score'],x['distance']))
    stats={p:{'supported_candidates':sum(x['source_profile']==p for x in candidates),
              'quality_qualified_candidates':len(by_profile[p]),
              'quality_excluded_candidates':sum(x['source_profile']==p and
                       not x['passes_target_quality_gate'] for x in candidates),
              'predicted_outside_train_target_range':sum(x['source_profile']==p and
                       not x['passes_predicted_train_range'] for x in candidates),
              'nonconverged_excluded':sum(x['source_profile']==p and
                       not x['passes_convergence_gate'] for x in candidates),
              'per_property_error_excluded':sum(x['source_profile']==p and
                       not x['passes_per_property_quality_gate'] for x in candidates),
              'source_balanced_selected':counts[p],
              'best_supported_score':min((x['score'] for x in candidates
                                    if x['source_profile']==p),default=None),
              'best_qualified_score':min((x['score'] for x in by_profile[p]),default=None),
              'best_supported_max_target_sd_error':min(
                  (x['max_property_train_sd_error'] for x in candidates
                   if x['source_profile']==p),default=None)} for p in PROFILES}
    return selected,stats


def within_profile_pareto(rows,epsilon):
    """Separate audit, solely a subset of original selected L-BFGS-B recipes."""
    result=[]
    for profile in PROFILES:
        group=[row for row in rows if row['source_profile']==profile]
        if group:
            result.extend(pareto_keep(group,epsilon))
    return result


def pareto_keep(rows,epsilon):
    """Epsilon-binned componentwise nondominance, WITHIN final L-BFGS-B N only.

    Tiny variations <epsilon Train-SD units are not treated as meaningful ranking.
    No new recipe is ever generated in this function.
    """
    vals=np.vstack([np.array([r['abs_normalized_'+t] for t in TARGETS],float)
                    for r in rows])
    require(epsilon>0,'Pareto epsilon must be positive.')
    buckets=np.floor((vals+1e-12)/epsilon).astype(np.int64)
    kept=[]
    for j in range(len(rows)):
        dominated=False
        for i in range(len(rows)):
            if i==j:continue
            a,b=buckets[i],buckets[j]
            if np.all(a<=b) and np.any(a<b):
                dominated=True;break
        if not dominated:kept.append(rows[j])
    return kept


def pareto_front_ranks(rows,epsilon):
    """Full epsilon-binned nondominated fronts of EXACT original selected recipes.

    Rank=1 exactly matches the existing pareto_keep(). Rank 2+ are explicitly
    dominated fallback alternatives, NEVER renamed 'global Pareto winners'.
    """
    require(rows and epsilon>0,'Pareto ranking needs rows and positive epsilon.')
    vals=np.vstack([np.array([r['abs_normalized_'+t] for t in TARGETS],float)
                    for r in rows])
    require(np.isfinite(vals).all(),'Nonfinite Pareto objective vector.')
    buckets=np.floor((vals+1e-12)/epsilon).astype(np.int64)
    remaining=list(range(len(rows)))
    ranks=np.zeros(len(rows),dtype=int)
    rank=1
    while remaining:
        front=[]
        for j in remaining:
            b=buckets[j]
            if not any(np.all(buckets[i]<=b) and np.any(buckets[i]<b)
                       for i in remaining if i!=j):
                front.append(j)
        require(front,'Non-dominated ranking stalled unexpectedly.')
        ranks[front]=rank
        gone=set(front)
        remaining=[j for j in remaining if j not in gone]
        rank+=1
    require(set(rows[i]['recipe_id'] for i in np.where(ranks==1)[0])==
            set(r['recipe_id'] for r in pareto_keep(rows,epsilon)),
            'Pareto rank=1 differs from original Pareto keep policy.')
    return ranks


def optimizer_objective_components(recipe,initial,bounds,support,surrogate,
                                   desired,tstd,weights,regularization,support_penalty,
                                   predicted=None):
    """Recompute EXACT optimizer objective for any point (incl. post support repair).

    The original optimizer minimizes target + soft NN support + initial-movement
    penalty. Output CSVs include all THREE, so Module 4 can reproduce the loss.
    """
    pred=(np.asarray(predicted,float) if predicted is not None else
          surrogate.infer([recipe[c] for c in FEATURES]))
    target_errors=(pred-np.asarray(desired,float))/np.asarray(tstd,float)
    target_parts=np.asarray(weights,float)*np.square(target_errors)
    data_term=float(np.sum(target_parts))
    nearest=float(support.nearest(recipe))
    margin=0.85*support.threshold
    excursion=max(0.,(nearest-margin)/support.threshold)
    support_term=float(support_penalty*excursion**2)
    variable_names=list(bounds)
    if variable_names:
        lo=np.array([bounds[c][0] for c in variable_names],float)
        hi=np.array([bounds[c][1] for c in variable_names],float)
        start=np.clip(np.array([initial[c] for c in variable_names],float),lo,hi)
        end=np.array([recipe[c] for c in variable_names],float)
        movement=float(np.mean(np.square((end-start)/np.maximum(hi-lo,1e-12))))
    else:
        movement=0.0
    reg_term=float(regularization*movement)
    return {'objective_target_bending_weighted_squared':float(target_parts[0]),
            'objective_target_loi_weighted_squared':float(target_parts[1]),
            'objective_target_afs_weighted_squared':float(target_parts[2]),
            'objective_target_matching_weighted_squared':data_term,
            'objective_train_support_penalty':support_term,
            'objective_start_proximity_regularization':reg_term,
            'objective_l_bfgs_b_total':data_term+support_term+reg_term,
            'objective_support_nn_distance':nearest,
            'objective_start_movement_mean_squared':movement}


def export_six_module4_csvs(folder, lbfgsb_frame, pareto_frame, tstd, weights):
    """Write six clean Module 4 handoff CSVs, retaining the four original layouts.

    All values are sourced from THIS optimization run, not fixed examples.
    L-BFGS-B terms have been recomputed at the final selected (possibly
    Train-support-repaired) formulation using the same optimizer equations.
    """
    folder=Path(folder)/'Module4_6_CSVs'
    folder.mkdir(parents=True,exist_ok=True)
    # Reject unexpected stale CSVs rather than mixing two requests in one handoff.
    names=(
        '01_LBFGSB_Objective_Function.csv',
        '02_LBFGSB_Selected_Recipes.csv',
        '03_Pareto_Selected_Recipes.csv',
        '04_Pareto_Objective_Function.csv',
        '05_LBFGSB_Formulation_Process.csv',
        '06_Pareto_Formulation_Process.csv',
    )
    require(not any(p.suffix.lower()=='.csv' and p.name not in names
                    for p in folder.iterdir()),
            'Module4_6_CSVs contains an unexpected CSV; refusing a mixed handoff.')
    require(not lbfgsb_frame.empty and not pareto_frame.empty,
            'Module 4 requires selected L-BFGS-B and Pareto recipes.')
    require(lbfgsb_frame['recipe_id'].is_unique and pareto_frame['recipe_id'].is_unique,
            'Module 4 recipe IDs must be unique.')
    require(set(pareto_frame.recipe_id).issubset(set(lbfgsb_frame.recipe_id)),
            'Module 4 Pareto recipes must be a subset of L-BFGS-B selected recipes.')
    tstd=np.asarray(tstd,dtype=float).reshape(3)
    weights=np.asarray(weights,dtype=float).reshape(3)
    require(np.isfinite(tstd).all() and (tstd>0).all() and
            np.isfinite(weights).all() and (weights>0).all(),
            'Invalid fitted Train target SD / optimization weights.')
    required={
        'recipe_id','source_profile',*FEATURES,
        *('desired_'+t for t in TARGETS),
        *('predicted_'+t for t in TARGETS),
        'objective_target_bending_weighted_squared',
        'objective_target_loi_weighted_squared',
        'objective_target_afs_weighted_squared',
        'objective_target_matching_weighted_squared',
        'objective_train_support_penalty',
        'objective_start_proximity_regularization',
        'objective_l_bfgs_b_total',
        *('abs_normalized_'+t for t in TARGETS),
    }
    for kind,frame in [('L-BFGS-B',lbfgsb_frame),('Pareto',pareto_frame)]:
        missing=required-set(frame.columns)
        require(not missing,f'{kind} is missing columns for the six Module 4 CSVs: {sorted(missing)}')
        require(frame[list(required-{'recipe_id','source_profile'})].apply(
                    pd.to_numeric,errors='coerce').notna().all().all(),
                f'{kind} has missing/non-numeric objective or feature values.')
        for _,r in frame.iterrows():
            require(tuple(int(r[f]) for f in FLAGS)==PROFILES[str(r['source_profile'])],
                    f'{kind}: source-profile flags changed for {r["recipe_id"]}.')

    # Same recipe means identical source profile, all encoded values and properties.
    all_by_id=lbfgsb_frame.set_index('recipe_id')
    for _,r in pareto_frame.iterrows():
        base=all_by_id.loc[r['recipe_id']]
        require(str(base['source_profile'])==str(r['source_profile']) and
                np.allclose(base[list(FEATURES)].to_numpy(float),
                            r[list(FEATURES)].to_numpy(float),atol=1e-10,rtol=0),
                f'Pareto changed the original formulation for {r["recipe_id"]}.')

    # FIRST: six requested desired/predicted properties, plus the saved fitted
    # target standard deviations, weights and each contribution for traceability.
    objective=pd.DataFrame(index=lbfgsb_frame.index)
    objective['Recipe_ID']=lbfgsb_frame['recipe_id']
    for label,target in zip(('Bending_MPa','LOI_pct','AFS_FN'),TARGETS):
        objective['Desired_'+label]=lbfgsb_frame['desired_'+target]
        objective['Predicted_'+label]=lbfgsb_frame['predicted_'+target]
    for i,label in enumerate(('Bending','LOI','AFS')):
        objective['Weight_'+label]=weights[i]
        objective['Train_SD_'+label]=tstd[i]
        objective[label+'_Weighted_Squared_Error']=weights[i]*np.square(
            (lbfgsb_frame['predicted_'+TARGETS[i]].to_numpy(float)-
             lbfgsb_frame['desired_'+TARGETS[i]].to_numpy(float))/tstd[i])
    objective['Property_Matching']=objective[
        ['Bending_Weighted_Squared_Error','LOI_Weighted_Squared_Error',
         'AFS_Weighted_Squared_Error']].sum(axis=1)
    objective['Train_Support_Penalty']=lbfgsb_frame['objective_train_support_penalty']
    objective['Regularization']=lbfgsb_frame['objective_start_proximity_regularization']
    objective['L_Total']=(objective['Property_Matching']+
                          objective['Train_Support_Penalty']+
                          objective['Regularization'])
    require(np.allclose(objective['Property_Matching'],
                        lbfgsb_frame['objective_target_matching_weighted_squared'],
                        atol=1e-9,rtol=1e-8) and
            np.allclose(objective['L_Total'],lbfgsb_frame['objective_l_bfgs_b_total'],
                        atol=1e-9,rtol=1e-8),
            'Module 4 L-BFGS-B formula is inconsistent with the optimizer audit.')

    # SECOND and THIRD: deliberately CLEAN formulation tables; the ordered
    # features already contain all three original missingness flags.
    recipe_columns=['Recipe_ID','Source_Profile',*FEATURES]
    def clean_recipe(frame):
        result=frame.loc[:,['recipe_id','source_profile',*FEATURES]].copy()
        result.columns=recipe_columns
        return result
    all_recipes=clean_recipe(lbfgsb_frame)
    pareto_recipes=clean_recipe(pareto_frame)

    # FOURTH: exactly three independent, Train-SD normalized absolute errors.
    pareto_objectives=pd.DataFrame({
        'Recipe_ID':pareto_frame['recipe_id'].to_numpy(),
        'f1_Bending_Error':np.abs(
            pareto_frame['predicted_'+TARGETS[0]].to_numpy(float)-
            pareto_frame['desired_'+TARGETS[0]].to_numpy(float))/tstd[0],
        'f2_LOI_Error':np.abs(
            pareto_frame['predicted_'+TARGETS[1]].to_numpy(float)-
            pareto_frame['desired_'+TARGETS[1]].to_numpy(float))/tstd[1],
        'f3_AFS_Error':np.abs(
            pareto_frame['predicted_'+TARGETS[2]].to_numpy(float)-
            pareto_frame['desired_'+TARGETS[2]].to_numpy(float))/tstd[2],
    },index=pareto_frame.index)
    for i,col in enumerate(('f1_Bending_Error','f2_LOI_Error','f3_AFS_Error')):
        require(np.allclose(pareto_objectives[col],
                            pareto_frame['abs_normalized_'+TARGETS[i]],
                            atol=1e-9,rtol=1e-8),
                f'Pareto independent objective mismatch: {col}.')

    # FIFTH and SIXTH: reader-friendly formulation/process columns.
    # Resin and sand family labels come directly from the original one-hot
    # features; NO re-prediction, extra optimization, or fabricated family.
    # Missingness flags remain explicit to distinguish source-fill encodings
    # from source-recorded values. An absent process value is NOT a lab setting.
    readable_columns=(
        'Recipe_ID','Source_Profile',
        'Sand_Family','Resin_Family',
        'Resin_pct','Hexa_pct_of_resin','Organic_Content_pct',
        'Has_Additive','Additive_pct_of_resin',
        'Calcium_Stearate_pct','Ca_Stearate_Missing_Flag',
        'Coating_Temperature_C','Coating_Temp_Missing_Flag',
        'Mixing_Capacity_kg','Cooling_Water_pct','Total_Liquid_pct',
        'STCA_Mixing_Time_s','STCA_Mixing_Stages',
        'Factory_Process_Missing_Flag',
        'Sand_Sphericity','Novolac_Share_of_Resin','Raw_Sand_GFN','Raw_Sand_GFN_Missing_Flag',
    )
    def formulation_process(frame):
        res=[]
        for _,r in frame.iterrows():
            resin_onehot=np.asarray([r[c] for c in RESIN],dtype=float)
            sand_onehot=np.asarray([r[c] for c in SAND],dtype=float)
            require(np.isin(resin_onehot,[0.,1.]).all() and resin_onehot.sum()==1,
                    f'Invalid resin family for {r["recipe_id"]}.')
            require(np.isin(sand_onehot,[0.,1.]).all() and sand_onehot.sum()==1,
                    f'Invalid sand family for {r["recipe_id"]}.')
            res.append((
                str(r['recipe_id']),str(r['source_profile']),
                SAND[int(sand_onehot.argmax())].removeprefix('sand_family_'),
                RESIN[int(resin_onehot.argmax())].removeprefix('resin_family_'),
                float(r['resin_pct']),float(r['hexa_pct_of_resin']),
                float(r['organic_content_pct']),int(r['has_additive']),
                float(r['additive_pct_of_resin']),float(r['ca_stearate_pct']),
                int(r['ca_stearate_missing']),float(r['coating_temp_C']),
                int(r['coating_temp_missing']),float(r['mixing_capacity_kg']),
                float(r['cooling_water_pct']),float(r['total_liquid_pct']),
                float(r['stca_mixing_time_s']),int(r['stca_mixing_stages']),
                int(r['factory_process_missing']),
                float(r['sand_sphericity']),float(r['novolac_share']),float(r['raw_sand_gfn']),int(r['raw_sand_gfn_missing']),
            ))
        return pd.DataFrame(res,columns=readable_columns)
    lbfgsb_readable=formulation_process(lbfgsb_frame)
    pareto_readable=formulation_process(pareto_frame)
    require(set(pareto_readable.Recipe_ID)<=set(lbfgsb_readable.Recipe_ID),
            'Readable Pareto contains non-L-BFGS-B recipes.')
    # The readable Pareto row is exactly the same as its L-BFGS-B source row.
    original_readable=lbfgsb_readable.set_index('Recipe_ID')
    for _,r in pareto_readable.iterrows():
        base=original_readable.loc[r['Recipe_ID']]
        require(all((a==b) or (isinstance(a,(int,float,np.number)) and
                                  isinstance(b,(int,float,np.number)) and
                                  np.isclose(a,b,rtol=0,atol=1e-10))
                    for a,b in zip(base.to_list(),r.iloc[1:].to_list())),
                f'Readable Pareto formulation differs for {r["Recipe_ID"]}.')

    for name,frame in zip(names,(objective,all_recipes,pareto_recipes,pareto_objectives,
                                 lbfgsb_readable,pareto_readable)):
        frame.to_csv(folder/name,index=False,float_format='%.15g')
    require(len(list(folder.glob('*.csv')))==6,
            'Module 4 handoff folder must contain exactly six CSV files.')
    return folder


def reforward_saved_recipes(frame, surrogate, label):
    """Fresh saved-Forward inference for all final recipe rows, never retrain.

    Cross-check with the predictions used for optimization/Pareto. Both must be
    based on exactly the same saved Forward checkpoint and recipe features.
    """
    require(len(frame)>0 and frame['recipe_id'].is_unique,
            f'{label}: no recipes or duplicate IDs for Forward recheck.')
    fresh=np.asarray(surrogate.infer_many(frame.loc[:,FEATURES].to_numpy(float)),float)
    previous=frame.loc[:,['predicted_'+t for t in TARGETS]].to_numpy(float)
    require(fresh.shape==previous.shape and np.isfinite(fresh).all(),
            f'{label}: Forward recheck returned invalid properties.')
    require(np.allclose(fresh,previous,rtol=1e-8,atol=2e-5),
            f'{label}: fresh Forward prediction disagrees with optimized saved result; STOP.')
    return fresh


def module4_objective_table(frame, tstd, weights, train_min, train_max):
    """Auditable handoff with target, optimizer and Pareto objectives."""
    columns=['recipe_id','model_type','forward_model','reverse_model','reverse_seed',
             'source_profile',*FLAGS,*FEATURES,
             *['desired_'+t for t in TARGETS],
             *['predicted_'+t for t in TARGETS],
             *['error_'+t for t in TARGETS],
             'optimization_converged','train_support_projection_applied',
             'train_nn_p95_support_pass', 'passes_predicted_train_range',
             'passes_per_property_quality_gate',
             'weighted_normalized_squared_error',
             'objective_target_bending_weighted_squared',
             'objective_target_loi_weighted_squared',
             'objective_target_afs_weighted_squared',
             'objective_target_matching_weighted_squared',
             'objective_train_support_penalty',
             'objective_start_proximity_regularization',
             'objective_l_bfgs_b_total',
             'objective_l_bfgs_b_total_before_support_repair',
             *['objective_pareto_'+t+'_normalized_abs' for t in TARGETS],
             'pareto_front_rank_global','pareto_global_front_1',
             'pareto_within_source_front_1','pareto_dominated_alternative',
             'quality_gate_limit_train_sd','max_property_train_sd_error',
             'source_encoding_not_measured','experimentally_validated']
    table=frame.copy()
    for t in TARGETS:
        table['objective_pareto_'+t+'_normalized_abs']=table['abs_normalized_'+t]
    table['source_flags_valid']=table.apply(lambda r:tuple(int(r[f]) for f in FLAGS)==
               PROFILES[r['source_profile']],axis=1)
    table['module4_objective_values_train_only']=True
    table['module4_predictions_are_experimental']=False
    return table.loc[:,list(dict.fromkeys(columns+['source_flags_valid',
                   'module4_objective_values_train_only',
                   'module4_predictions_are_experimental']))].copy()


def objective_function_definitions(weights,tstd,train_min,train_max,epsilon,
                                    regularization,support_penalty,quality_limit):
    """Reproducible formula documentation supplied to Module 4 as CSV."""
    rows=[]
    for i,(label,target) in enumerate(zip(('Bending','LOI','AFS'),TARGETS)):
        rows.append({'stage':'L-BFGS-B','term':f'weighted_squared_{label}',
            'csv_column':('objective_target_bending_weighted_squared',
                          'objective_target_loi_weighted_squared',
                          'objective_target_afs_weighted_squared')[i],
            'formula':f'w_{i+1}*((predicted_{target}-desired_{target})/TrainSD_{target})^2',
            'parameter':f'weight={weights[i]:.12g};TrainSD={tstd[i]:.12g}',
            'meaning':'Minimize prediction mismatch; dimensionless.'})
        rows.append({'stage':'Pareto','term':f'objective_{label}',
            'csv_column':'objective_pareto_'+target+'_normalized_abs',
            'formula':f'abs(predicted_{target}-desired_{target})/TrainSD_{target}',
            'parameter':f'TrainSD={tstd[i]:.12g}',
            'meaning':'Independent normalized absolute-error objective; minimize.'})
    rows.extend([
        {'stage':'L-BFGS-B','term':'target_matching','csv_column':'objective_target_matching_weighted_squared',
         'formula':'sum_i(w_i*((pred_i-target_i)/TrainSD_i)^2)',
         'parameter':str(list(map(float,weights))),'meaning':'Three weighted squared terms sum.'},
        {'stage':'L-BFGS-B','term':'Train_NN_support','csv_column':'objective_train_support_penalty',
         'formula':'support_penalty*max(0,(nearest_distance-0.85*profile_NN_threshold)/profile_NN_threshold)^2',
         'parameter':f'support_penalty={support_penalty:g}',
         'meaning':'Soft Train-supported nearest-neighbor region penalty.'},
        {'stage':'L-BFGS-B','term':'start_proximity','csv_column':'objective_start_proximity_regularization',
         'formula':'regularization*mean_j(((z_final_j-z_start_j)/(Train_profile_max_j-Train_profile_min_j))^2)',
         'parameter':f'regularization={regularization:g}',
         'meaning':'Avoid unnecessary continuous-variable movement.'},
        {'stage':'L-BFGS-B','term':'TOTAL','csv_column':'objective_l_bfgs_b_total',
         'formula':'target_matching + Train_NN_support + start_proximity',
         'parameter':'dimensionless','meaning':'Actual gradient-based scalar objective evaluated on final (possibly support-repaired) recipe.'},
        {'stage':'Pareto','term':'Nondominated_rank','csv_column':'pareto_front_rank_global',
         'formula':'b_i=floor((f_i+1e-12)/epsilon) for i=1,2,3; nondominated sorting of 3D buckets',
         'parameter':f'epsilon={epsilon:g} TrainSD units',
         'meaning':'Vector-based dominance, not one summed scalar. Rank 1 is the true global front; rank 2+ dominated.'},
        {'stage':'Selection','term':'per_property_quality_gate',
         'csv_column':'passes_per_property_quality_gate',
         'formula':'all_i(abs(pred_i-target_i)/TrainSD_i <= quality_limit)',
         'parameter':f'quality_limit={quality_limit:g} TrainSD units',
         'meaning':'Research heuristic, NOT approved manufacturing tolerance.'},
        {'stage':'Selection','term':'predicted_Train_range_gate',
         'csv_column':'passes_predicted_train_range',
         'formula':'all_i(Train_target_min_i <= predicted_i <= Train_target_max_i)',
         'parameter':f'TrainMin={list(map(float,train_min))};TrainMax={list(map(float,train_max))}',
         'meaning':'No output extrapolation outside Train target marginals in selected final recommendations.'},
    ])
    return pd.DataFrame(rows)


def result_frame(rows, desired):
    items=[]
    for r in rows:
        d={k:v for k,v in r.items() if not k.startswith('_')}
        for c,t in zip(('bending','loi','afs'),TARGETS):
            d['desired_'+t]=float(desired[TARGETS.index(t)])
        items.append(d)
    return pd.DataFrame(items)


