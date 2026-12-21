"""Protocol and test-standard definition for EVERY resin family in the original data.

All four families in the original data are hot-coated (coating temperature 135–191 °C)
resin-coated sands that are cured by heat (shell process). The chemistry text explains
WHY each rule exists; the numeric limits are learned from the original data so that
they change automatically when the data is updated.
"""
from __future__ import annotations
import pandas as pd

RESIN_FLAGS = ['resin_family_novolac', 'resin_family_resole',
               'resin_family_novolac_resole_blend', 'resin_family_phenolic_furan']
TOLERANCE_FRACTION = 0.02   # same as engine.BOUNDARY_TOLERANCE_FRACTION
LOW_DATA_ROWS = 10
SAND_FLAGS = ['sand_family_silica', 'sand_family_silica_slag_ceramic_blend',
              'sand_family_synthetic_spherical', 'sand_family_reclaimed']

FAMILY_PROTOCOLS = {
    'novolac': {
        'name': 'Novolac phenolic resin',
        'chemistry': 'Two-step phenolic resin. It cannot cure on its own; hexa (hexamine) is the hardener '
                     'that cross-links it when heated.',
        'hexa_role': 'Required — hexa is the curing agent.',
        'coating': 'Hot-coat the dry sand with novolac, add hexa (normally dissolved in the cooling water), '
                   'mix until the coating is dry and free-flowing, then add calcium stearate.',
        'curing': 'Shell curing: blow or dump the coated sand into a heated pattern / core box; hexa releases '
                  'formaldehyde and cross-links the novolac.',
    },
    'resole': {
        'name': 'Resole phenolic resin',
        'chemistry': 'One-step phenolic resin that already contains reactive groups, so it cures by heat alone. '
                     'Hexa is not used.',
        'hexa_role': 'Not used — resole is self-curing.',
        'coating': 'Hot-coat the dry sand with resole without hexa; cool quickly to stop early curing, '
                   'then add calcium stearate.',
        'curing': 'Heat curing in a heated pattern / core box; the resole cross-links by itself.',
    },
    'novolac_resole_blend': {
        'name': 'Novolac–resole blend',
        'chemistry': 'Mixture of novolac and resole. The resole part self-cures; the novolac part needs some hexa, '
                     'so less hexa is used than for pure novolac.',
        'hexa_role': 'Reduced amount — only for the novolac part.',
        'coating': 'Hot-coat the dry sand with the blended resin, add the reduced hexa amount with the cooling '
                   'water, then add calcium stearate.',
        'curing': 'Heat curing in a heated pattern / core box (resole self-cure plus hexa cure of the novolac).',
    },
    'phenolic_furan': {
        'name': 'Phenolic–furan resin',
        'chemistry': 'Phenolic resin modified with furfuryl alcohol (furan). In the original data it is hot-coated '
                     'and cured by heat without hexa.',
        'hexa_role': 'Not used.',
        'coating': 'Hot-coat the dry sand with the phenolic–furan resin at the recorded coating temperature, '
                   'without hexa, then add calcium stearate.',
        'curing': 'Heat curing in a heated pattern / core box.',
    },
}

# Bending-strength method per resin family (LOI and AFS FN are sand tests: same for all).
BENDING_SCOPE = {
    'novolac': ('PRIMARY_METHOD_CANDIDATE', 'HIGH',
                'AFS 3306 is written for shell sand: hot-coated novolac + hexa cured in a heated box. '
                'This is the method\'s own material scope.'),
    'resole': ('FAMILY_METHOD_CANDIDATE', 'MEDIUM',
               'Applied because resole recipes in the original data are hot-coated and heat-cured like shell sand. '
               'The cure time / temperature for resole must be confirmed when the method is verified.'),
    'novolac_resole_blend': ('FAMILY_METHOD_CANDIDATE', 'MEDIUM',
                             'Applied because blend recipes in the original data are hot-coated and heat-cured like shell sand. '
                             'The cure schedule for the blend must be confirmed when the method is verified.'),
    'phenolic_furan': ('FAMILY_METHOD_CANDIDATE', 'LOW',
                       'Applied because phenolic–furan recipes in the original data are hot-coated (191 °C) and heat-cured. '
                       'Only 2 original-data rows exist; the binder scope must be confirmed when the method is verified.'),
}


