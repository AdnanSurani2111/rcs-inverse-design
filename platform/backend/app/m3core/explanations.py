"""Explain recorded system decisions without confusing them with lab failures."""
from .engine import DISPLAY_NAMES
from .verification import procedure_checks


def system_explanations(approval, protocol=None, standards=()):
    state=approval.get('system_status','NOT_RUN')
    def row(check,evidence,why,action,page):
        return {'Check':check,'Evidence':evidence,'Why it did not pass':why,
                'Correction required':action,'Where to correct':page}
    if approval.get('system_approved'):
        return []
    if not protocol:
        return [row('Protocol missing','No saved protocol','No saved draft exists to evaluate.',
                    'Create a draft for this recipe.','Prepare protocol')]
    if state=='STALE_RECHECK_REQUIRED':
        return [row('Check is out of date','Protocol or mapping changed after the saved check',
                    'The old decision does not describe the current revision or method settings.',
                    'Run automated system screening again.','Review & approval')]
    if state!='HOLD_SYSTEM_SCREEN_FAILED':
        return [row('Check not run','No current system decision','The system has not evaluated this revision.',
                    'Run automated system screening.','Review & approval')]
    reasons=approval.get('system_reasons') or approval.get('system_reason','').split(' | ')
    output=[]
    for reason in dict.fromkeys(reasons):
        if not reason: continue
        text=reason.lower()
        matching=next((s for s in standards if reason.startswith(DISPLAY_NAMES.get(s.get('property_key'), '\0'))),None)
        if 'procedure criteria' in text and matching:
            for check in procedure_checks(matching):
                if check['Result']=='Passed': continue
                output.append(row(check['Check'],
                    f"{DISPLAY_NAMES[matching['property_key']]}: {check['Result']}; entered={check.get('Entered value')}; minimum={check.get('Minimum')}; maximum={check.get('Maximum')}; source={check.get('Criterion source') or 'missing'}",
                    check['Reason'],
                    'Record the missing value or sourced limits; correct out-of-range settings. Do not widen a limit just to obtain a pass. Save criteria and rerun screening.',
                    'Test methods → Procedure values and property acceptance checks'))
            continue
        if 'mapping' in text or 'standards entry' in text:
            fields={'standard_body':'standards body','standard_id':'method ID','title':'method title',
                    'scope_notes':'material scope','procedure_summary':'procedure summary','evidence_url':'source/reference'}
            missing=[label for key,label in fields.items() if not str((matching or {}).get(key) or '').strip()]
            evidence=reason+(' Missing: '+', '.join(missing)+'.' if missing else '')
            output.append(row('Test-method mapping',evidence,
                'The software cannot establish a complete traceable method mapping for this property. This is an information/consistency failure, not a failed laboratory measurement.',
                'Select an applicable method, complete the missing details and save the mapping; then rerun screening. Check the method body/ID if an invalid-entry error is listed.',
                'Test methods'))
        elif text.startswith('target check'):
            output.append(row('Predicted property misses the requested target',reason,
                'Inverse design: the forward prediction for this recipe is outside the allowed tolerance of the target the user asked for.',
                'Choose a recipe whose predicted properties reach the targets, or regenerate it in Module 2.','Input CSV'))
        elif 'source profile' in text:
            output.append(row('Missing-data flags do not match a source profile',reason,
                'The Ca / Temperature / Process flags must be one of the combinations in the original data '
                '(Factory 1-1-0, Literature_A 0-0-1, Literature_B 1-0-1, Literature_C 0-1-1).',
                'Correct the three missing-data flags in the recommendation CSV (upstream model output).','Input CSV'))
        elif 'filled-in value' in text:
            output.append(row('Flag and value disagree',reason,
                'A flag of 1 means the original data had no value and a fixed number was filled in; this recipe uses a different number.',
                'Either set the flag to 0 (real value, then it must lie inside the boundary) or use the filled-in value.','Input CSV'))
        elif 'original-data boundary' in text:
            output.append(row('Outside original-data boundary',reason,
                'The value lies outside the real (measured, flag = 0) values of the corrected data of 391 formulations.',
                'Use a recipe inside the original-data boundary.','Input CSV'))
        elif 'protocol: the original data uses' in text or 'resin–sand combination' in text:
            output.append(row('Resin-family protocol broken',reason,
                'Each resin family has its own chemistry: novolac needs hexa (10.5–22.7 % in the original data), '
                'resole and phenolic–furan cure without hexa, and each family is only recorded with certain sands.',
                'Use a recipe whose hexa amount and sand type follow its resin-family protocol (upstream model output).','Input CSV'))
        elif 'identity / grade' in text:
            output.append(row('Additive identity missing',reason,'The recipe uses an additional additive whose identity is not recorded.',
                'Enter the additive identity / grade and generate a new protocol revision.','Prepare protocol'))
        elif 'module 2' in text or 'training' in text:
            output.append(row('Upstream model check failed',reason,'The Module 2 optimizer reported this candidate as unreliable.',
                'Review the candidate upstream (Module 2) and select or regenerate a supported recipe.','Input CSV'))
        elif 'organic' in text:
            output.append(row('Organic-content consistency',reason,
                'Reported organic content must agree with resin % × (1 + hexa % / 100) within 0.005 percentage points.',
                'Correct the source recipe or percentage basis and create a new revision.','Input CSV → Prepare protocol'))
        elif 'cooling-water' in text:
            output.append(row('Liquid consistency',reason,'Cooling water is part of total liquid, so it cannot exceed that total.',
                'Correct the water/total-liquid values or their percentage bases and create a new revision.','Input CSV → Prepare protocol'))
        elif any(word in text for word in ('one-hot','nonnegative','must be 0 or 1','stages','indicator','structural audit')):
            output.append(row('Recipe input rule',reason,
                'The input violates a required numeric, category or dependency rule; the recipe cannot be interpreted consistently.',
                'Correct the named field or upstream audit issue in the source CSV, then create a new revision and rerun screening.','Input CSV → Prepare protocol'))
        elif 'prediction' in text:
            output.append(row('Required test prediction',reason,'The required test has no finite model prediction or test entry.',
                'Supply the prediction in the input CSV and generate a new draft. Do not substitute a prediction for a measurement.','Input CSV → Prepare protocol'))
        else:
            output.append(row('Draft completeness',reason,'A required part of the saved draft is missing or invalid.',
                'Correct the named requirement, save a new revision and rerun screening.','Prepare protocol'))
    return output
