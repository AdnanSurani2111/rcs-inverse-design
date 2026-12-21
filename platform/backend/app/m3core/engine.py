"""Module 3 engine: pure, testable functions; factory/literature data treated together.

No physical/lab approval is ever inferred from a model prediction or an observed
range. KS/ISO/ASTM mapping never fabricates a directly applicable method.
"""
from __future__ import annotations
from datetime import datetime, timezone
import io
import ast
import json
import math
import statistics
from typing import Any
import pandas as pd

VERSION = '1.4-doe-feedback'
COMPONENTS = [
    'resin_pct','hexa_pct_of_resin','organic_content_pct','additive_pct_of_resin',
    'ca_stearate_pct','ca_stearate_missing','has_additive',
    'resin_family_novolac','resin_family_resole',
    'resin_family_novolac_resole_blend','resin_family_phenolic_furan',
    'sand_family_silica','sand_family_silica_slag_ceramic_blend',
    'sand_family_synthetic_spherical','sand_family_reclaimed',
]
PROCESS = [
    'coating_temp_C','coating_temp_missing','mixing_capacity_kg','cooling_water_pct',
    'total_liquid_pct','stca_mixing_time_s','stca_mixing_stages','factory_process_missing',
]
TARGETS = ['bending_strength_MPa','loi_pct','afs_fn']
RESIN_FLAGS = [c for c in COMPONENTS if c.startswith('resin_family_')]
SAND_FLAGS = [c for c in COMPONENTS if c.startswith('sand_family_')]
PREDICTED = {x:f'surrogate_after_{x}' for x in TARGETS}
DESIRED = {x:f'desired_{x}' for x in TARGETS}
REQUIRED_RECIPE = ['candidate_id', *COMPONENTS, *PROCESS, *PREDICTED.values()]
DISPLAY_NAMES = {
  'bending_strength_MPa':'Bending strength (MPa)',
  'loi_pct':'Loss on ignition (LOI, %)',
  'afs_fn':'Grain fineness (AFS FN)',
}
# Numeric inputs compared with the historical reference range. Outside = FAIL.
RANGE_CHECKED = ('resin_pct','hexa_pct_of_resin','additive_pct_of_resin','ca_stearate_pct',
                 'coating_temp_C','mixing_capacity_kg','cooling_water_pct',
                 'total_liquid_pct','stca_mixing_time_s')
# Upstream Module 2 audit fields: an explicit False is a FAIL.
UPSTREAM_FAIL_FLAGS = {
    'optimization_converged':'Module 2 optimizer did not converge.',
    'train_supported_discrete_combo':'Material-category combination is outside the Module 2 training support.',
    'train_nn_p95_support_pass':'Candidate is outside the Module 2 nearest-neighbour training support.',
    'within_train_bounds_pass':'Candidate is outside the Module 2 training-domain bounds.',
}


# Missing-data flags of the original data: flag=1 means the source value was missing
# and a numerical value was filled in. Each flag covers these recipe fields.
IMPUTATION_FLAGS = {
    'ca_stearate_missing': ('ca_stearate_pct',),
    'coating_temp_missing': ('coating_temp_C',),
    'factory_process_missing': ('mixing_capacity_kg','cooling_water_pct','total_liquid_pct',
                                'stca_mixing_time_s','stca_mixing_stages'),
}
FLAG_ORDER = ('ca_stearate_missing','coating_temp_missing','factory_process_missing')
# Source profiles of the original data (Ca flag, Temperature flag, Process flag).
SOURCE_PROFILES = {
    'Factory': (1,1,0),
    'Literature_A': (0,0,1),
    'Literature_B': (1,0,1),
    'Literature_C': (0,1,1),
}
FILL_TOLERANCE = 1e-4
# Optimizer numbers drift slightly, so protocol limits get a small tolerance:
# 2 % of the field's full span in the original data (e.g. hexa 0–22.66 % -> ±0.45).
BOUNDARY_TOLERANCE_FRACTION = 0.02
# Inverse design: the forward prediction must reach the requested target within this
# relative tolerance for every property.
TARGET_TOLERANCE_PCT = {'bending_strength_MPa':5.0,'loi_pct':5.0,'afs_fn':5.0}
LOW_DATA_FAMILY_ROWS = 10
# Tolerance profile per input module. Module 2 (inverse-design L-BFGS-B / Pareto recipes)
# is relaxed: boundaries ±5 % of the data span, and a prediction counts as reaching the
# target when it is within half a standard deviation of that property in the original
# data. Chemistry (resin-family hexa rule, source profiles, structure) is never relaxed
# beyond the boundary tolerance, so out-of-the-box recipes still fail.
VALIDATION_PROFILES = {
    'Module 2': {'boundary_fraction':0.05, 'target_sd_fraction':0.5, 'target_pct':None},
    'Module 4': {'boundary_fraction':BOUNDARY_TOLERANCE_FRACTION, 'target_sd_fraction':None, 'target_pct':TARGET_TOLERANCE_PCT},
}


def validation_profile(candidate:dict|None)->dict:
    return VALIDATION_PROFILES.get((candidate or {}).get('input_module'),VALIDATION_PROFILES['Module 4'])


def boundary_tolerance(reference:pd.DataFrame, field:str, fraction:float|None=None)->float:
    if reference is None or field not in getattr(reference,'columns',[]):
        return 0.0
    s=pd.to_numeric(reference[field],errors='coerce').dropna()
    fraction=BOUNDARY_TOLERANCE_FRACTION if fraction is None else fraction
    return float((s.max()-s.min())*fraction) if len(s) else 0.0


def target_check(candidate:dict, reference:pd.DataFrame|None=None)->tuple[list[str],list[str]]:
    """(errors, notes): does each predicted property reach the requested target?"""
    errors,notes=[],[]
    profile=validation_profile(candidate)
    for key in TARGETS:
        target=number(candidate.get('desired',{}).get(key)); pred=number(candidate.get('predicted',{}).get(key))
        if target is None or pred is None or target==0:
            notes.append(f'{DISPLAY_NAMES[key]}: no requested target to compare with.')
            continue
        diff=abs(pred-target); pct=diff/abs(target)*100
        sd_frac=profile['target_sd_fraction']
        if sd_frac and reference is not None and key in getattr(reference,'columns',[]):
            limit=float(pd.to_numeric(reference[key],errors='coerce').std())*sd_frac
            if diff>limit:
                errors.append(f'Target check: {DISPLAY_NAMES[key]} predicted {pred:.4g} vs requested {target:.4g} '
                              f'= {diff:.3g} off (allowed ±{limit:.3g}, half the spread of the original data).')
        else:
            limit=(profile['target_pct'] or TARGET_TOLERANCE_PCT)[key]
            if pct>limit:
                errors.append(f'Target check: {DISPLAY_NAMES[key]} predicted {pred:.4g} vs requested {target:.4g} '
                              f'= {pct:.1f} % off (allowed ±{limit:g} %).')
    return errors,notes


