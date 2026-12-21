"""Dual-approval workflow.

System approval is SOFTWARE HANDOFF clearance ONLY. Expert approval is a separate
attestation. `approved_for_lab` is derived, never a value copied from a DNN.
"""
from __future__ import annotations
import hashlib
import json
from .engine import (TARGETS, DISPLAY_NAMES, as_python, boolean, number, timestamp,
                     validate_standard, approval_blockers, lab_plan_blockers)


def input_fingerprint(protocol: dict, standards: list[dict]) -> str:
    """Detect changes since an automated screening was saved."""
    doc={'protocol': protocol,
         'standards':sorted(standards,key=lambda x:x.get('property_key',''))}
    raw=json.dumps(as_python(doc),sort_keys=True,ensure_ascii=False,allow_nan=False)
    return hashlib.sha256(raw.encode('utf-8')).hexdigest()


def protocol_check_issues(protocol:dict) -> list[str]:
    """Draft completeness checks shared by individual and batch screening."""
    issues=list(protocol.get('screening',{}).get('hard_errors',[]))
    if not protocol.get('protocol_id'):
        issues.append('A saved Step 3.1 protocol ID is required.')
    if len(protocol.get('preparation_steps',[]))<5:
        issues.append('Step 3.1 preparation protocol is incomplete.')
    if not protocol.get('weighing_table'):
        issues.append('Material weighing worksheet is missing.')
    for test in TARGETS:
        match=next((x for x in protocol.get('requested_tests',[])
                    if x.get('property_key')==test),None)
        if not match or number(match.get('model_predicted')) is None:
            issues.append(f'{DISPLAY_NAMES[test]}: missing model prediction or required test entry.')
    return issues


def standard_check_results(standards:list[dict]):
    """Software-side mapping completeness; expert verification is reported separately."""
    issues, warnings, verified = [], [], []
    by_property={x.get('property_key'):x for x in standards}
    for test in TARGETS:
        entry=by_property.get(test)
        if not entry:
            issues.append(f'{DISPLAY_NAMES[test]}: no Step 3.2 mapping record exists.')
            continue
        try:
            mapped=validate_standard(entry)
        except ValueError as exc:
            issues.append(f'{DISPLAY_NAMES[test]}: invalid standards entry: {exc}')
            continue
        if not (mapped.get('software_mapping_complete') or mapped.get('expert_verified')):
            issues.append(f'{DISPLAY_NAMES[test]}: Step 3.2 software mapping has not been completed.')
            continue
        missing=[field for field in ('standard_body','standard_id','edition','title',
                                     'scope_notes','procedure_summary','evidence_url')
                 if not str(mapped.get(field) or '').strip()]
        if missing:
            issues.append(f'{DISPLAY_NAMES[test]}: standard mapping is incomplete; missing {", ".join(missing)}.')
            continue
        if mapped['mapping_status']=='EXPERT_VERIFIED_DIRECT_METHOD':
            verified.append(test)
        else:
            warnings.append(f'{DISPLAY_NAMES[test]}: documentary mapping is {mapped.get("software_mapping_status")}; expert review required before lab use.')
    return issues, warnings, verified


def run_automatic_screening(protocol:dict, standards:list[dict]) -> dict:
    """Assess readiness for NEXT SOFTWARE PHASE, not permission to test in a lab."""
    method_issues, method_warnings, verified = standard_check_results(standards)
    issues = protocol_check_issues(protocol) + method_issues
    from .verification import verification_blockers
    issues.extend(verification_blockers(standards))
    warnings = list(protocol.get('screening',{}).get('review_flags',[])) + method_warnings
    passed=len(issues)==0
    return {
        'system_approved':passed,
        'system_status':'READY_FOR_NEXT_SOFTWARE_PHASE' if passed else 'HOLD_SYSTEM_SCREEN_FAILED',
        'system_scope':'SOFTWARE_HANDOFF_ONLY_NOT_LAB_AUTHORIZATION',
        'system_reasons':issues if issues else ['Recipe structure, draft protocol and 3.2 mapping records passed automated software checks.'],
        'system_review_flags':list(dict.fromkeys(warnings)),
        'verified_direct_methods_count':len(verified),
        'standards_fully_verified':len(verified)==len(TARGETS),
        'source_three_flags_unchanged':True,
        'input_fingerprint':input_fingerprint(protocol,standards),
        'screened_at_utc':timestamp(),
    }


def resolve_approvals(protocol:dict, standards:list[dict], system_records:list[dict],
                      expert_reviews:list[dict]) -> dict:
    latest_sys=system_records[-1] if system_records else None
    fresh=bool(latest_sys and latest_sys.get('input_fingerprint')==input_fingerprint(protocol,standards))
    system_approved=bool(fresh and latest_sys.get('system_approved') is True)
    latest_expert=expert_reviews[-1] if expert_reviews else None
    expert_decision=latest_expert.get('decision','PENDING') if latest_expert else 'PENDING'
    expert_approved=(True if expert_decision=='APPROVED' else
                     None if expert_decision=='PENDING' else False)
    conditions=(
        bool(latest_expert)
        and all(latest_expert.get(k) is True for k in
                ('safety_confirmed','equipment_confirmed','method_comparability_confirmed'))
    )
    verified=all(next((validate_standard(s)['mapping_status']=='EXPERT_VERIFIED_DIRECT_METHOD'
                       for s in standards if s.get('property_key')==t),False) for t in TARGETS)
    from .verification import verification_blockers
    plan_issues=lab_plan_blockers(protocol)+verification_blockers(standards)
    lab=bool(system_approved and expert_approved is True and conditions and verified and not plan_issues
             and not protocol.get('screening',{}).get('hard_errors'))
    blockers=list(plan_issues)
    if not latest_sys: blockers.append('Automated system screening has not been run.')
    elif not fresh: blockers.append('Automated system screening is out of date; rerun it.')
    elif not system_approved: blockers.append('Automated system screening failed.')
    if expert_approved is None: blockers.append('Independent expert review is pending.')
    elif expert_approved is False:
        blockers.append(f'Expert decision: {expert_decision}. {latest_expert.get("reason", "")}'.strip())
    if not verified: blockers.append('All three applicable direct test methods (AFS / KS / ISO / ASTM) are not expert verified.')
    if expert_approved is True and not conditions:
        blockers.append('Safety, equipment or method comparability attestation is missing.')
    result = {
        'system_approved':system_approved,
        'system_status':('PENDING' if not latest_sys else
                         'STALE_RECHECK_REQUIRED' if not fresh else latest_sys['system_status']),
        'system_reason':(' | '.join(latest_sys.get('system_reasons',[])) if latest_sys else ''),
        'system_review_flags':latest_sys.get('system_review_flags',[]) if latest_sys and fresh else [],
        'expert_approved':expert_approved,
        'expert_decision':expert_decision,
        'expert_reason':latest_expert.get('reason','') if latest_expert else '',
        'approved_for_lab':lab,
        'ready_for_next_software_phase':system_approved,
        'lab_blockers':blockers,
    }
    from .explanations import system_explanations
    result['system_explanations']=system_explanations(result,protocol,standards)
    return result
