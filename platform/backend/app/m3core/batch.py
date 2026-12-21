"""Read-only, current-input batch checks; no approvals or records are changed."""
from .approval import standard_check_results
from .common_validation import validate_candidate
from .engine import candidate_record, candidate_changed, TARGETS
from .verification import verification_summary, aggregate
from .reasons import main_categories


def batch_overview(recommendations, reference, store):
    rows = []
    for raw in recommendations.to_dict('records'):
        candidate = candidate_record(raw)
        saved = store.latest_protocol(candidate['candidate_id'])
        stale = bool(saved and candidate_changed(saved['data'].get('candidate'), candidate))
        result = validate_candidate(candidate, reference, None if (stale or not saved) else saved['data'])
        passed = result['protocol_passed'] and result['mapping_passed']
        row = {'Candidate': candidate['candidate_id'],
               'Overall software': 'Passed' if passed else 'Failed',
               'Ready for next phase': 'Ready' if passed else 'Not ready',
               '3.1 Protocol': 'Passed' if result['protocol_passed'] else 'Failed',
               '3.2 Standard mapping': 'Passed · software check' if result['mapping_passed'] else 'Failed',
               'Procedure criteria': 'Cannot verify', 'Measured properties': 'Missing',
               'Verified direct methods': '0 / 3', 'Expert review': 'Pending',
               'Lab release': 'Not released', 'Saved system check': 'Not run',
               'Recipe values requiring attention': ' | '.join(
                   result['input_issues'] + result['property_issues']),
               'Reason / next action': '', 'Protocol ID': ''}
        reasons = (result['protocol_issues'] + result['input_issues']
                   + result['method_issues'] + result['property_issues'])
        key_reasons = list(dict.fromkeys(result['protocol_issues'] + result['method_issues'] + result['property_issues']))
        row['Main reason'] = main_categories(key_reasons) or 'None — passed'
        row['_reasons'] = key_reasons
        if saved:
            # Later stages (expert review, procedure audit, measurements, lab release)
            # live in the saved record; they do not change the software result.
            protocol, pid = saved['data'], saved['id']
            standards = store.standards(pid)
            _, _, verified = standard_check_results(standards)
            approval = store.approvals(pid)
            verification = verification_summary(protocol, standards, store.experiments(pid))
            row['Procedure criteria'] = aggregate([{'Result': v['Procedure criteria']} for v in verification])
            row['Measured properties'] = aggregate([{'Result': v['Measured property']} for v in verification])
            if stale:
                row['Procedure criteria'] = 'Needs revision'
                row['Measured properties'] = 'Needs revision'
            row.update({'Protocol ID': pid, 'Verified direct methods': f'{len(verified)} / {len(TARGETS)}',
                        'Expert review': approval['expert_decision'].replace('_', ' ').title(),
                        'Saved system check': approval['system_status'].replace('_', ' ').title(),
                        'Lab release': 'Released' if approval['approved_for_lab'] and not stale else 'Not released'})
            if not passed and approval['system_approved']:
                # An earlier saved screening must not contradict the current 3.1 + 3.2 result.
                row['Saved system check'] = 'Out of date · current 3.1/3.2 not passed'
            if stale:
                reasons.append('Note: the saved protocol record differs from the current recipe; regenerate it before expert/lab steps. This does not change the software result.')
        if not result['protocol_issues'] + result['input_issues'] + result['method_issues'] + result['property_issues']:
            reasons.insert(0, '3.1 and 3.2 passed against the common protocol and method mapping. Expert approval, procedure review, measurements, and lab release remain separate.')
        row['Reason / next action'] = ' | '.join(reasons)
        rows.append(row)
    return rows


def batch_validation_status(rows):
    """A batch passes only when every candidate has a complete validation pass."""
    return 'Passed' if rows and all(row.get('Overall software')=='Passed' for row in rows) else 'Failed'


def status_style(value):
    value = str(value)
    if value.startswith('Passed') or value in ('Released', 'Ready'):
        return 'background-color: #dcfce7; color: #166534; font-weight: 600'
    if value in ('Failed', 'Not ready'):
        return 'background-color: #fee2e2; color: #991b1b; font-weight: 600'
    if value in ('Pending', 'Needs revision', 'Not released', 'Missing', 'Cannot verify'):
        return 'background-color: #fff7ed; color: #9a3412; font-weight: 600'
    return ''