def family_of(model_inputs: dict) -> str | None:
    active = [f.removeprefix('resin_family_') for f in RESIN_FLAGS if _num(model_inputs.get(f)) == 1]
    return active[0] if len(active) == 1 else None


def sand_of(model_inputs: dict) -> str | None:
    active = [f.removeprefix('sand_family_') for f in SAND_FLAGS if _num(model_inputs.get(f)) == 1]
    return active[0] if len(active) == 1 else None


def family_rules(reference: pd.DataFrame, tolerance_fraction: float | None = None) -> dict:
    """Per-family limits learned from the original data."""
    if reference is None or not len(reference) or not all(c in reference.columns for c in RESIN_FLAGS + SAND_FLAGS):
        return {}
    data = reference.copy()
    data['_resin'] = data[RESIN_FLAGS].apply(pd.to_numeric, errors='coerce').idxmax(axis=1).str.removeprefix('resin_family_')
    data['_sand'] = data[SAND_FLAGS].apply(pd.to_numeric, errors='coerce').idxmax(axis=1).str.removeprefix('sand_family_')
    rules = {}
    for family, rows in data.groupby('_resin'):
        hexa = pd.to_numeric(rows.get('hexa_pct_of_resin'), errors='coerce').dropna()
        rules[family] = {
            'rows': int(len(rows)),
            'hexa_min': float(hexa.min()) if len(hexa) else None,
            'hexa_max': float(hexa.max()) if len(hexa) else None,
            'sands': sorted(set(rows['_sand'])),
        }
    hexa_all = pd.to_numeric(data.get('hexa_pct_of_resin'), errors='coerce').dropna()
    fraction = TOLERANCE_FRACTION if tolerance_fraction is None else tolerance_fraction
    rules['_hexa_tolerance'] = float((hexa_all.max() - hexa_all.min()) * fraction) if len(hexa_all) else 0.0
    return rules


def family_checks(model_inputs: dict, reference: pd.DataFrame,
                  tolerance_fraction: float | None = None) -> tuple[list[str], list[str]]:
    """(errors, notes) of the resin-family protocol for one recipe."""
    errors, notes = [], []
    rules = family_rules(reference, tolerance_fraction)
    family = family_of(model_inputs)
    if not rules or family is None:
        return errors, notes
    rule = rules.get(family)
    name = FAMILY_PROTOCOLS.get(family, {}).get('name', family)
    if rule is None:
        errors.append(f'Resin family {name} does not occur in the original data; no protocol can be defined for it.')
        return errors, notes
    notes.append(f'Resin family: {name} — {rule["rows"]} recipes in the original data.')
    if rule['rows'] < LOW_DATA_ROWS:
        notes.append(f'Low data support: only {rule["rows"]} original recipes for {name}; '
                     'the model\'s predictions for this family are less reliable.')
    hexa = _num(model_inputs.get('hexa_pct_of_resin'))
    lo, hi = rule['hexa_min'], rule['hexa_max']
    tol = rules.get('_hexa_tolerance', 0.0)
    if hexa is not None and lo is not None and not (lo - tol - 1e-7 <= hexa <= hi + tol + 1e-7):
        limit = f'{lo:.4g}' if abs(hi - lo) < 1e-9 else f'{lo:.4g} – {hi:.4g}'
        errors.append(f'hexa_pct_of_resin={hexa:.4g} breaks the {name} protocol: the original data uses '
                      f'{limit} % hexa (± {tol:.2g} tolerance) for this family. {FAMILY_PROTOCOLS.get(family, {}).get("hexa_role", "")}')
    sand = sand_of(model_inputs)
    if sand and sand not in rule['sands']:
        errors.append(f'Resin–sand combination {name} + {sand} sand never occurs in the original data '
                      f'(this family is only recorded with: {", ".join(rule["sands"])}).')
    return errors, notes


def family_steps(family: str | None) -> dict:
    return FAMILY_PROTOCOLS.get(family or '', {})


def _num(v):
    try:
        x = float(v)
        return x if x == x else None
    except (TypeError, ValueError):
        return None
