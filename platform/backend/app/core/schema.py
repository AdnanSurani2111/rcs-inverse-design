"""Canonical Tera26 RCS schema (D3 combined, aggregated).

Mirrors `data_schema_1105.json` v1.1 (2026-11-04).

The file the pipeline consumes is a single CSV in which rows with an
identical formulation have been averaged. `formulation_id` is the primary
key; `replicate_count` records how many original rows each one summarises
(used as sample weight during training).

Columns are grouped into:
  - identifier + metadata  (7 cols, not model inputs)
  - components             (15 cols, model inputs)
  - processes              (8 cols, model inputs) -- NEW in v1.1
  - properties / targets   (3 cols)
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple


ID_COLUMN: str = "formulation_id"

META_COLUMNS: List[str] = [
    "source_factory",
    "source_literature",
    "source_provenance",
    "replicate_count",
    "factory_row_count",
    "literature_row_count",
]

COMPONENT_FEATURES: List[str] = [
    "resin_pct",
    "hexa_pct_of_resin",
    "organic_content_pct",
    "additive_pct_of_resin",
    "ca_stearate_pct",
    "ca_stearate_missing",
    "has_additive",
    "resin_family_novolac",
    "resin_family_resole",
    "resin_family_novolac_resole_blend",
    "resin_family_phenolic_furan",
    "sand_family_silica",
    "sand_family_silica_slag_ceramic_blend",
    "sand_family_synthetic_spherical",
    "sand_family_reclaimed",
]

PROCESS_FEATURES: List[str] = [
    "coating_temp_C",
    "coating_temp_missing",
    "mixing_capacity_kg",
    "cooling_water_pct",
    "total_liquid_pct",
    "stca_mixing_time_s",
    "stca_mixing_stages",
    "factory_process_missing",
]

# Material descriptors added with the corrected data of 2026-12-17. They are optional in an uploaded file:
# a missing column or an empty cell gets the value of an ordinary recipe (see DESCRIPTOR_DEFAULTS).
DESCRIPTOR_FEATURES: List[str] = [
    "sand_sphericity", "novolac_share", "bisphenol_share", "lubricant_in_resin",
    "add_bisphenol_bromide", "add_other_bromide", "add_silicate_silane", "add_blowing_agent",
    "test_VDG", "raw_sand_gfn", "raw_sand_gfn_missing",
]
DESCRIPTOR_DEFAULTS: Dict[str, float] = {
    "sand_sphericity": 0.84, "bisphenol_share": 0.0, "lubricant_in_resin": 0, "add_bisphenol_bromide": 0,
    "add_other_bromide": 0, "add_silicate_silane": 0, "add_blowing_agent": 0, "test_VDG": 0,
}
RAW_SAND_GFN_FILL: float = 58.0

INPUT_FEATURES: List[str] = COMPONENT_FEATURES + PROCESS_FEATURES + DESCRIPTOR_FEATURES

TARGETS: List[str] = [
    "bending_strength_MPa",
    "loi_pct",
    "afs_fn",
]

ONE_HOT_GROUPS: Dict[str, List[str]] = {
    "resin_family": [
        "resin_family_novolac", "resin_family_resole",
        "resin_family_novolac_resole_blend", "resin_family_phenolic_furan",
    ],
    "sand_family": [
        "sand_family_silica", "sand_family_silica_slag_ceramic_blend",
        "sand_family_synthetic_spherical", "sand_family_reclaimed",
    ],
    "source": ["source_factory", "source_literature"],
}

# Observed ranges on the real D3_combined_3targets_with_process_1105_v2.csv.
# These are the DESIRED-TARGET bounds for reverse design — stay within the
# training-observed range unless the user explicitly opts into extrapolation.
# Enforced server-side.
OBSERVED_TARGET_RANGES: Dict[str, Tuple[float, float]] = {
    "bending_strength_MPa": (1.422, 10.167),
    "loi_pct":              (1.127, 4.200),
    "afs_fn":               (40.690, 107.000),
}


VALID_RANGES: Dict[str, Tuple[float, float]] = {
    # Components
    "resin_pct": (0.3, 10.0),
    "hexa_pct_of_resin": (0.0, 40.0),
    "organic_content_pct": (0.3, 15.0),
    "additive_pct_of_resin": (0.0, 400.0),
    "ca_stearate_pct": (0.0, 1.0),
    # Processes (v1.1)
    "coating_temp_C": (50.0, 300.0),
    "mixing_capacity_kg": (100.0, 2000.0),
    "cooling_water_pct": (0.0, 5.0),
    "total_liquid_pct": (0.0, 5.0),
    "stca_mixing_time_s": (0.0, 60.0),
    "stca_mixing_stages": (1.0, 2.0),
    "sand_sphericity": (0.5, 1.0),
    "novolac_share": (0.0, 1.0),
    "bisphenol_share": (0.0, 1.0),
    "raw_sand_gfn": (20.0, 200.0),
    # Targets
    "bending_strength_MPa": (0.3, 25.0),
    "loi_pct": (0.2, 10.0),
    "afs_fn": (20.0, 200.0),
}

UNIT_CONVERSIONS: Dict[str, float] = {
    "kg/cm2->MPa": 0.0980665,
    "psi->MPa": 0.00689476,
    "N/cm2->MPa": 0.01,
}

ORGANIC_IDENTITY_TOL: float = 0.01
MIN_ROWS_FOR_MODELLING: int = 20


@dataclass
class ColumnMeta:
    name: str
    role: str
    dtype: str
    nullable: bool
    unit: Optional[str] = None
    valid_min: Optional[float] = None
    valid_max: Optional[float] = None


def all_columns() -> List[str]:
    """Canonical column order: id | meta | components | processes | targets."""
    return [ID_COLUMN] + META_COLUMNS + INPUT_FEATURES + TARGETS
