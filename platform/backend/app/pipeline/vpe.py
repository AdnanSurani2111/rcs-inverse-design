"""Validation Protocol Engine (VPE): 3.1 draft protocol, 3.2 KS/ISO/ASTM mapping, 3.3 feedback form.

Reproduces the record formats of the project's VPE outputs (``VPE-3.1-*.json/.txt/_weighing.csv``,
``VPE-3.2-*_standards_mapping.json/.csv/.txt``, ``*_integrated_protocol.json``,
``3_3/records/FB-*.json`` and ``feedback_summary.csv``) and the same safety rules:

* everything is a DRAFT, never approved for lab execution (expert approval is task 3.4);
* calcium stearate is never weighed when its missing-data flag is 1;
* a "real laboratory" feedback record is refused while the protocol is not expert-approved;
* no PASS/FAIL is decided without expert-approved acceptance criteria.
"""
from __future__ import annotations

import csv
import io
import json
import math
import re
import secrets
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from app.core.schema import VALID_RANGES

# Physically possible measured values (same limits as Module 1 data cleaning).
# Values outside these limits are typing errors and are refused.
MEASURED_LIMITS = {k: VALID_RANGES[k] for k in ("bending_strength_MPa", "loi_pct", "afs_fn")}

CATALOG = json.loads((Path(__file__).resolve().parents[2] / "vpe_data" / "standards_catalog.json").read_text(encoding="utf-8"))

PROPS = {
    "bending_strength_MPa": {"name": "Bending Strength", "form_name": "Bending Strength", "unit": "MPa"},
    "loi_pct": {"name": "Loss on Ignition (LOI)", "form_name": "Loss on Ignition (LOI)", "unit": "%"},
    "afs_fn": {"name": "American Foundry Society Grain Fineness Number (AFS GFN)",
               "form_name": "American Foundry Society Grain Fineness Number (AFS GFN)", "unit": "dimensionless"},
}
STATUS_31 = "DEMO_DRAFT_NOT_APPROVED_FOR_LAB_USE"
STATUS_INTEGRATED = "DEMO_DRAFT_STANDARDS_REVIEW_REQUIRED_NOT_FOR_LAB_USE"
SAMPLE_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")


class VPEError(ValueError):
    pass


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _fmt(v: Optional[float], nd: int = 4) -> str:
    return "NOT CALCULATED" if v is None else f"{v:.{nd}f}"


