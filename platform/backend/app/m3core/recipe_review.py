"""Explain recipe values against the SAME strict rules used by `screen_recipe`."""
from .engine import (COMPONENTS, PROCESS, RESIN_FLAGS, SAND_FLAGS, TARGETS, DISPLAY_NAMES,
                     RANGE_CHECKED, IMPUTATION_FLAGS, FILL_TOLERANCE, number, ref_ranges,
                     reference_rules, flag_tuple, boundary_tolerance, validation_profile)
from .glossary import label
from .families import family_of, BENDING_SCOPE, FAMILY_PROTOCOLS


def recipe_value_review(candidate, standards=(), reference=None, lab_plan=None):
    cid=candidate['candidate_id']; values=candidate['model_inputs']; output=[]
    bounds=ref_ranges(reference) if reference is not None else {}
    rules=reference_rules(reference) if reference is not None else {'has_flags':False,'profiles':{},'fills':{}}
    flags=flag_tuple(values)
    profile=next((n for n,c in rules['profiles'].items() if c==flags),None)
    field_flag={f:flag for flag,fields in IMPUTATION_FLAGS.items() for f in fields}
    def fmt(v):
        return 'not supplied' if v is None else f'{v:.6g}' if isinstance(v,(float,int)) else str(v)
    def add(field,value,required,result,reason,method=''):
        output.append({'Recipe ID':cid,'Recipe parameter / property':field,'Parameter name':label(field),
            'Recipe value':value,
            'Requirement / comparison':required,'Result':result,'Recipe-specific explanation':f'{cid}: {reason}',
            'Mapped method':method})
    for key in COMPONENTS+PROCESS:
        raw=values.get(key); value=number(raw)
        expected='Finite number ≥ 0'; ok=value is not None and value>=0
        if key in RESIN_FLAGS+SAND_FLAGS:
            group=RESIN_FLAGS if key in RESIN_FLAGS else SAND_FLAGS
            bits=[number(values.get(k)) for k in group]
            expected='Each flag is 0 or 1; exactly one category selected'
            ok=all(v in (0,1) for v in bits) and sum(bits)==1
        elif key in ('has_additive','ca_stearate_missing','coating_temp_missing','factory_process_missing'):
            expected='Flag must be 0 or 1'; ok=value in (0,1)
            if key in IMPUTATION_FLAGS and rules['has_flags'] and flags is not None:
                known=', '.join(f'{n} {c[0]}-{c[1]}-{c[2]}' for n,c in rules['profiles'].items())
                expected=f'Flags Ca-Temp-Process {flags[0]}-{flags[1]}-{flags[2]} must match a source profile ({known})'
                if profile:
                    expected+=f' → matches {profile}'
                ok=ok and profile is not None
            if key=='has_additive' and number(values.get('additive_pct_of_resin')) is not None:
                expected=f"{int(number(values['additive_pct_of_resin'])>0)} because additive = {fmt(values['additive_pct_of_resin'])}% of resin"
                ok=value==int(number(values['additive_pct_of_resin'])>0)
        elif key=='stca_mixing_stages':
            expected='1 or 2 stages'; ok=value in (1,2)
        elif key=='organic_content_pct':
            resin=number(values.get('resin_pct'));hexa=number(values.get('hexa_pct_of_resin'))
            calculated=resin*(1+hexa/100) if resin is not None and hexa is not None else None
            expected=f"resin × (1 + hexa/100) = {fmt(calculated)}%; tolerance 0.005 percentage points"
            ok=ok and calculated is not None and abs(value-calculated)<=0.005
        elif key=='cooling_water_pct':
            total=number(values.get('total_liquid_pct'))
            expected=f"≤ total liquid {fmt(total)}% (numerical tolerance 0.000001)"
            ok=ok and total is not None and value<=total+1e-6
        flag=field_flag.get(key)
        filled=bool(flag and number(values.get(flag))==1 and rules['has_flags'])
        allowed=rules['fills'].get(key) if filled else None
        b=bounds.get(key) if key in RANGE_CHECKED else None
        if allowed:
            # flag = 1: the value must be the one filled in by the original data.
            expected=f'{flag} = 1 (filled-in value) → must equal {" or ".join(f"{a:.6g}" for a in allowed)}'
            ok=ok and any(abs(value-a)<=FILL_TOLERANCE for a in allowed)
        elif b:
            # flag = 0 (or no flag): the value must lie inside the original-data boundary (+ tolerance).
            tol=boundary_tolerance(reference,key,validation_profile(candidate)['boundary_fraction'])
            expected+=f'; original-data boundary {b["min"]:.4g} – {b["max"]:.4g} ± {tol:.3g} ({b["basis"]})'
            ok=ok and b['min']-tol-1e-7<=value<=b['max']+tol+1e-7
        status='Input rule passed' if ok else 'Value missing' if raw is None else 'Correction required'
        reason=f'{key} = {fmt(raw)}. Required: {expected}.'
        if not ok and key in RESIN_FLAGS+SAND_FLAGS:
            reason+=' Recorded group: '+', '.join(f'{g}={fmt(values.get(g))}' for g in group)+'.'
        add(key,raw,expected,status,reason)
    by_key={s['property_key']:s for s in standards}
    for key in TARGETS:
        predicted=candidate['predicted'].get(key); target=candidate['desired'].get(key)
        s=by_key.get(key,{})
        method=s.get('standard_id','')
        expected=f"Requested target = {fmt(target)}. Target is not an acceptance tolerance."
        if number(predicted) is None:
            status='Value missing'; reason=f'{DISPLAY_NAMES[key]} prediction is not supplied; no predicted value can be checked.'
        elif not method or not (s.get('software_mapping_complete') or s.get('expert_verified')):
            status='Property not mapped'
            reason=f'{DISPLAY_NAMES[key]} prediction = {fmt(predicted)}, target = {fmt(target)}. This recipe property has no complete saved method mapping; the predicted value itself has not failed a standard limit.'
        elif key=='bending_strength_MPa' and method=='AFS 3306-11-S' and family_of(values) not in BENDING_SCOPE:
            status='Method applicability unresolved'
            family=', '.join(k.removeprefix('resin_family_') for k in RESIN_FLAGS if number(values.get(k))==1) or 'unresolved'
            reason=f'Bending prediction = {fmt(predicted)} MPa; resin family = {family}. No resin-family protocol defines the bending method for this binder.'
        else:
            status='Mapped; property not verified'
            fam=family_of(values)
            scope=f' Resin family {FAMILY_PROTOCOLS[fam]["name"]}: confidence {BENDING_SCOPE[fam][1]}.' if key=='bending_strength_MPa' and fam in BENDING_SCOPE else ''
            reason=f'{DISPLAY_NAMES[key]} prediction = {fmt(predicted)}, target = {fmt(target)}; mapped to {method}.{scope} A prediction-to-target comparison is not measured-property compliance.'
        add(DISPLAY_NAMES[key]+' — prediction',predicted,expected,status,reason,method)
    return output


def recipe_attention(rows):
    return [r for r in rows if r['Result'] not in ('Input rule passed','Mapped; property not verified')]