def flag_tuple(model_inputs:dict):
    values=tuple(number(model_inputs.get(f)) for f in FLAG_ORDER)
    return None if any(v not in (0,1) for v in values) else tuple(int(v) for v in values)


def source_profile(model_inputs:dict)->str|None:
    """Name of the original-data source profile that matches the recipe's flags."""
    flags=flag_tuple(model_inputs)
    return next((name for name,combo in SOURCE_PROFILES.items() if combo==flags),None)


def reference_rules(reference:pd.DataFrame)->dict:
    """Profiles, fill values and measured-only boundaries learned from the original data."""
    has_flags=all(f in reference.columns for f in FLAG_ORDER)
    profiles={}
    fills={}
    if has_flags and len(reference):
        flags=reference[list(FLAG_ORDER)].apply(pd.to_numeric,errors='coerce')
        present={tuple(int(x) for x in row) for row in flags.dropna().itertuples(index=False)}
        profiles={name:combo for name,combo in SOURCE_PROFILES.items() if combo in present}
        for flag,fields in IMPUTATION_FLAGS.items():
            imputed=reference[pd.to_numeric(reference[flag],errors='coerce')==1]
            for field in fields:
                if field in imputed.columns:
                    vals=sorted(set(pd.to_numeric(imputed[field],errors='coerce').dropna().round(10)))
                    if vals: fills[field]=vals
    return {'has_flags':has_flags and bool(profiles),'profiles':profiles,'fills':fills}


def candidate_changed(saved_candidate:dict|None, candidate:dict)->bool:
    """True when a saved protocol no longer describes the current CSV recipe."""
    if not saved_candidate:
        return False
    return any(as_python(saved_candidate.get(k))!=as_python(candidate.get(k))
               for k in ('model_inputs','predicted','desired'))


def confirmed_imputations(lab_plan:dict|None)->dict:
    """Which imputed source values have been replaced by recorded lab-plan values."""
    plan=lab_plan or {}
    ca=number(plan.get('ca_stearate_pct'))
    temp=number(plan.get('coating_temp_C'))
    mix=number(plan.get('stca_mixing_time_s'))
    return {
        'ca_stearate':ca is not None and ca>=0 and plan.get('ca_stearate_basis') in ('dry_sand','resin'),
        'coating_temp':temp is not None and temp>=0,
        'factory_process':(mix is not None and mix>=0
                           and isinstance(plan.get('mixing_schedule'),str) and bool(plan['mixing_schedule'].strip())),
    }
LAB_PLAN_FIELDS = {
    'factory_source':'Factory contact / SOP reference for confirmed settings',
    'sand_grade':'Sand grade / supplier specification selected for the AFS target',
    'mixing_unit_evidence':'Confirmation of source mixing-time unit and stage meaning',
    'mixing_schedule':'Lab mixer size, stages, durations and scale-down justification',
    'liquid_plan':'Cooling water and total liquid: percentage bases, amounts and addition schedule',
    'heating_charge_order':'Sand heating and resin / hexa / water / stearate charge order',
    'curing_conditioning':'Specimen geometry, heat curing and subsequent conditioning settings',
    'ca_stearate_basis':'Confirmed stearate percentage basis (dry_sand or resin)',
}


def lab_plan_blockers(protocol:dict)->list[str]:
    plan=protocol.get('lab_plan',{})
    issues=[f'Lab plan requires: {label}.' for key,label in LAB_PLAN_FIELDS.items()
            if not isinstance(plan.get(key),str) or not plan[key].strip()]
    for key in ('ca_stearate_pct','coating_temp_C','stca_mixing_time_s'):
        value=number(plan.get(key))
        if value is None or value<0:
            issues.append(f'Lab plan requires a confirmed nonnegative {key}.')
    if plan.get('ca_stearate_basis') not in ('dry_sand','resin'):
        issues.append('Confirmed stearate basis must be dry_sand or resin.')
    if number(protocol['candidate']['model_inputs'].get('additive_pct_of_resin'),0)>0 and not protocol.get('additive_identity'):
        issues.append('Additional additive identity / grade is required.')
    return issues


def timestamp() -> str:
    return datetime.now(timezone.utc).isoformat(timespec='seconds')


def as_python(value: Any) -> Any:
    if value is None:
        return None
    if isinstance(value, dict):
        return {str(k):as_python(v) for k,v in value.items()}
    if isinstance(value, (list,tuple)):
        return [as_python(x) for x in value]
    if hasattr(value,'item'):
        try: return as_python(value.item())
        except (ValueError, TypeError): pass
    if isinstance(value,float) and (math.isnan(value) or math.isinf(value)):
        return None
    if isinstance(value, (str,int,float,bool)):
        return value
    return str(value)


def number(v, default=None):
    if isinstance(v, bool):
        return None
    try:
        x=float(v)
        return x if math.isfinite(x) else default
    except (TypeError,ValueError):
        return default


def boolean(v):
    if isinstance(v,bool): return v
    if isinstance(v,(int,float)) and v in (0,1): return bool(v)
    if isinstance(v,str):
        s=v.strip().lower()
        if s in {'true','1','yes','approved'}: return True
        if s in {'false','0','no','pending'}: return False
    return None


def read_csv(content_or_path) -> pd.DataFrame:
    if isinstance(content_or_path,(bytes,bytearray)):
        data=pd.read_csv(io.BytesIO(content_or_path))
    else:
        data=pd.read_csv(content_or_path)
    if not len(data): raise ValueError('The CSV contains no records.')
    if data.columns.duplicated().any(): raise ValueError('Duplicate column names in CSV.')
    return data


def normalize_recommendations(data:pd.DataFrame)->pd.DataFrame:
    """Accept Module 2 L-BFGS-B/Pareto or Module 4 DOE recipes.

    Never change original composition, process values or missingness flags.
    An adapter *adds* prediction aliases to DOE copies for internal use.
    """
    out=data.copy()
    if 'candidate_id' not in out.columns and 'recipe_id' in out.columns:
        out['candidate_id']=out['recipe_id']
    for target in TARGETS:
        dest=f'surrogate_after_{target}'
        source=f'predicted_{target}'
        if dest not in out.columns and source in out.columns:
            out[dest]=out[source]
    doe_predictions={
      'bending_strength_MPa':'bending_strength_MPa_pred_mean',
      'loi_pct':'loi_pct_pred_mean',
      'afs_fn':'afs_fn_pred_mean',
    }
    for target, source in doe_predictions.items():
        dest=f'surrogate_after_{target}'
        if dest not in out.columns and source in out.columns:
            out[dest]=out[source]
    if 'doe_id' in out.columns:
        if out['doe_id'].isna().any() or out['doe_id'].astype(str).str.strip().eq('').any():
            raise ValueError('Every DOE row requires a doe_id.')
        if 'source_candidate_id' not in out.columns:
            out['source_candidate_id']=out.get('candidate_id',out['doe_id'])
        out['candidate_id']=out['doe_id']
    return out