# ------------------------------------------------------------------------------------------
# 3.1 Protocol generation
# ------------------------------------------------------------------------------------------
def generate_31(candidate: Dict[str, Any], settings: Dict[str, Any]) -> Dict[str, Any]:
    """``candidate`` is one reverse-design recipe (see reverse_v2) plus requested targets."""
    f = candidate["features"]
    for k in ("resin_pct", "hexa_pct_of_resin", "additive_pct_of_resin"):
        v = f.get(k)
        if v is None or not math.isfinite(float(v)):
            raise VPEError(f"Recipe field '{k}' is missing or not a number.")
        if float(v) < 0:
            raise VPEError(f"Recipe field '{k}' is negative.")
    batch = float(settings.get("sand_batch_mass_g", 1000))
    if not (0 < batch <= 1_000_000):
        raise VPEError("Sand batch mass must be between 0 and 1,000,000 g.")
    reps = int(settings.get("replicate_count", 3))
    if not (1 <= reps <= 20):
        raise VPEError("Replicate count must be between 1 and 20.")
    mix_min = float(settings.get("mix_minutes", 5))
    cond_c = float(settings.get("conditioning_C", 25))
    cond_h = float(settings.get("conditioning_hours", 24))
    for name, v in (("mixing duration", mix_min), ("conditioning hours", cond_h)):
        if not (0 < v <= 1000):
            raise VPEError(f"The {name} must be a positive number.")

    cid = candidate["recipe_id"]
    pid = f"VPE-3.1-{cid}"
    resin_family = {"novolac": "Novolac phenolic resin", "resole": "Resole phenolic resin",
                    "novolac_resole_blend": "Novolac–resole blend", "phenolic_furan": "Phenolic–furan resin"}.get(
        candidate.get("resin_family"), "Novolac phenolic resin" if f.get("resin_family_novolac") == 1 else "Other resin")
    sand = candidate.get("sand", "Unknown")
    recipe = {
        "resin_family": resin_family, "sand_family": sand,
        "resin_pct": round(float(f["resin_pct"]), 4), "hexa_pct_of_resin": round(float(f["hexa_pct_of_resin"]), 4),
        "organic_content_pct_reported": round(float(f["organic_content_pct"]), 4),
        "additive_pct_of_resin": round(float(f["additive_pct_of_resin"]), 4),
        "ca_stearate_pct": f.get("ca_stearate_pct"), "has_additive": int(f["has_additive"]),
        "ca_stearate_missing_flag": int(f["ca_stearate_missing"]),
        "coating_temp_missing_flag": int(f["coating_temp_missing"]),
        "process": {
            "mixing_capacity_kg": f.get("mixing_capacity_kg"), "cooling_water_pct": round(float(f["cooling_water_pct"]), 4),
            "total_liquid_pct": round(float(f["total_liquid_pct"]), 4),
            "stca_mixing_time_s": round(float(f["stca_mixing_time_s"]), 4),
            "stca_mixing_stages": int(f["stca_mixing_stages"]),
        },
    }

    issues: List[str] = []
    org = float(f["resin_pct"]) * (1 + float(f["hexa_pct_of_resin"]) / 100)
    if abs(org - float(f["organic_content_pct"])) > 0.01:
        issues.append("Organic content inconsistent with resin_pct * (1 + hexa_pct_of_resin/100). Do not auto-correct.")
    if int(f["has_additive"]) != int(float(f["additive_pct_of_resin"]) > 0):
        issues.append("has_additive flag disagrees with additive_pct_of_resin; confirm whether an additive is used.")
    if int(f["ca_stearate_missing"]) == 1:
        issues.append("ca_stearate_missing_flag=1: calcium stearate value may be imputed/missing; do not calculate weighing mass.")
    if int(f["coating_temp_missing"]) == 1:
        issues.append("coating_temp_missing_flag=1: coating temperature was not recorded for this recipe type; the "
                      "process temperature must come from the plant SOP.")
    for i in ((candidate.get("validation") or {}).get("reasons") or []):
        issues.append(f"Recipe validation ({i['category']}): {i['text']}")
    if candidate.get("novelty") == "high":
        issues.append("Recipe is far (>= 1 SD in model input space) from every measured factory recipe; "
                      "model prediction is less reliable.")

    resin_g = batch * float(f["resin_pct"]) / 100
    weigh = [
        {"material": "Sand", "amount_g": round(batch, 4), "basis": "assumed input sand batch mass", "status": "DEMO_ONLY"},
        {"material": "Resin", "amount_g": round(resin_g, 4), "basis": "ASSUMED resin % of sand mass", "status": "DEMO_ONLY"},
        {"material": "Hexa", "amount_g": round(resin_g * float(f["hexa_pct_of_resin"]) / 100, 4),
         "basis": "% of calculated resin mass", "status": "DEMO_ONLY"},
        {"material": "Other additive", "amount_g": round(resin_g * float(f["additive_pct_of_resin"]) / 100, 4),
         "basis": "% of calculated resin mass", "status": "DEMO_ONLY"},
        {"material": "Calcium stearate",
         "amount_g": None if int(f["ca_stearate_missing"]) == 1 else round(batch * float(f["ca_stearate_pct"]) / 100, 4),
         "basis": ("percent basis unconfirmed, missing-data flag must be checked"
                   if int(f["ca_stearate_missing"]) == 1 else "ASSUMED % of sand mass"),
         "status": "EXPERT_CONFIRMATION_REQUIRED"},
    ]
    sand_mat = f"{resin_family} resin / {sand} sand"
    steps = [
        ("Recipe check", f"Identify candidate {cid} and confirm {sand_mat}.", "REVIEW_REQUIRED"),
        ("Weighing", f"For an ASSUMED {batch:g} g sand batch, use the illustrative mass table. Confirm all percentage "
                     "bases, including calcium stearate, before any actual weighing.", "ASSUMED_NOT_LAB_APPROVED"),
        ("Mixing", f"ASSUMED sequence: sand → resin → hexa → other additive. ASSUMED mixing duration: {mix_min:g} minutes. "
                   f"Recipe process settings: {int(f['stca_mixing_stages'])}-stage ST-CA, {float(f['stca_mixing_time_s']):.2f} s "
                   f"ST-CA time, {f.get('mixing_capacity_kg'):g} kg mixer. Actual SOP and safety conditions are missing.",
         "ASSUMED_NOT_LAB_APPROVED"),
        ("Specimen preparation", f"ASSUMED replicate count: {reps}. Mold geometry, actual method, required number per "
                                 "property and labeling plan: PENDING LAB SOP.", "SOP_REQUIRED"),
        ("Conditioning", f"ASSUMED demonstration setting: {cond_c:g} °C for {cond_h:g} hours. Do not use without lab approval.",
         "ASSUMED_NOT_LAB_APPROVED"),
        ("Test method handoff", "Request methods for Bending Strength, Loss on Ignition (LOI) and American Foundry Society Grain Fineness Number (AFS GFN): AFS 3306, AFS 5100, AFS 1105 + 1106. Official KS/ISO/ASTM "
                                "standard selection is Task 3.2.", "TASK_3.2_PENDING"),
        ("Measurement record", "Create empty fields for lab-measured Bending Strength, LOI and AFS GFN. Measurements will be "
                               "entered only after physical testing (3.4 Feedback).", "NO_LAB_DATA_YET"),
        ("Approval gate", "Expert must confirm the recipe, weighing basis, mixing, specimen conditions and test methods "
                          "before any physical lab experiment.", "NOT_APPROVED"),
    ]
    targets = candidate.get("targets", {})
    tests = [{"property_key": k, "name": p["name"], "unit": p["unit"],
              "target_assumed_or_requested": targets.get(k),
              "model_predicted": round(float(candidate["predicted"][k]), 4) if k in candidate["predicted"] else None,
              "actual_lab_value": None, "method": "PENDING_3.2_STANDARDS_MAPPING"}
             for k, p in PROPS.items()]
    missing = [
        "Independent confirmation of resin_pct percentage basis",
        "Approved mixing sequence, duration, equipment, material grades and safety SOP",
        "Calcium stearate amount and percentage basis",
        "Coating temperature and plant process settings (not recorded for factory-type recipes)",
        "Specimen geometry, sample count, preparation, conditioning and storage methods",
        "Official test standards and equipment (Task 3.2)",
        "Laboratory measured values and acceptance criteria (later tasks)",
    ]
    return {
        "protocol_id": pid, "task": "3.1 Protocol Generation", "generation_time_utc": _now(),
        "status": STATUS_31, "candidate_id": cid,
        "source_model": f"AI Inverse Design with the {candidate.get('variant', 'forward')} DNN (Reverse + Forward pair) "
                        f"+ multi-start L-BFGS-B (source profile: {candidate.get('family', 'n/a')})",
        "recipe": recipe,
        "assumed_lab_settings": {
            "demo_only": True, "sand_batch_mass_g": batch, "resin_pct_basis_assumption": "percent_of_sand_mass",
            "replicate_count": reps, "assumed_mixing_order": ["sand", "resin", "hexa", "other additive"],
            "assumed_mix_minutes": mix_min, "assumed_conditioning_C": cond_c, "assumed_conditioning_hours": cond_h,
            "notes": "All lab settings are ASSUMED FOR CODE TESTING ONLY. Actual lab SOP, material grades, sample geometry "
                     "and safety conditions are unknown. Not for lab execution."},
        "recipe_review_issues": issues, "illustrative_weighing_table": weigh,
        "preparation_steps": [{"number": i + 1, "stage": s, "instruction": t, "status": st}
                              for i, (s, t, st) in enumerate(steps)],
        "requested_tests": tests, "missing_real_lab_details": missing,
        "approval_status": "NOT_APPROVED", "actual_experiment_performed": False,
    }


