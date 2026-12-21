"""Full forms of every abbreviation and readable names for every recipe field."""

GLOSSARY = {
    'AFS': 'American Foundry Society',
    'AFS FN': 'AFS Grain Fineness Number (average sand grain size)',
    'GFN': 'Grain Fineness Number',
    'KS': 'Korean Industrial Standards',
    'ISO': 'International Organization for Standardization',
    'ASTM': 'ASTM International (formerly American Society for Testing and Materials)',
    'LOI': 'Loss on Ignition (mass lost when the sand is burned; measures the organic binder)',
    'MPa': 'Megapascal (unit of strength / pressure)',
    'DOE': 'Design of Experiments (Module 4 next-batch recipes)',
    'L-BFGS-B': 'Limited-memory Broyden–Fletcher–Goldfarb–Shanno with Bounds (Module 2 optimizer)',
    'DNN': 'Deep Neural Network',
    'QC': 'Quality Control',
    'SD': 'Standard Deviation',
    'CV': 'Coefficient of Variation (SD ÷ mean × 100 %)',
    'SOP': 'Standard Operating Procedure',
    'Hexa': 'Hexamine (hexamethylenetetramine, the resin curing agent)',
    'Ca stearate': 'Calcium stearate (lubricant / release agent)',
    'STCA': 'Abbreviation used in the source data for the coating-mixing step (full form not recorded in the source files)',
    'PI90': '90 % prediction interval',
    'CSV': 'Comma-Separated Values file',
    'JSON': 'JavaScript Object Notation file',
    'PDF': 'Portable Document Format',
    'UTC': 'Coordinated Universal Time',
}

FEATURE_LABELS = {
    'resin_pct': 'Resin (% of dry sand)',
    'hexa_pct_of_resin': 'Hexa — hexamine curing agent (% of resin)',
    'organic_content_pct': 'Organic content = resin + hexa (% of dry sand)',
    'additive_pct_of_resin': 'Additional additive (% of resin)',
    'ca_stearate_pct': 'Ca stearate — calcium stearate (%)',
    'ca_stearate_missing': 'Calcium stearate value imputed? (1 = yes, placeholder)',
    'has_additive': 'Additional additive used? (1 = yes)',
    'resin_family_novolac': 'Resin type: novolac',
    'resin_family_resole': 'Resin type: resole',
    'resin_family_novolac_resole_blend': 'Resin type: novolac–resole blend',
    'resin_family_phenolic_furan': 'Resin type: phenolic–furan',
    'sand_family_silica': 'Sand type: silica',
    'sand_family_silica_slag_ceramic_blend': 'Sand type: silica–slag–ceramic blend',
    'sand_family_synthetic_spherical': 'Sand type: synthetic spherical',
    'sand_family_reclaimed': 'Sand type: reclaimed',
    'coating_temp_C': 'Coating temperature (°C)',
    'coating_temp_missing': 'Coating temperature imputed? (1 = yes, placeholder)',
    'mixing_capacity_kg': 'Factory mixer capacity (kg)',
    'cooling_water_pct': 'Cooling water (%)',
    'total_liquid_pct': 'Total liquid (%)',
    'stca_mixing_time_s': 'STCA coating-mixing time (seconds)',
    'stca_mixing_stages': 'STCA coating-mixing stages (1 or 2)',
    'factory_process_missing': 'Factory process values imputed? (1 = yes, placeholder)',
}

STATUS_TEXT = {
    'READY_FOR_NEXT_SOFTWARE_PHASE': 'Passed — ready for the next software step',
    'HOLD_SYSTEM_SCREEN_FAILED': 'Failed — corrections needed',
    'STALE_RECHECK_REQUIRED': 'Out of date — run the check again',
    'NOT_RUN': 'Not run yet',
    'PENDING': 'Not run yet',
    'PROVISIONAL_DIRECT_METHOD_CANDIDATE': 'Mapped (software) — expert verification pending',
    'PROVISIONAL_MAPPING_COMPLETE': 'Mapped (software) — expert verification pending',
    'MANUAL_PROVISIONAL_MAPPING': 'Mapped manually — expert verification pending',
    'EXPERT_VERIFIED_DIRECT_METHOD': 'Expert-verified direct method',
    'EXPERT_REVIEW_REQUIRED': 'Details entered — expert verification pending',
    'DIRECT_METHOD_NOT_VERIFIED': 'Not mapped',
    'DIRECT_METHOD': 'Direct test method (expert-verified)',
    'DIRECT_METHOD_CANDIDATE': 'Direct test method (candidate)',
    'SUPPORTING_ONLY': 'Supporting only (sieve equipment, not the full test)',
    'NO_DIRECT_METHOD_IDENTIFIED': 'No direct method exists',
}


def label(field):
    """Readable name of a recipe field, with abbreviations spelled out."""
    return FEATURE_LABELS.get(field, field)


def status_text(code):
    return STATUS_TEXT.get(str(code), str(code).replace('_', ' ').capitalize())