def validate_inputs(recommendations:pd.DataFrame, reference:pd.DataFrame):
    missing=[c for c in REQUIRED_RECIPE if c not in recommendations.columns]
    if missing: raise ValueError('Recommendation CSV is missing: '+', '.join(missing))
    if 'candidate_id' in recommendations and recommendations['candidate_id'].duplicated().any():
        raise ValueError('candidate_id must be unique in recommendation CSV.')
    if recommendations['candidate_id'].isna().any() or recommendations['candidate_id'].astype(str).str.strip().eq('').any():
        raise ValueError('Every recipe requires a nonblank candidate_id or recipe_id.')
    if 'resin_pct' not in reference or 'hexa_pct_of_resin' not in reference:
        raise ValueError('Reference CSV needs resin_pct and hexa_pct_of_resin.')
    return True


def ref_ranges(reference:pd.DataFrame)->dict:
    """Boundaries of the ORIGINAL data. For a field covered by a missing-data flag,
    only rows where that flag is 0 (real, not filled-in values) define the boundary."""
    cols=[c for c in (*COMPONENTS,*PROCESS) if c in reference.columns and c not in
          ('ca_stearate_missing','has_additive','coating_temp_missing','factory_process_missing',
           *RESIN_FLAGS,*SAND_FLAGS)]
    field_flag={field:flag for flag,fields in IMPUTATION_FLAGS.items() for field in fields}
    output={}
    for col in cols:
        rows=reference
        flag=field_flag.get(col)
        if flag and flag in reference.columns:
            rows=reference[pd.to_numeric(reference[flag],errors='coerce')==0]
        s=pd.to_numeric(rows[col], errors='coerce').dropna()
        if len(s): output[col]={'min':float(s.min()),'max':float(s.max()),'median':float(s.median()),
                                'basis':'measured rows only (flag = 0)' if flag else 'all rows'}
    return output


def candidate_record(row: dict)->dict:
    row=as_python(row)
    desired={k:row.get(v) for k,v in DESIRED.items()}
    try:
        request=ast.literal_eval(str(row.get('request','{}')))
        if isinstance(request,dict):
            desired={k:number(desired[k],number(request.get(k))) for k in TARGETS}
    except (ValueError,SyntaxError):
        pass
    original=dict(row)
    if 'source_candidate_id' in original:
        original['candidate_id']=original.pop('source_candidate_id')
    return {
      'candidate_id':str(row.get('doe_id') or row.get('candidate_id','')),
      'source_candidate_id':original.get('candidate_id'),
      'input_module':'Module 4' if row.get('doe_id') else 'Module 2',
      'recipe_id':row.get('recipe_id'),
      'request_id':row.get('request_id',row.get('request')), 'reverse_model':row.get('reverse_model',row.get('prediction_source')),
      'doe_id':row.get('doe_id'),'source_approved_for_lab':boolean(row.get('source_approved_for_lab',row.get('approved_for_lab'))),
      'imported_approved_for_lab':boolean(row.get('approved_for_lab')),
      'pareto_rank_global':row.get('pareto_rank_global'),
      'model_inputs':{k:row.get(k) for k in (*COMPONENTS,*PROCESS)},
      'predicted':{k:row.get(v) for k,v in PREDICTED.items()},
      'desired':desired,
      'audit':{k:row.get(k) for k in
          ('organic_equation_pass','structural_audit_pass','within_train_bounds_pass',
           'physical_bounds_approved','process_dependencies_approved','violations',
           'pareto_physical_status','candidate_status','optimization_converged',
           'train_supported_discrete_combo','train_nn_p95_support_pass',
           'source_encoding_not_measured','experimentally_validated')},
      'original_csv_row':original,
    }