def render_31_txt(p: Dict[str, Any]) -> str:
    r = p["recipe"]
    out = ["VALIDATION PROTOCOL ENGINE — TASK 3.1", "=== SOFTWARE DRAFT — NOT AN APPROVED LAB SOP ===",
           f"Protocol ID: {p['protocol_id']}", f"Candidate: {p['candidate_id']} | Source: {p['source_model']}",
           f"Status: {p['status']}", "", "A. RECIPE INFORMATION"]
    for k, v in r.items():
        if k == "process":
            for kk, vv in v.items():
                out.append(f"  {kk}: {vv}")
        else:
            out.append(f"  {k}: {v}")
    out += ["", "B. ILLUSTRATIVE WEIGHING TABLE (ASSUMED)"]
    for w in p["illustrative_weighing_table"]:
        amt = "NOT CALCULATED" if w["amount_g"] is None else f"{w['amount_g']:.4f} g"
        out.append(f"  {w['material']}: {amt} | {w['basis']} | {w['status']}")
    out += ["", "C. DRAFT PREPARATION STEPS"]
    for s in p["preparation_steps"]:
        out.append(f"  {s['number']}. [{s['stage']}] {s['instruction']} ({s['status']})")
    out += ["", "D. REQUESTED TESTS — PREDICTIONS ARE NOT LAB RESULTS"]
    for t in p["requested_tests"]:
        tgt = "not requested" if t["target_assumed_or_requested"] is None else f"{t['target_assumed_or_requested']:.3f} {t['unit']}"
        out.append(f"  {t['name']}: target={tgt}; model predicted={t['model_predicted']:.3f} {t['unit']}; lab result=PENDING")
    out += ["", "E. RECIPE REVIEW WARNINGS"] + [f"  - {i}" for i in p["recipe_review_issues"] or ["none"]]
    out += ["", "F. MISSING REAL LAB INFORMATION"] + [f"  - {m}" for m in p["missing_real_lab_details"]]
    out += ["", "Next: get lab SOP and verified material composition; Task 3.2 maps official standards.",
            "WARNING: None of the mixing/conditioning/test conditions are scientifically validated by this draft."]
    return "\n".join(out) + "\n"


