"""Complete names used in every exported file — identical to frontend/src/labels.ts.

Convention: Complete Name (ABBREVIATION) [unit].
"""
from __future__ import annotations

PROPS = {
    "bending_strength_MPa": ("Bending Strength", None, "MPa"),
    "loi_pct": ("Loss on Ignition", "LOI", "%"),
    "afs_fn": ("American Foundry Society Grain Fineness Number", "AFS GFN", "dimensionless"),
}
FIELDS = {
    "resin_pct": ("Resin Content", None, "% of sand"),
    "hexa_pct_of_resin": ("Hexamine Curing Agent", "Hexa", "% of resin"),
    "organic_content_pct": ("Organic Content", None, "% of sand"),
    "additive_pct_of_resin": ("Additive", None, "% of resin"),
    "ca_stearate_pct": ("Calcium Stearate", "Ca-stearate", "%"),
    "coating_temp_C": ("Coating Temperature", None, "°C"),
    "mixing_capacity_kg": ("Mixer Capacity", None, "kg"),
    "cooling_water_pct": ("Cooling Water", None, "%"),
    "total_liquid_pct": ("Total Liquid", None, "%"),
    "stca_mixing_time_s": ("ST-CA Mixing Time", None, "s"),
    "stca_mixing_stages": ("ST-CA Mixing Stages", None, "1 or 2"),
    "raw_sand_gfn": ("Grain Fineness Number of the Raw Sand", "Raw Sand GFN", "dimensionless"),
    "sand_sphericity": ("Sand Sphericity", None, "0 to 1"),
    "novolac_share": ("Novolac Share of the Resin", None, "0 to 1"),
}
RESIN_NAMES = {"novolac": "Novolac Phenolic Resin", "resole": "Resole Phenolic Resin",
               "novolac_resole_blend": "Novolac–Resole Blend", "phenolic_furan": "Phenolic–Furan Resin"}
SAND_NAMES = {"silica": "Silica Sand", "silica_slag_ceramic_blend": "Silica–Slag–Ceramic Blend",
              "synthetic_spherical": "Synthetic Spherical Sand", "reclaimed": "Reclaimed Sand"}
PROFILE_NAMES = {"Factory": "Factory", "Literature_A": "Literature A", "Literature_B": "Literature B",
                 "Literature_C": "Literature C"}

ADDITIVES = (("add_bisphenol_bromide", "Brominated Bisphenol"), ("add_other_bromide", "Other Bromine Compound"),
             ("add_silicate_silane", "Silicate or Silane"), ("add_blowing_agent", "Blowing Agent"))


def additive_type(r) -> str:
    """Name of the additive group of one recipe row."""
    if float(r["has_additive"]) < .5:
        return "None"
    return next((n for k, n in ADDITIVES if float(r[k]) > .5), "Mineral or Other")


CANDIDATE_ID = "Candidate Recipe ID"
RANK = "Rank"


def name_of(key: str) -> str:
    n, a, _ = PROPS.get(key) or FIELDS.get(key) or (key, None, None)
    return f"{n} ({a})" if a else n


def label(key: str) -> str:
    _, _, u = PROPS.get(key) or FIELDS.get(key) or (key, None, None)
    return f"{name_of(key)} [{u}]" if u else name_of(key)