def screen_recipe(candidate:dict, reference:pd.DataFrame, lab_plan:dict|None=None,
                  additive_identity:str|None=None)->dict:
    """ONE rule set for every software check (GUI, batch table, decide_csv, store).

    Strict policy: anything that is not confirmed is a FAIL, not a warning.
    `lab_plan` / `additive_identity` let a saved protocol confirm imputed values.
    """
    r=candidate['model_inputs']; errors=[]; reviews=[]; informative=[]
    for label, flags in [('resin',RESIN_FLAGS),('sand',SAND_FLAGS)]:
        bits=[number(r.get(k)) for k in flags]
        if any(bit not in (0,1) for bit in bits) or sum(bits)!=1:
            errors.append(f'{label} one-hot flags must have exactly one active category.')
    for k in ('resin_pct','hexa_pct_of_resin','organic_content_pct','additive_pct_of_resin','ca_stearate_pct',
              'coating_temp_C','mixing_capacity_kg','cooling_water_pct','total_liquid_pct','stca_mixing_time_s'):
        v=number(r.get(k))
        if v is None or v<0:
            errors.append(f'{k} must be a finite nonnegative number.')
    for k in ('has_additive','ca_stearate_missing','coating_temp_missing','factory_process_missing'):
        if number(r.get(k)) not in (0,1): errors.append(f'{k} must be 0 or 1.')
    stages=number(r.get('stca_mixing_stages'))
    if stages is None or stages not in (1,2): errors.append('stca_mixing_stages must be 1 or 2.')
    resin=number(r.get('resin_pct')); hexa=number(r.get('hexa_pct_of_resin'))
    derived=(resin*(1+hexa/100)) if resin is not None and hexa is not None else None
    organic=number(r.get('organic_content_pct'))
    if derived is not None and organic is not None and abs(derived-organic)>0.005:
        errors.append(f'Organic-content equation failed: reported {organic:.5f}%, calculated {derived:.5f}%.')
    additive=number(r.get('additive_pct_of_resin')); indicator=number(r.get('has_additive'))
    if additive is not None and indicator in (0,1) and int(additive>0)!=indicator:
        errors.append('has_additive indicator disagrees with additive percentage.')
    cool=number(r.get('cooling_water_pct')); total=number(r.get('total_liquid_pct'))
    if cool is not None and total is not None and cool>total+1e-6:
        errors.append('Cooling-water percentage cannot exceed total-liquid percentage.')
    audit=candidate.get('audit',{})
    if boolean(audit.get('structural_audit_pass')) is False:
        errors.append('Module 2 structural audit failed; review upstream candidate.')
    for flag, message in UPSTREAM_FAIL_FLAGS.items():
        if boolean(audit.get(flag)) is False:
            errors.append(message)
    if boolean(audit.get('source_encoding_not_measured')) is True:
        informative.append('Module 2 source-profile values are encoded inputs, not measured laboratory values.')
    # Missing-data flags checked against the ORIGINAL data (strict: FAIL, not warning).
    rules=reference_rules(reference)
    flags=flag_tuple(r)
    imputed_fields=set()
    if rules['has_flags'] and flags is not None:
        profile=next((n for n,c in rules['profiles'].items() if c==flags),None)
        if profile is None:
            known=', '.join(f'{n} {c[0]}-{c[1]}-{c[2]}' for n,c in rules['profiles'].items())
            errors.append(f'Flag combination Ca-Temperature-Process = {flags[0]}-{flags[1]}-{flags[2]} '
                          f'does not match any source profile of the original data ({known}).')
        else:
            informative.append(f'Source profile: {profile} (flags {flags[0]}-{flags[1]}-{flags[2]}).')
        for flag,fields in IMPUTATION_FLAGS.items():
            if number(r.get(flag))!=1:
                continue
            for field in fields:
                imputed_fields.add(field)
                allowed=rules['fills'].get(field)
                val=number(r.get(field))
                if allowed and val is not None and not any(abs(val-a)<=FILL_TOLERANCE for a in allowed):
                    errors.append(f'{field}={val:.6g} but {flag}=1: a filled-in value in the original data '
                                  f'must be {" or ".join(f"{a:.6g}" for a in allowed)}.')
    # Measured (flag = 0) values must stay inside the boundaries of the original data.
    bounds=ref_ranges(reference)
    for k in RANGE_CHECKED:
        if k in imputed_fields:
            continue
        val=number(r.get(k)); b=bounds.get(k)
        tol=boundary_tolerance(reference,k,validation_profile(candidate)['boundary_fraction'])
        if val is not None and b and not b['min']-tol-1e-7<=val<=b['max']+tol+1e-7:
            errors.append(f'{k}={val:.4g} is outside the original-data boundary '
                          f'[{b["min"]:.4g}, {b["max"]:.4g}] ± {tol:.3g} tolerance ({b["basis"]}).')
    if imputed_fields:
        informative.append('Filled-in values ('+', '.join(sorted(imputed_fields))+') follow the source profile the model '
                           'learned; they are not real settings — the lab decides them later.')
    # (c) Inverse design: predicted properties must reach the requested targets.
    t_errors,t_notes=target_check(candidate,reference)
    errors.extend(t_errors); informative.extend(t_notes)
    if additive is not None and additive>0 and not str(additive_identity or '').strip():
        # The model only predicts the amount, never the identity: a later-stage item, not a software FAIL.
        reviews.append('Additional additive is used; its identity / grade is decided at the company / lab stage.')
    # Resin-family protocol (hexa rule, resin–sand combination) from the original data.
    from .families import family_checks
    fam_errors, fam_notes = family_checks(r, reference, validation_profile(candidate)['boundary_fraction'])
    errors.extend(fam_errors); informative.extend(fam_notes)
    # Pending upstream approvals are an EXPERT item: a missing column is not a failure.
    if boolean(audit.get('physical_bounds_approved')) is not True:
        reviews.append('Module 2 physical/material approval is pending.')
    if boolean(audit.get('process_dependencies_approved')) is not True:
        reviews.append('Module 2 process-dependency approval is pending.')
    informative.append('Reference records treated as a single dataset.')
    return {
      'status':'HOLD_STRUCTURAL_INVALID' if errors else 'PENDING_EXPERT_REVIEW',
      'hard_errors':errors,'review_flags':reviews,'notes':informative,
      'calculated_organic_content_pct':derived,
      'within_reference_range_automatically_approved':False,
      'eligible_for_expert_review':not bool(errors),
      'eligible_for_lab_use':False,
    }