def weighing_csv(p: Dict[str, Any]) -> str:
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=["material", "amount_g", "basis", "status"])
    w.writeheader()
    for row in p["illustrative_weighing_table"]:
        w.writerow({**row, "amount_g": "" if row["amount_g"] is None else row["amount_g"]})
    return "﻿" + buf.getvalue()


# ------------------------------------------------------------------------------------------
# 3.2 Standards mapping (KS / ISO / ASTM only)
# ------------------------------------------------------------------------------------------
def generate_32(p31: Dict[str, Any]) -> Dict[str, Any]:
    maps = []
    for t in p31["requested_tests"]:
        base = CATALOG["catalog"].get(t["property_key"])
        if base is None:
            maps.append({"input": t["property_key"], "matched_property": None, "display_name": t["name"], "unit": t["unit"],
                         "mapping_status": "PROPERTY_NOT_RECOGNIZED", "ks_status": "NOT_MAPPED", "iso_status": "NOT_MAPPED",
                         "astm_status": "NOT_MAPPED", "direct_methods": [], "supporting_standards": [],
                         "historical_references": [], "reference_only": [], "equipment_to_confirm": [],
                         "procedure_summary": "Property not in the standards catalog; expert mapping required.",
                         "required_expert_inputs": ["Identify an applicable KS/ISO/ASTM method"],
                         "warnings": ["No mapping available."], "approval_status": "NOT_APPROVED"})
        else:
            maps.append({"input": t["property_key"], **json.loads(json.dumps(base))})
        maps[-1].update({"target_assumed_or_requested": t["target_assumed_or_requested"],
                         "model_predicted": t["model_predicted"], "actual_lab_value": None})
    n = len(maps)
    recognized = sum(1 for m in maps if m["matched_property"])
    direct = sum(1 for m in maps if m["direct_methods"])
    return {
        "task": "3.2 KS/ISO/ASTM Mapping ONLY", "protocol_id": p31["protocol_id"], "candidate_id": p31["candidate_id"],
        "generated_at_utc": _now(), "source_protocol_status": p31["status"],
        "standards_review_status": "DRAFT_EXPERT_REVIEW_REQUIRED", "laboratory_approved": False,
        "property_name_coverage": f"{recognized}/{n}", "direct_method_candidate_coverage": f"{direct}/{n}",
        "direct_method_unconfirmed_count": n - direct, "all_ks_iso_astm_direct_methods_confirmed": direct == n,
        "standards_portals": CATALOG["standards_portals"], "standards_mappings": maps,
        "next_required_action": CATALOG["next_required_action"],
    }


def mapping_rows(p32: Dict[str, Any]) -> List[Dict[str, Any]]:
    rows = []
    for m in p32["standards_mappings"]:
        std = [(s, "supporting") for s in m["supporting_standards"]] + [(s, "reference") for s in m["reference_only"]] + \
              [(s, "direct") for s in m["direct_methods"]]
        if not std:
            rows.append({"property": m["input"], "mapped_property": m["matched_property"], "standard_body": "",
                         "designation": "", "role": "NO_METHOD", "status": m["mapping_status"], "source": "",
                         "approval_status": m["approval_status"]})
        for s, _ in std:
            rows.append({"property": m["input"], "mapped_property": m["matched_property"], "standard_body": s["body"],
                         "designation": s["designation"], "role": s["role"], "status": s["status"],
                         "source": s.get("source", ""), "approval_status": m["approval_status"]})
    return rows


