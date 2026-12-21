"""Compare recipe predictions and REAL results using the common 3.1 + 3.2 software rules."""
from .common_validation import validate_candidate
from .engine import (candidate_record, candidate_changed, TARGETS, DISPLAY_NAMES, COMPONENTS, PROCESS,
                    number, compute_qc)
from .verification import property_check, procedure_checks, aggregate


def _recipe_matches(actual, planned):
    if not isinstance(actual, dict):
        return False
    return all(number(actual.get(key)) is not None
               and number(planned.get(key)) is not None
               and number(actual[key]) == number(planned[key])
               for key in (*COMPONENTS, *PROCESS))


def _protocol_test(protocol, key):
    return next((test for test in protocol.get('requested_tests', [])
                 if test.get('property_key') == key), None)


def all_property_rows(recommendations, store, module='', reference=None):
    rows=[]
    for raw in recommendations.to_dict('records'):
        candidate=candidate_record(raw)
        # The saved record only supplies confirmed lab-plan values and later-stage evidence.
        saved=store.latest_protocol(candidate['candidate_id'])
        stale=bool(saved and candidate_changed(saved['data'].get('candidate'),candidate))
        common=validate_candidate(candidate,reference,None if (stale or not saved) else saved['data'])
        common_by_key={s['property_key']:s for s in common['standards']}
        standards=store.standards(saved['id']) if saved else []
        by_key={s['property_key']:s for s in standards}
        real=next((e for e in reversed(store.experiments(saved['id'])) if e.get('source_type')=='REAL'),None) if saved and not stale else None
        quality='No REAL measurements'
        if real:
            qc=compute_qc(real,candidate['predicted'])
            quality=qc['qc_status']
        protocol_passed=common['protocol_passed']
        for key,review in zip(TARGETS,common['property_checks']):
            cs=common_by_key[key]
            s=by_key.get(key) or cs
            mapped=review['Result']=='Mapped; property not verified' and bool(review.get('Mapped method'))
            target=number(candidate['desired'].get(key)); predicted=number(candidate['predicted'].get(key))
            protocol_value=_protocol_test(common['protocol'],key)
            protocol_prediction=number(protocol_value.get('model_predicted')) if protocol_value else None
            prediction_matches=(predicted is not None and protocol_prediction is not None
                                and predicted==protocol_prediction)
            as_made_matches=bool(real and _recipe_matches(real.get('actual_model_inputs'),
                                                           candidate['model_inputs']))
            measured_check=property_check(s,real,candidate['predicted'])
            procedure_status=aggregate(procedure_checks(dict(s,property_key=key)))
            property_method_issues=[issue for issue in common['method_issues']
                                    if issue.startswith(DISPLAY_NAMES[key]+':')]
            standard_passed=mapped and not property_method_issues
            software_passed=protocol_passed and standard_passed
            reasons=common['protocol_issues']+common['input_issues']+property_method_issues
            if review['Result']!='Mapped; property not verified':
                reasons.append(review['Recipe-specific explanation'])
            if software_passed:
                mapping_status='Software-side method mapping and recipe applicability passed'
            elif review['Result']=='Method applicability unresolved':
                mapping_status='Method applicability unresolved'
            else:
                mapping_status='Method mapping check failed'
            rows.append({'Module':module or candidate.get('input_module',''), 'Recipe ID':candidate['candidate_id'],
                'Model':candidate.get('reverse_model'), 'Property':DISPLAY_NAMES[key],
                'Target value':target,'Predicted value':predicted,
                'Protocol prediction':protocol_prediction,
                'Prediction matches protocol':'Yes' if prediction_matches else 'No',
                'Actual measured value':number(measured_check['Measured value']),
                'Measured minus target':(number(measured_check['Measured value'])-target
                    if number(measured_check['Measured value']) is not None and target is not None else None),
                'As-made recipe matches protocol':'Yes' if as_made_matches else 'No',
                'Prediction minus target':predicted-target if predicted is not None and target is not None else None,
                'Method candidate':cs.get('standard_id',''),
                'Method mapping status':mapping_status,
                'Expert method review':'Verified' if by_key.get(key,{}).get('expert_verified') else 'Pending',
                'Protocol validation':'Passed' if protocol_passed else 'Failed',
                'Procedure criteria (separate)':procedure_status,
                'Measured result (separate)':measured_check['Result'],
                'Protocol result reason':measured_check['Reason'],
                'Acceptance minimum':measured_check['Minimum'],
                'Acceptance maximum':measured_check['Maximum'],
                'Acceptance source':measured_check['Criterion source'],
                'Software validation · 3.1 + 3.2':'PASS' if software_passed else 'FAIL',
                'Validation color':'Green' if software_passed else 'Red',
                'Measurement status':quality,'Experiment ID':(real or {}).get('experiment_id',''),
                'Reason':'; '.join(dict.fromkeys(reasons)) or '3.1 and 3.2 passed against the common protocol and method mapping. Expert approval, lab release, procedure audit, and REAL test results are separate.'})
    return rows


def mapping_row_style(row):
    color='background-color: #dcfce7; color: #166534' if row['Validation color']=='Green' else 'background-color: #fee2e2; color: #991b1b'
    return [color]*len(row)