def generate_protocol(candidate:dict, reference:pd.DataFrame, batch_sand_kg:float=1.0,
                      additive_identity:str='', operator_notes:str='', revision:int=1,
                      lab_plan:dict|None=None)->dict:
    if number(batch_sand_kg) is None or batch_sand_kg<=0:
        raise ValueError('Dry sand batch mass must be greater than zero.')
    plan=as_python(lab_plan or {})
    screen=screen_recipe(candidate,reference,plan,additive_identity)
    r=candidate['model_inputs']; sand_g=float(batch_sand_kg)*1000
    resin_g=sand_g*number(r.get('resin_pct'),0)/100
    hexa_g=resin_g*number(r.get('hexa_pct_of_resin'),0)/100
    add_g=resin_g*number(r.get('additive_pct_of_resin'),0)/100
    ca_g=sand_g*number(r.get('ca_stearate_pct'),0)/100
    if number(r.get('ca_stearate_missing'))==1:
        ca_g=None  # never weigh an imputed placeholder
    screen['notes'].extend([
        'stca_mixing_time_s is stored in seconds; do not reinterpret it as minutes.',
        'Choose and document the sand grade and lot for the AFS FN target.',
        'Heating, charge order, cooling-water basis and curing conditions are recorded by the lab team; none are assumed.',
    ])
    if candidate.get('imported_approved_for_lab') is True:
        screen['review_flags'].append('Imported approved_for_lab=True is a source claim only; independent expert authorization is still required.')
    resin_types=[x.removeprefix('resin_family_') for x in RESIN_FLAGS if number(r.get(x))==1]
    sand_types=[x.removeprefix('sand_family_') for x in SAND_FLAGS if number(r.get(x))==1]
    from .families import family_steps
    fam=family_steps(resin_types[0] if len(resin_types)==1 else None)
    steps=[
      {'step':1,'stage':'Identity and eligibility','instruction':'Confirm formulation ID, resin/sand grades and lot numbers; resolve all structural errors before lab release.'},
      {'step':2,'stage':'Weighing worksheet','instruction':'Record dry-sand batch mass and compute ingredient masses using documented % denominators. Confirm actual material grades.'},
      {'step':3,'stage':'Safety and equipment','instruction':'Expert verifies safety procedures, trained personnel, ventilation, dust and heated-resin handling controls.'},
      {'step':4,'stage':'Coating and mixing plan'+(f' — {fam["name"]}' if fam else ''),
       'instruction':(fam['coating']+' ' if fam else '')+'Use the proposed process values (coating temperature, liquid, mixing time and stages) as the starting plan.'},
      {'step':5,'stage':'Specimen preparation and curing'+(f' — {fam["name"]}' if fam else ''),
       'instruction':(fam['curing']+' ' if fam else '')+'Specimen geometry and cure schedule follow the mapped bending-strength method (step 3.2).'},
      {'step':6,'stage':'Testing plan','instruction':'Prepare at least 3 independent bending specimens, 2 LOI subsamples, and one sand-lot grain fineness record (provisional project QC).'},
      {'step':7,'stage':'Expert and standards gate','instruction':'Verify the AFS / KS / ISO / ASTM method scope and edition for all tests, obtain formal laboratory review and signed authorization.'},
      {'step':8,'stage':'Results and feedback','instruction':'After authorized experiments, store individual measured replicates, method settings, QC checks and comparisons with model predictions.'},
    ]
    confirmed_ca=number(plan.get('ca_stearate_pct'))
    ca_basis=plan.get('ca_stearate_basis')
    if confirmed_ca is not None and confirmed_ca>=0 and ca_basis in ('dry_sand','resin'):
        ca_g=(sand_g if ca_basis=='dry_sand' else resin_g)*confirmed_ca/100
    return {
      'protocol_schema_version':VERSION,'protocol_revision':revision,'created_at_utc':timestamp(),
      'candidate_id':candidate['candidate_id'], 'candidate':candidate,
      'status':screen['status'], 'screening':screen,'batch_sand_kg':float(batch_sand_kg),
      'material_families':{'resin':resin_types[0] if len(resin_types)==1 else 'UNRESOLVED',
                           'sand':sand_types[0] if len(sand_types)==1 else 'UNRESOLVED'},
      'resin_family_protocol':fam,
      'additive_identity':additive_identity.strip(),
      'lab_plan':plan,
      'weighing_table':[{'material':'Dry sand','amount_g':sand_g,'basis':'reference batch mass'},
                        {'material':'Resin','amount_g':resin_g,'basis':'% of dry sand mass'},
                        {'material':'Hexamine','amount_g':hexa_g,'basis':'% of resin mass'},
                        {'material':'Additional additive','amount_g':add_g,'basis':'% of resin mass'},
                        {'material':'Calcium stearate','amount_g':ca_g,'basis':'UNRESOLVED - do not weigh' if ca_g is None else f'% of {ca_basis} (recorded lab plan)' if confirmed_ca is not None else '% of dry sand mass (confirm basis)'}],
      'proposed_process':{k:r.get(k) for k in PROCESS},
      'process_approval':'PROPOSED_NOT_LAB_APPROVED',
      'execution_status':'BLOCKED FOR LAB EXECUTION',
      'preparation_steps':steps,
      'requested_tests':[{'property_key':k,'name':DISPLAY_NAMES[k],
                          'target':number(candidate['desired'].get(k)),
                          'model_predicted':number(candidate['predicted'].get(k)),
                          'measured':None,'standard_approval':'PENDING_3_2'} for k in TARGETS],
      'qc_plan':{'bending_min_replicates':3,'bending_cv_review_gt_pct':10.0,
                 'loi_min_subsamples':2,'loi_difference_review_gt_percentage_points':0.2,
                 'afs_min_checks':1,
                 'qc_rules_are_provisional_project_rules':True},
      'operator_notes':operator_notes,
      'lab_authorized':False,'real_experiment_performed':False,
      'disclaimer':'DRAFT FOR REVIEW. Proposed process values and calculated masses are not laboratory authorization.',
    }


