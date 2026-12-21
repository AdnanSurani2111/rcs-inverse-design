"""Module 3 batch validation, using the Module 3 core files unchanged (app/m3core).

The same function is used for the AI Inverse Design candidate recipes and for the
Module 4 Design of Experiments (DOE) batch, so the wording is identical everywhere.
No saved records are used here: expert review stays "Pending" and lab release stays
"Not released" until the expert and the laboratory act.
"""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

import pandas as pd

from ..m3core.batch import batch_overview
from ..m3core.common_validation import validate_candidate
from ..m3core.engine import COMPONENTS, PROCESS, TARGETS, DISPLAY_NAMES, candidate_record, as_python
from ..m3core.reasons import category, STYLE

REF = Path(__file__).resolve().parents[2] / "models_v4" / "reference_391_formulations.csv"

# Columns of the Module 3 overview table, in the order shown in the GUI.
COLUMNS = ["Candidate Recipe ID", "Overall software", "Main reason", "3.1 Protocol", "3.2 Standard mapping",
           "Expert review", "Lab release", "Reason / next action"]
EXTRA = ["Ready for next phase", "Procedure criteria", "Measured properties", "Verified direct methods",
         "Recipe values requiring attention"]
COLOURS = {k: v.split(";")[0].split(":")[1] for k, v in STYLE.items()}
TEXT_COLOURS = {k: v.split(";")[1].split(":")[1] for k, v in STYLE.items()}


FULL_NAMES = {"bending_strength_MPa": "Bending Strength [MPa]", "loi_pct": "Loss on Ignition (LOI) [%]",
              "afs_fn": "American Foundry Society Grain Fineness Number (AFS GFN) [dimensionless]"}


class _NoStore:
    """Stand-in for the Module 3 record store: nothing has been saved yet."""

    def latest_protocol(self, _cid):
        return None


@lru_cache(maxsize=1)
def reference() -> pd.DataFrame:
    return pd.read_csv(REF)


def module3_row(cid: str, inputs: dict, predicted: dict, desired: dict, audit: dict | None = None) -> dict:
    """One recipe in the column layout the Module 3 core reads."""
    row = {"candidate_id": cid, **{k: inputs.get(k) for k in (*COMPONENTS, *PROCESS)}}
    for t in TARGETS:
        row[f"surrogate_after_{t}"] = predicted.get(t)
        row[f"desired_{t}"] = desired.get(t)
    row.update(audit or {})
    return row


DISPLAY_FIX = {"Bending strength (MPa)": "Bending Strength [MPa]", "Loss on ignition (LOI, %)": "Loss on Ignition (LOI) [%]",
               "Grain fineness (AFS FN)": "American Foundry Society Grain Fineness Number (AFS GFN)"}


def full_names(text) -> str:
    """Module 3 short property names -> the complete names used everywhere in the GUI (display only)."""
    out = str(text)
    for a, b in DISPLAY_FIX.items():
        out = out.replace(a, b)
    return out


def _reason(text: str) -> dict:
    label, colour = category(text)
    return {"text": full_names(text), "category": label, "colour": colour,
            "bg": COLOURS.get(colour, "#f1f5f9"), "fg": TEXT_COLOURS.get(colour, "#334155")}


def overview(rows: list[dict], id_label: str = "Candidate Recipe ID") -> list[dict]:
    """Module 3 `batch_overview` for a list of recipes; adds coloured reason categories."""
    if not rows:
        return []
    out = []
    for r in batch_overview(pd.DataFrame(rows), reference(), _NoStore()):
        table = {id_label: r["Candidate"], **{c: full_names(r.get(c, "")) if isinstance(r.get(c), str) else r.get(c, "")
                                              for c in COLUMNS[1:] + EXTRA}}
        passed = r["Overall software"] == "Passed"
        out.append(as_python({
            "id": r["Candidate"], "pass": passed, "decision": r["Overall software"],
            "protocol_passed": r["3.1 Protocol"] == "Passed",
            "mapping_passed": str(r["3.2 Standard mapping"]).startswith("Passed"),
            "main_reason": r["Main reason"], "row": table,
            "reasons": [_reason(x) for x in r.get("_reasons", [])],
        }))
    return out


def table(results: list[dict]) -> pd.DataFrame:
    """CSV layout of the overview (same columns as the GUI table)."""
    return pd.DataFrame([{**v["row"], "Reasons in detail": " | ".join(
        f"[{x['category']}] {x['text']}" for x in v["reasons"])} for v in results])


def detail(row: dict) -> dict:
    """Module 3 protocol (step 3.1) and standard mapping (step 3.2) for one recipe."""
    cand = candidate_record(row)
    res = validate_candidate(cand, reference(), None)
    p = res["protocol"]
    keep = ("candidate_id", "status", "screening", "batch_sand_kg", "material_families", "resin_family_protocol",
            "weighing_table", "proposed_process", "process_approval", "execution_status", "preparation_steps",
            "requested_tests", "qc_plan", "lab_authorized", "real_experiment_performed", "disclaimer",
            "protocol_schema_version")
    std_keys = ("property_key", "property_name", "standard_body", "standard_id", "edition", "title", "scope_notes",
                "procedure_summary", "equipment", "evidence_url", "software_mapping_status", "software_confidence",
                "mapping_role", "document_access", "software_conclusion", "related_methods", "review_notes",
                "expert_verified")
    return as_python({
        "protocol": {k: p.get(k) for k in keep},
        "standards": [{**{k: s.get(k) for k in std_keys},
                       "property_name": FULL_NAMES.get(s.get("property_key"), s.get("property_name"))} for s in res["standards"]],
        "property_checks": res["property_checks"],
        "protocol_issues": [_reason(x) for x in res["protocol_issues"]],
        "input_issues": [_reason(x) for x in res["input_issues"]],
        "method_issues": [_reason(x) for x in res["method_issues"]],
        "property_issues": [_reason(x) for x in res["property_issues"]],
        "protocol_passed": res["protocol_passed"], "mapping_passed": res["mapping_passed"],
        "display_names": DISPLAY_NAMES,
    })


def doe_rows(batch: pd.DataFrame, desired: dict) -> list[dict]:
    """Module 4 DOE batch rows → Module 3 rows (predicted = ensemble mean)."""
    out = []
    for _, r in batch.iterrows():
        d = r.to_dict()
        out.append(module3_row(str(d["doe_id"]), d, {t: d.get(f"{t}_pred_mean") for t in TARGETS}, desired))
    return out
