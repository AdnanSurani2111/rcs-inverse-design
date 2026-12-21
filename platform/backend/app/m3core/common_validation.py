"""Software validation (3.1 protocol + 3.2 method mapping) against ONE common rule set.

Every candidate is checked live with the SAME `screen_recipe` rules that the saved
system screening and `decide_csv.py` use, so all screens give the same answer.
A saved protocol only contributes the values the lab team confirmed (lab plan and
additive identity); everything else comes from the current CSV recipe.
"""
import pandas as pd
from .approval import protocol_check_issues, standard_check_results
from .engine import TARGETS, generate_protocol, provisional_standard
from .recipe_review import recipe_value_review

COMMON_PROTOCOL_ID = 'COMMON-3.1'


def common_standards(family=None):
    """The software method mapping for a resin family (LOI / AFS FN are the same for all)."""
    return [provisional_standard(key, family) for key in TARGETS]


def validate_candidate(candidate, reference=None, saved_protocol=None):
    from .families import family_of
    reference = pd.DataFrame() if reference is None else reference
    standards = common_standards(family_of(candidate['model_inputs']))
    saved_protocol = saved_protocol or {}
    lab_plan = saved_protocol.get('lab_plan') or {}
    identity = saved_protocol.get('additive_identity') or ''
    protocol = generate_protocol(candidate, reference, 1.0, identity, lab_plan=lab_plan)
    # A record ID is only assigned when a protocol is saved; the common check needs none.
    protocol['protocol_id'] = COMMON_PROTOCOL_ID
    protocol_errors = list(dict.fromkeys(protocol_check_issues(protocol)))
    checks = recipe_value_review(candidate, standards, reference, lab_plan)
    input_issues = [r['Recipe-specific explanation'] for r in checks[:-len(TARGETS)]
                    if r['Result'] != 'Input rule passed']
    property_checks = checks[-len(TARGETS):]
    property_issues = [r['Recipe-specific explanation'] for r in property_checks
                       if r['Result'] != 'Mapped; property not verified']
    method_errors, _, _ = standard_check_results(standards)
    mapping_passed = (not method_errors and not property_issues
                      and all(check.get('Mapped method') for check in property_checks))
    return {
        'protocol': protocol, 'standards': standards, 'property_checks': property_checks,
        'protocol_issues': protocol_errors, 'input_issues': input_issues,
        'method_issues': method_errors, 'property_issues': property_issues,
        # screen_recipe errors (inside protocol_errors) are the single source of truth.
        'protocol_passed': not protocol_errors,
        'mapping_passed': mapping_passed,
    }