STANDARDS_SEED={
 'bending_strength_MPa':{
     'property_name':DISPLAY_NAMES['bending_strength_MPa'],
     'equipment':'Calibrated bending test machine and specimen fixture (verify actual method).',
     'notes':'No directly applicable KS/ISO/ASTM foundry transverse-strength method has been verified. Confirm geometry and load configuration.'},
 'loi_pct':{
     'property_name':DISPLAY_NAMES['loi_pct'],
     'equipment':'Calibrated furnace, analytical balance and crucibles (method-specific).',
     'notes':'Verify ignition temperature, duration, drying basis and historical LOI comparability; do not substitute another material test.'},
 'afs_fn':{
     'property_name':DISPLAY_NAMES['afs_fn'],
     'equipment':'Test sieves, sieve shaker and balance.',
     'notes':'KS A 5101-1 / ISO 3310-1:2016 / ASTM E11-24 are supporting sieve specifications, NOT a full fineness-number test method.'},
}
SOFTWARE_STANDARD_CATALOG={
 'bending_strength_MPa':{
     'standard_body':'AFS',
     'standard_id':'AFS 3306-11-S',
     'edition':'2011 designation; current revision requires publisher confirmation',
     'title':'Transverse Strength, 1/4 in. x 1 in. x 4 in., Shell',
     'scope_notes':('Candidate for cured shell resin-coated sand tested after cooling to room temperature. '
                    'Confirm the historical bending label is room-temperature transverse strength, not hot strength; '
                    'confirm applicability to the actual sand blend.'),
     'procedure_summary':('Prepare shell transverse specimens using AFS 3310-19-S (dump and strike-off) '
                          'or AFS 3311-19-S (blown), according to available equipment. '
                          'Verify the controlled preparation and AFS 3306 procedures before defining curing, '
                          'conditioning, support span, loading rate, replicates and calculation.'),
     'equipment':'Shell transverse-strength tester and heated specimen-preparation equipment; confirm against the controlled methods.',
     'evidence_url':'https://www.afsinc.org/product/mold-core-test-handbook-5th-edition',
     'publisher_reference':'https://www.afsinc.org/product/mold-core-test-handbook-5th-edition',
     'software_mapping_status':'PROVISIONAL_DIRECT_METHOD_CANDIDATE',
     'software_confidence':'PROVISIONAL_PUBLISHER_CONFIRMATION_PENDING',
     'mapping_role':'PRIMARY_METHOD_CANDIDATE',
     'document_access':'HANDBOOK_REPRODUCTION_ONLY_CONTROLLED_COPY_REQUIRED',
     'software_conclusion':'Shell transverse-strength candidate identified in a handbook reproduction. Current revision, full procedure and historical-label comparability remain unverified.',
     'review_notes':'Confirm room-temperature versus hot bending strength. Select a specimen-preparation method and obtain publisher-controlled procedures. Previous internal demo dimensions do not apply.',
     'related_methods':[
         {'designation':'AFS 3310-19-S','role':'shell transverse specimen preparation: dump and strike-off; publisher confirmation pending'},
         {'designation':'AFS 3311-19-S','role':'shell transverse specimen preparation: blown method; publisher confirmation pending'},
     ],
     'preparation_method':'',
     'historical_test_condition':'',
     'assumption_status':'NOT_APPLIED',
     'assumed_parameters':{},
 },
 'loi_pct':{
     'standard_body':'AFS','standard_id':'AFS 5100-12-S','edition':'2012 method designation',
     'title':'Loss on Ignition (LOI)',
     'scope_notes':('Official AFS material describes measuring weight change of a foundry-sand '
                    'sample fired at 1800 °F [982 °C], including organic volatilization and other gains/losses.'),
     'procedure_summary':('Primary direct-method candidate for foundry-sand LOI. The full controlled '
                          'method must supply sample preparation, timing, weighing and acceptance details.'),
     'evidence_url':'https://www.afsinc.org/e-learning/sand-testing',
     'software_mapping_status':'PROVISIONAL_DIRECT_METHOD_CANDIDATE',
     'software_confidence':'HIGH','mapping_role':'PRIMARY_METHOD_CANDIDATE',
     'document_access':'FULL_CONTROLLED_METHOD_REQUIRED_BEFORE_LAB',
     'software_conclusion':'Official public evidence supports this as the primary foundry-sand LOI candidate; historical-label comparability remains unverified.',
     'related_methods':[{'designation':'AFS 5101-12-S','role':'magnetic-material removal/determination incorporated by the AFS LOI training module'}],
     'assumption_status':'SOFTWARE_DEMO_ONLY',
     'assumed_parameters':{
         'initial_sample_mass_g':10.0,'furnace_temperature_C':982.0,
         'heating_duration_min':120.0,'independent_replicates':2,
         'calculation':'100*(initial mass-final mass)/initial mass',
         'note':'Temperature is from the public AFS summary; mass, duration and replicates are project assumptions.',
     },
 },
 'afs_fn':{
     'standard_body':'AFS','standard_id':'AFS 1105-12-S + AFS 1106-12-S',
     'edition':'2012 method designations',
     'title':'Sieve Analysis and Grain Fineness Number (AFS GFN)',
     'scope_notes':('Official AFS material identifies AFS 1105 for particle-size distribution of '
                    'loose dry sand and AFS 1106 for calculating AFS Grain Fineness Number.'),
     'procedure_summary':('Use AFS 1105 sieve analysis followed by AFS 1106 GFN calculation. '
                          'The full controlled methods must define sample preparation, sieve series, shaking and multipliers.'),
     'evidence_url':'https://www.afsinc.org/e-learning/sand-testing',
     'software_mapping_status':'PROVISIONAL_DIRECT_METHOD_CANDIDATE',
     'software_confidence':'HIGH','mapping_role':'PRIMARY_METHOD_PAIR_CANDIDATE',
     'document_access':'FULL_CONTROLLED_METHODS_REQUIRED_BEFORE_LAB',
     'software_conclusion':'Official public evidence supports the AFS method pair; KS/ISO/ASTM sieve documents are supporting equipment specifications only.',
     'assumption_status':'SOFTWARE_DEMO_ONLY',
     'assumed_parameters':{
         'dry_sample_mass_g':50.0,'sieve_shaking_time_min':15.0,
         'independent_checks':1,'calculation':'AFS 1106 multiplier calculation after AFS 1105 sieve analysis',
         'note':'Sample mass and shaking time are project assumptions pending the full controlled method.',
     },
 },
}
SUPPORTING_SIEVES=[
 {'body':'KS','designation':'KS A 5101-1','edition_status':'confirmed 2024-08-08',
  'title':'Test sieves — Part 1: Test sieves of metal wire cloth',
  'role':'SUPPORTING_SIEVE_SPECIFICATION','applicability':'SUPPORTING_ONLY',
  'evidence_url':'https://www.standard.go.kr/KSCI/standardIntro/getStandardSearchView.do?ksNo=KSA5101-1'},
 {'body':'ISO','designation':'ISO 3310-1:2016','edition_status':'Edition 5; current and confirmed 2022',
  'title':'Test sieves — Technical requirements and testing — Part 1: Test sieves of metal wire cloth',
  'role':'SUPPORTING_SIEVE_SPECIFICATION','applicability':'SUPPORTING_ONLY',
  'evidence_url':'https://www.iso.org/standard/62410.html'},
 {'body':'ASTM','designation':'ASTM E11-24','edition_status':'Active',
  'title':'Standard Specification for Woven Wire Test Sieve Cloth and Test Sieves',
  'role':'SUPPORTING_SIEVE_SPECIFICATION','applicability':'SUPPORTING_ONLY',
  'evidence_url':'https://store.astm.org/e0011-24.html'},
]
STANDARDS_BODIES=('KS','ISO','ASTM')
# Standards that look related but were checked and are NOT applicable to this
# property/material. Shown so the user can see why they are not used.
RELATED_NOT_APPLICABLE={
 'bending_strength_MPa':[
  {'body':'ISO','designation':'ISO 178','reason':'Flexural properties of PLASTICS, not resin-coated foundry sand specimens.'},
  {'body':'ASTM','designation':'ASTM D790','reason':'Flexural properties of PLASTICS, not resin-coated foundry sand specimens.'},
 ],
 'loi_pct':[
  {'body':'ASTM','designation':'ASTM D2974','reason':'Organic matter / ash of PEAT and organic SOILS (different material and ignition conditions).'},
 ],
 'afs_fn':[],
}


def default_standard(property_key:str)->dict:
    x=STANDARDS_SEED[property_key]
    return {
      'property_key':property_key, 'property_name':x['property_name'],
      'standard_body':'', 'standard_id':'','edition':'','title':'',
      'scope_notes':'','procedure_summary':'','equipment':x['equipment'],
      'evidence_url':'','expert_verified':False,
      'software_mapping_complete':False,'software_mapping_status':'NOT_RUN',
      'software_confidence':'','mapping_role':'','document_access':'',
      'software_conclusion':'','related_methods':[],
      'assumption_status':'NOT_APPLIED','assumed_parameters':{},
      'mapping_status':'DIRECT_METHOD_NOT_VERIFIED',
      'review_notes':x['notes'],
      'supporting_specifications':SUPPORTING_SIEVES if property_key=='afs_fn' else [],
    }


def provisional_standard(property_key:str, family:str|None=None)->dict:
    """Return an official-public-source mapping without claiming expert approval.

    LOI and AFS FN are sand tests and are the same for every resin family. The bending
    mapping carries the resin-family scope (core.families.BENDING_SCOPE)."""
    result=default_standard(property_key)
    result.update(as_python(SOFTWARE_STANDARD_CATALOG[property_key]))
    result['software_mapping_complete']=True
    result['expert_verified']=False
    if family:
        result['resin_family']=family
        if property_key=='bending_strength_MPa':
            from .families import BENDING_SCOPE, FAMILY_PROTOCOLS
            scope=BENDING_SCOPE.get(family)
            if scope:
                role,confidence,text=scope
                result['mapping_role']=role
                result['software_confidence']=confidence
                result['scope_notes']=result['scope_notes']+f' Resin family {FAMILY_PROTOCOLS[family]["name"]}: {text}'
        else:
            result['review_notes']=(result.get('review_notes') or '')+' Sand test — applies to every resin family.'
    return validate_standard(result)