def render_32_txt(p32: Dict[str, Any]) -> str:
    out = ["TASK 3.2 — KS / ISO / ASTM STANDARDS MAPPING ONLY", "=" * 72, f"Protocol: {p32['protocol_id']}",
           f"STATUS: {p32['standards_review_status']}", "NOT FOR LAB EXECUTION: yes",
           f"Property-name coverage: {p32['property_name_coverage']}",
           f"Direct method candidate coverage: {p32['direct_method_candidate_coverage']}", ""]
    for i, m in enumerate(p32["standards_mappings"], 1):
        out += [f"{i}. {m['display_name']} ({m['unit']})", f"   Mapping: {m['mapping_status']}",
                "   Direct method: " + ("; ".join(s["designation"] for s in m["direct_methods"])
                                        or "NOT CONFIRMED (cannot release for lab use)")]
        out += [f"   Supporting equipment spec ONLY: {s['designation']}" for s in m["supporting_standards"]]
        out += [f"   RELATED METHOD NOT SELECTED: {s['designation']} (scope mismatch)" for s in m["reference_only"]]
        out += [f"   KS: {m['ks_status']}", f"   ISO: {m['iso_status']}", f"   ASTM: {m['astm_status']}",
                f"   Equipment to confirm: {', '.join(m['equipment_to_confirm'])}",
                f"   Summary (not full standard): {m['procedure_summary']}", "   Expert confirmation needed:"]
        out += [f"     - {x}" for x in m["required_expert_inputs"]] + [""]
    out += ["FINAL: DRAFT — Expert must confirm applicability, method revision, and full controlled SOP.",
            "Do not substitute concrete/cement test standards for foundry resin-coated sand.",
            "Actual lab results: none. Software mapping is NOT experimental validation."]
    return "\n".join(out) + "\n"


def integrated(p31: Dict[str, Any], p32: Dict[str, Any]) -> Dict[str, Any]:
    d = json.loads(json.dumps(p31))
    d["task"] = "3.1 Draft Protocol + 3.2 Standards Mapping"
    d["status"] = STATUS_INTEGRATED
    d["standards_mapping"] = p32
    return d


# ------------------------------------------------------------------------------------------
# 3.3 Experimental feedback form
# ------------------------------------------------------------------------------------------
def _safe_cell(v: Any) -> Any:
    """CSV formula-injection guard."""
    if isinstance(v, str) and v[:1] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + v
    return v


