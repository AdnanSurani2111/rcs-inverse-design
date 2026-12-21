"""Compare entered procedure settings and REAL results with sourced criteria.

Passing these checks is not certification of a complete standard or lab practice.
"""
from .engine import number, compute_qc, DISPLAY_NAMES, TARGETS

PARAMETERS = {
    'bending_strength_MPa': [
        ('width_mm','Specimen width','mm'), ('depth_mm','Specimen depth','mm'),
        ('length_mm','Specimen length','mm'), ('span_mm','Support span','mm'),
        ('loading_rate','Loading rate','mm/min'), ('cure_temperature','Curing temperature','°C'),
        ('cure_time','Curing duration','min'), ('conditioning_time','Conditioning duration','min')],
    'loi_pct': [('sample_mass','Initial dry sample mass','g'),
        ('furnace_temperature','Furnace temperature','°C'), ('heating_time','Heating duration','min'),
        ('drying_temperature','Drying temperature','°C'), ('drying_time','Drying duration','min'),
        ('cooling_time','Cooling duration','min'), ('balance_resolution','Balance resolution','g')],
    'afs_fn': [('sample_mass','Dry sample mass','g'), ('shaking_time','Sieve shaking time','min')],
}


def compare_range(actual, minimum, maximum, source):
    low, high, value = number(minimum), number(maximum), number(actual)
    if any(raw not in (None, '') and number(raw) is None for raw in (minimum, maximum)):
        return 'Cannot verify', 'A limit is not a finite number.'
    if low is not None and high is not None and low > high:
        return 'Cannot verify', 'Minimum exceeds maximum; correct the criterion.'
    if not str(source or '').strip() or (low is None and high is None):
        return 'Cannot verify', 'Record acceptance limits and their document/clause or project source.'
    if actual in (None, ''):
        return 'Missing', 'Enter the procedure value or measured result.'
    if value is None:
        return 'Failed', 'Entered value is not a finite number.'
    passed = (low is None or value >= low) and (high is None or value <= high)
    return ('Passed', 'Within the entered limits.') if passed else ('Failed', 'Outside the entered limits.')


def aggregate(rows):
    states = {r['Result'] for r in rows}
    for state in ('Failed', 'Cannot verify', 'Missing'):
        if state in states:
            return state
    return 'Passed' if rows else 'Cannot verify'


def procedure_checks(standard):
    target = standard['property_key']
    plan = standard.get('verification_plan', {})
    current = plan.get('method_id') == standard.get('standard_id') and plan.get('edition') == standard.get('edition')
    rules = plan.get('parameters', {}) if current else {}
    rows = []
    for key, label, unit in PARAMETERS[target]:
        r = rules.get(key, {})
        status, reason = compare_range(r.get('value'), r.get('minimum'), r.get('maximum'), r.get('source'))
        rows.append({'Check': label, 'Unit': unit, 'Entered value': r.get('value'),
                     'Minimum': r.get('minimum'), 'Maximum': r.get('maximum'),
                     'Criterion source': r.get('source', ''), 'Result': status, 'Reason': reason})
    if standard.get('standard_id') == 'AFS 3306-11-S':
        for label, value, choices in [
            ('Historical bending condition', standard.get('historical_test_condition'), ['room temperature']),
            ('Specimen preparation', standard.get('preparation_method'), ['AFS 3310-19-S','AFS 3311-19-S'])]:
            status = 'Missing' if not value else 'Passed' if str(value).strip().casefold() in [c.casefold() for c in choices] else 'Failed'
            rows.append({'Check': label, 'Unit': '', 'Entered value': value,
                         'Criterion source': 'Handbook reproduction; publisher confirmation pending',
                         'Result': status, 'Reason': 'Required: ' + ' or '.join(choices)})
    return rows


def property_check(standard, experiment, predicted):
    target = standard['property_key']
    plan = standard.get('verification_plan', {})
    acceptance = plan.get('acceptance', {}) if (plan.get('method_id') == standard.get('standard_id') and plan.get('edition') == standard.get('edition')) else {}
    value = None
    if not experiment or experiment.get('source_type') != 'REAL':
        status, reason = 'Missing', 'No REAL measurements available. Predictions and demo values are not test evidence.'
    else:
        qc = compute_qc(experiment, predicted)
        value = {'bending_strength_MPa': qc['bending_mean_MPa'], 'loi_pct': qc['loi_mean_pct'], 'afs_fn': qc['afs_fn']}[target]
        if qc['qc_status'] != 'QC_RULES_SATISFIED':
            status, reason = 'Cannot verify', 'Real record requires QC review: ' + '; '.join(qc['qc_issues'])
        else:
            status, reason = compare_range(value, acceptance.get('minimum'), acceptance.get('maximum'), acceptance.get('source'))
    return {'Property': DISPLAY_NAMES[target], 'Measured value': value,
            'Minimum': acceptance.get('minimum'), 'Maximum': acceptance.get('maximum'),
            'Criterion source': acceptance.get('source',''), 'Result': status, 'Reason': reason,
            'Experiment ID': (experiment or {}).get('experiment_id','')}


def verification_summary(protocol, standards, experiments):
    real = next((e for e in reversed(experiments) if e.get('source_type') == 'REAL'), None)
    by_key = {s['property_key']: s for s in standards}
    output = []
    for target in TARGETS:
        entry = by_key.get(target, {'property_key': target})
        output.append({'Property': DISPLAY_NAMES[target], 'Method': entry.get('standard_id',''),
            'Procedure criteria': aggregate(procedure_checks(entry)),
            'Measured property': property_check(entry, real, protocol['candidate']['predicted'])['Result'],
            'Full standard compliance': 'Not established'})
    return output


def verification_blockers(standards):
    return [f"{DISPLAY_NAMES[s['property_key']]}: recorded procedure criteria are not satisfied."
            for s in standards if s.get('verification_plan') and aggregate(procedure_checks(s)) != 'Passed']