def standards_software_summary(standards:list[dict])->dict:
    by_key={x.get('property_key'):validate_standard(x) for x in standards}
    rows=[]
    for key in TARGETS:
        item=by_key.get(key,default_standard(key))
        rows.append({
            'property_key':key,'property':DISPLAY_NAMES[key],
            'method_candidate':item.get('standard_id') or 'Not mapped',
            'organization':item.get('standard_body') or '',
            'software_result':item.get('software_mapping_status','NOT_RUN'),
            'confidence':item.get('software_confidence',''),
            'conclusion':item.get('software_conclusion',''),
            'expert_verified':item.get('expert_verified',False),
            'lab_ready':item.get('mapping_status')=='EXPERT_VERIFIED_DIRECT_METHOD',
            'evidence':item.get('evidence_url',''),
            'assumption_status':item.get('assumption_status','NOT_APPLIED'),
            'assumed_parameters':item.get('assumed_parameters',{}),
        })
    complete=sum(bool(x.get('software_mapping_complete')) for x in by_key.values())
    return {'rows':rows,'software_mapped_count':complete,
            'expert_verified_count':sum(x['expert_verified'] for x in rows),
            'software_complete':complete==len(TARGETS),
            'lab_ready':all(x['lab_ready'] for x in rows)}


def software_demo_calculation(property_key:str,target,standard:dict|None=None)->dict:
    """Demonstrate calculations with explicit non-laboratory assumptions."""
    value=number(target)
    if value is None:
        return {'property_key':property_key,'target':None,'demo_result':'No target available','assumed_parameters':{}}
    assumptions=(standard if standard is not None else SOFTWARE_STANDARD_CATALOG[property_key]).get('assumed_parameters',{})
    if not assumptions:
        return {'property_key':property_key,'target':value,'demo_result':'No demo calculation: verified method parameters are not available.',
                'assumption_status':'NOT_APPLIED','assumed_parameters':{}}
    if property_key=='bending_strength_MPa':
        b=number(assumptions.get('specimen_width_mm')); d=number(assumptions.get('specimen_depth_mm'))
        span=number(assumptions.get('support_span_mm'))
        if None in (b,d,span) or not span:
            return {'property_key':property_key,'target':value,'demo_result':'No demo calculation: specimen width, depth and span are not recorded.',
                    'assumption_status':'NOT_APPLIED','assumed_parameters':assumptions}
        load=value*2*b*d*d/(3*span)  # three-point bending: sigma = 3FL / (2bd^2)
        result=f'An assumed {value:g} MPa target corresponds to {load:.2f} N peak load.'
    elif property_key=='loi_pct':
        initial=number(assumptions.get('initial_sample_mass_g'),10.0); loss=initial*value/100
        result=f'An assumed {initial:g} g sample at {value:g}% LOI loses {loss:.3f} g (final {initial-loss:.3f} g).'
    else:
        result=f'Target AFS FN = {value:g}; calculate from retained masses using the AFS 1106 multipliers.'
    return {'property_key':property_key,'target':value,'demo_result':result,
            'assumption_status':'SOFTWARE_DEMO_ONLY','assumed_parameters':assumptions}


def ks_iso_astm_crosswalk(standards:list[dict])->list[dict]:
    """Show direct/supporting/no-match results without forcing unrelated methods."""
    by_key={x.get('property_key'):validate_standard(x) for x in standards}
    rows=[]
    for key in TARGETS:
        item=by_key.get(key,default_standard(key))
        supporting={x['body']:x for x in item.get('supporting_specifications',[])}
        primary_body=str(item.get('standard_body') or '').upper()
        rejected={}
        for x in RELATED_NOT_APPLICABLE.get(key,[]):
            rejected.setdefault(x['body'],[]).append(x)
        for body in STANDARDS_BODIES:
            support=supporting.get(body)
            if primary_body==body and item.get('standard_id'):
                rows.append({'property_key':key,'property':DISPLAY_NAMES[key],
                    'standards_body':body,'designation':item['standard_id'],
                    'edition_status':item.get('edition',''),
                    'applicability':'DIRECT_METHOD' if item.get('expert_verified') else 'DIRECT_METHOD_CANDIDATE',
                    'role':'Selected primary test method for this property.',
                    'software_decision':'USE_AS_PRIMARY_METHOD',
                    'evidence_url':item.get('evidence_url','')})
            elif support:
                rows.append({'property_key':key,'property':DISPLAY_NAMES[key],
                    'standards_body':body,'designation':support['designation'],
                    'edition_status':support.get('edition_status',''),
                    'applicability':'SUPPORTING_ONLY',
                    'role':'Sieve equipment specification; AFS 1105/1106 remains the test/calculation method.',
                    'software_decision':'APPLY_AS_SUPPORTING_SPECIFICATION',
                    'evidence_url':support.get('evidence_url','')})
            else:
                checked=rejected.get(body,[])
                rows.append({'property_key':key,'property':DISPLAY_NAMES[key],
                    'standards_body':body,'designation':'', 'edition_status':'',
                    'applicability':'NO_DIRECT_METHOD_IDENTIFIED',
                    'role':('No official direct method for this property/material was found.'
                            +(' Checked and rejected: '+'; '.join(f"{x['designation']} — {x['reason']}" for x in checked) if checked else '')),
                    'software_decision':'DO_NOT_FORCE_UNRELATED_STANDARD',
                    'evidence_url':''})
    return rows