def submit_33(p31: Dict[str, Any], form: Dict[str, Any]) -> Dict[str, Any]:
    if form.get("protocol_id") != p31["protocol_id"]:
        raise VPEError("The form refers to a different protocol than the one generated in 3.1 Protocol.")
    mode = form.get("mode", "DEMO_ASSUMED")
    if mode not in ("DEMO_ASSUMED", "REAL_LAB"):
        raise VPEError("Data source must be 'Demo measurement (software test)' or 'Real laboratory measurement'.")
    if mode == "REAL_LAB" and p31.get("approval_status") != "APPROVED":
        raise VPEError("Real laboratory results cannot be recorded: this protocol and its test methods are not "
                       "expert-approved yet (3.3 Expert Review Form). Use 'Demo measurement (software test)' for software testing.")
    errors: Dict[str, str] = {}
    sample_id = str(form.get("sample_id", "")).strip()
    if not SAMPLE_ID_RE.match(sample_id):
        errors["sample_id"] = "Use 1-64 letters, digits, '.', '_' or '-' (must start with a letter or digit)."
    operator = str(form.get("operator", "")).strip()
    if not operator:
        errors["operator"] = "Enter the name of the person entering the data."
    elif len(operator) > 80:
        errors["operator"] = "Name is too long (max 80 characters)."
    td = str(form.get("test_date", "")).strip()
    try:
        d = date.fromisoformat(td)
        if d > date.today():
            errors["test_date"] = "The test date cannot be in the future."
    except ValueError:
        errors["test_date"] = "Enter a valid date (YYYY-MM-DD)."
    try:
        rep = int(form.get("replicate_no"))
        if not (1 <= rep <= 99):
            raise ValueError
    except (TypeError, ValueError):
        errors["replicate_no"] = "Replicate number must be a whole number between 1 and 99."
        rep = None
    meas_in = form.get("measurements") or {}
    expected = [t["property_key"] for t in p31["requested_tests"]]
    extra = [k for k in meas_in if k not in expected]
    if extra:
        raise VPEError(f"Unknown properties in the form: {extra}")
    measurements = []
    for t in p31["requested_tests"]:
        k = t["property_key"]
        raw = meas_in.get(k)
        try:
            v = float(raw)
        except (TypeError, ValueError):
            errors[f"m_{k}"] = "Required: enter the measured value."
            continue
        if not math.isfinite(v):
            errors[f"m_{k}"] = "Must be a finite number."
            continue
        lo, hi = MEASURED_LIMITS.get(k, (0.0, math.inf))
        if not (lo <= v <= hi):
            errors[f"m_{k}"] = (f"Out of range: {PROPS[k]['name']} must be between {lo:g} and {hi:g} {t['unit']} "
                                f"(you entered {v:g}).")
            continue
        pred = t["model_predicted"]
        diff = v - pred
        ape = abs(diff) / abs(pred) * 100 if pred not in (0, None) else None
        measurements.append({"property_key": k, "property_name": PROPS[k]["form_name"], "unit": t["unit"],
                             "model_predicted": pred, "actual_measured": v, "signed_difference": round(diff, 4),
                             "absolute_error": round(abs(diff), 4),
                             "absolute_percentage_error_pct": None if ape is None else round(ape, 4),
                             "test_method_status": "METHOD_UNCONFIRMED_EXPERT_REVIEW_REQUIRED"})
    if errors:
        raise VPEFieldError(errors)
    apes = [m["absolute_percentage_error_pct"] for m in measurements if m["absolute_percentage_error_pct"] is not None]
    rec = {
        "feedback_id": "FB-" + secrets.token_hex(6).upper(), "task": "3.4 Feedback",
        "protocol_id": p31["protocol_id"], "candidate_id": p31["candidate_id"], "sample_id": sample_id,
        "replicate_no": rep, "operator": operator, "test_date": td,
        "equipment_id": str(form.get("equipment_id") or "").strip() or None,
        "method_notes": str(form.get("method_notes") or "").strip(),
        "comments": str(form.get("comments") or "").strip(), "mode": mode,
        "measurement_provenance": "SIMULATED_ASSUMED_NOT_ACTUAL_LAB" if mode == "DEMO_ASSUMED" else "REAL_LAB",
        "record_status": "DEMO_SAVED_NOT_EXPERIMENTALLY_VALIDATED" if mode == "DEMO_ASSUMED" else "SAVED_PENDING_EXPERT_REVIEW",
        "lab_approval": False, "standards_review_status": "DRAFT_EXPERT_REVIEW_REQUIRED",
        "measurements": measurements,
        "mean_absolute_percentage_error_pct": round(sum(apes) / len(apes), 4) if apes else None,
        "comparison_note": "Comparison only. A small prediction error is NOT an approved PASS/FAIL or reproducibility test.",
        "acceptance_decision": "NOT_ASSESSED_NO_EXPERT_APPROVED_THRESHOLDS", "requires_expert_review": True,
        "submitted_at_utc": _now(),
    }
    return rec


class VPEFieldError(VPEError):
    def __init__(self, fields: Dict[str, str]):
        super().__init__("Please correct the highlighted fields.")
        self.fields = fields


SUMMARY_COLS = ["feedback_id", "protocol_id", "candidate_id", "sample_id", "replicate_no", "operator", "test_date",
                "mode", "record_status", "bending_predicted", "bending_actual", "bending_absolute_error",
                "loi_predicted", "loi_actual", "loi_absolute_error", "afs_predicted", "afs_actual", "afs_absolute_error",
                "mean_absolute_percentage_error_pct", "lab_approval", "comments"]
SHORT = {"bending_strength_MPa": "bending", "loi_pct": "loi", "afs_fn": "afs"}


def summary_row(rec: Dict[str, Any]) -> Dict[str, Any]:
    row = {k: rec.get(k) for k in SUMMARY_COLS if k in rec}
    for m in rec["measurements"]:
        s = SHORT[m["property_key"]]
        row[f"{s}_predicted"] = m["model_predicted"]
        row[f"{s}_actual"] = m["actual_measured"]
        row[f"{s}_absolute_error"] = m["absolute_error"]
    return {k: _safe_cell(row.get(k)) for k in SUMMARY_COLS}


def summary_csv(records: List[Dict[str, Any]]) -> str:
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=SUMMARY_COLS)
    w.writeheader()
    for r in records:
        w.writerow(summary_row(r))
    return "﻿" + buf.getvalue()