def validate_standard(entry:dict)->dict:
    result=default_standard(entry['property_key'])
    result.update(as_python(entry))
    body=str(result.get('standard_body') or '').upper()
    standard=str(result.get('standard_id') or '').strip()
    title=str(result.get('title') or '').strip()
    scope=str(result.get('scope_notes') or '').strip()
    evidence=str(result.get('evidence_url') or '').strip()
    procedure=str(result.get('procedure_summary') or '').strip()
    verified=boolean(result.get('expert_verified')) is True
    if body and body not in ('KS','ISO','ASTM','AFS','INTERNAL'):
        raise ValueError('Only KS, ISO, ASTM, AFS, or INTERNAL methods are allowed.')
    if standard and body and not standard.upper().startswith(body):
        raise ValueError(f'Standard designation must start with {body}.')
    edition=str(result.get('edition') or '').strip()
    complete=bool(body and standard and edition and title and scope and evidence and procedure)
    if complete and verified:
        result['mapping_status']='EXPERT_VERIFIED_DIRECT_METHOD'
    elif result.get('software_mapping_complete'):
        status=result.get('software_mapping_status') or 'PROVISIONAL_MAPPING_COMPLETE'
        # Only a real expert verification may produce the expert-verified status.
        if status=='EXPERT_VERIFIED_DIRECT_METHOD':
            status='PROVISIONAL_MAPPING_COMPLETE'
        result['mapping_status']=status
    elif complete:
        result['mapping_status']='EXPERT_REVIEW_REQUIRED'
    else:
        result['mapping_status']='DIRECT_METHOD_NOT_VERIFIED'
    result['expert_verified']=verified
    return result


def approval_blockers(protocol:dict, standards:list[dict], safety_confirmed:bool,
                      equipment_confirmed:bool, method_comparability_confirmed:bool,
                      named_approver:str)->list[str]:
    blockers=lab_plan_blockers(protocol)
    from .verification import verification_blockers
    blockers.extend(verification_blockers(standards))
    if protocol['screening']['hard_errors']: blockers.append('Recipe contains structural errors.')
    if not named_approver.strip(): blockers.append('Reviewer name is required.')
    if not safety_confirmed: blockers.append('Laboratory safety authorization is missing.')
    if not equipment_confirmed: blockers.append('Material/equipment readiness is unconfirmed.')
    if not method_comparability_confirmed: blockers.append('Test method and historical label comparability not confirmed.')
    lookup={x['property_key']:x for x in standards}
    for key in TARGETS:
        if key not in lookup or validate_standard(lookup[key])['mapping_status']!='EXPERT_VERIFIED_DIRECT_METHOD':
            blockers.append(f'{DISPLAY_NAMES[key]}: no expert-verified applicable AFS/KS/ISO/ASTM or controlled internal direct method.')
    return blockers


def make_review(decision:str, reviewer:str, reason:str, blockers:list[str],
                safety_confirmed:bool, equipment_confirmed:bool,method_confirmed:bool)->dict:
    decision=decision.upper().strip()
    if decision not in ('APPROVED','REJECTED','REVISION_REQUIRED'):
        raise ValueError('Unknown expert review decision.')
    if not reviewer.strip(): raise ValueError('Reviewer name is required.')
    if decision in ('REJECTED','REVISION_REQUIRED') and not reason.strip():
        raise ValueError('Rejection or revision requires a written reason.')
    if decision=='APPROVED' and blockers:
        raise ValueError('Approval blocked: '+'; '.join(blockers))
    return {'decision':decision, 'reviewer':reviewer.strip(), 'reason':reason.strip(),
            'safety_confirmed':safety_confirmed,'equipment_confirmed':equipment_confirmed,
            'method_comparability_confirmed':method_confirmed,
            'blockers_at_decision':blockers,'timestamp_utc':timestamp()}


DEFAULT_BENDING_CV_LIMIT=10.0
DEFAULT_LOI_SPREAD_LIMIT=0.2


def compute_qc(test:dict, predicted:dict, *, bending_cv_limit:float|None=None,
               loi_difference_limit:float|None=None)->dict:
    # The limits saved with the record are used everywhere (GUI, store, exports),
    # so a record never shows one QC result on screen and another in the export.
    if bending_cv_limit is None:
        bending_cv_limit=number(test.get('cv_limit_pct'),DEFAULT_BENDING_CV_LIMIT)
    if loi_difference_limit is None:
        loi_difference_limit=number(test.get('loi_limit_pp'),DEFAULT_LOI_SPREAD_LIMIT)
    bending=[number(x) for x in test.get('bending_replicates',[])]
    loi=[number(x) for x in test.get('loi_replicates',[])]
    afs=number(test.get('afs_fn_measured'))
    issues=[]
    if len(bending)<3 or any(x is None or x<0 for x in bending):
        issues.append('Need at least 3 valid independent bending measurements.')
    if len(loi)<2 or any(x is None or x<0 for x in loi):
        issues.append('Need at least 2 valid independent LOI measurements.')
    if afs is None or afs<=0: issues.append('A valid sand-lot fineness measurement is required.')
    if not test.get('sand_lot') or not test.get('batch_id') or not test.get('operator'):
        issues.append('Batch ID, sand lot and operator are required for traceability.')
    bmean=statistics.mean(bending) if bending and all(x is not None for x in bending) else None
    bsd=statistics.stdev(bending) if len(bending)>1 and all(x is not None for x in bending) else None
    bcv=bsd/bmean*100 if bsd is not None and bmean else None
    lmean=statistics.mean(loi) if loi and all(x is not None for x in loi) else None
    lspread=max(loi)-min(loi) if len(loi)>1 and all(x is not None for x in loi) else None
    if bcv is not None and bcv>bending_cv_limit:
        issues.append(f'Bending CV {bcv:.2f}% exceeds project review limit {bending_cv_limit:g}%.')
    if lspread is not None and lspread>loi_difference_limit:
        issues.append(f'LOI spread {lspread:.3f} percentage points exceeds project review limit {loi_difference_limit:g}.')
    predicted={k:number(v) for k,v in predicted.items()}
    measured={'bending_strength_MPa':bmean,'loi_pct':lmean,'afs_fn':afs}
    comparison=[]
    for k in TARGETS:
        p=predicted.get(k); m=measured.get(k)
        diff=m-p if p is not None and m is not None else None
        comparison.append({'property':k,'predicted':p,'measured':m,
                           'difference_measured_minus_predicted':diff,
                           'absolute_error':abs(diff) if diff is not None else None,
                           'relative_error_pct':abs(diff)/abs(m)*100 if diff is not None and m else None})
    status='QC_REVIEW_REQUIRED' if issues else 'QC_RULES_SATISFIED'
    return {'qc_status':status,'qc_issues':issues,
            'bending_cv_limit_pct':bending_cv_limit,'loi_spread_limit_pp':loi_difference_limit,
            'bending_mean_MPa':bmean,'bending_sd_MPa':bsd,'bending_cv_pct':bcv,
            'loi_mean_pct':lmean,'loi_spread_pp':lspread,'afs_fn':afs,
            'comparison':comparison,
            'measurement_source':test.get('source_type','DEMO'),
            'experimental_pass_fail':'NOT_ASSIGNED_NO_VALIDATED_TOLERANCES',
            'qc_is_not_expert_approval':True}


def to_json(obj:dict)->str:
    return json.dumps(as_python(obj),indent=2,ensure_ascii=False,allow_nan=False)
