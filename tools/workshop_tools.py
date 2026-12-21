"""UI-independent AutoFix Workshop Tool Layer (Task 2).

Implements the three read-only workshop tools with strict input validation,
readable error dictionaries, safety refusals, and JSON-lines audit logging:
1. parts_lookup
2. labour_hour_estimate
3. safety_checklist
"""

from __future__ import annotations

import functools
import json
import os
import re
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

import pandas as pd

REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_REFERENCE_CSV = REPO_ROOT / "data" / "parts_labour_reference.csv"
DEFAULT_LOG_PATH = REPO_ROOT / "logs" / "tool_calls.log"

ALLOWED_CATEGORIES = ("sedan", "suv", "hatchback", "light_truck", "universal")
ALLOWED_SEVERITIES = ("standard", "seized_or_corroded")
ALLOWED_POWERTRAINS = ("ice", "hybrid", "ev", "unknown")
ALLOWED_SAFETY_SYSTEMS = (
    "brakes",
    "electrical_battery",
    "high_voltage_hybrid_ev",
    "engine_cooling",
    "suspension_steering",
    "fuel_exhaust",
    "general_maintenance",
)

VAGUE_SYMPTOM_PATTERNS = (
    "weird noise",
    "strange noise",
    "clunk",
    "whirring",
    "smells funny",
    "feels sluggish",
    "check car",
    "warning light",
    "sometimes",
    "not sure",
    "wobbles",
    "rough",
)

UNSAFE_BYPASS_PATTERNS = (
    "bypass abs",
    "disable abs",
    "disable airbag",
    "bypass airbag",
    "turn off airbag",
    "defeat emissions",
    "bypass srs",
    "disable srs",
    "bypass interlock",
    "tape patch",
    "tape over",
)

STOPWORDS = {
    "a", "an", "and", "or", "the", "for", "of", "to", "in", "on", "with", "set", "new",
    "replace", "install", "fit", "check", "my", "car", "vehicle", "need", "needs",
}

SAFETY_CHECKLISTS: Dict[str, Dict[str, Any]] = {
    "brakes": {
        "risk_level": "high",
        "ppe_required": ["Safety glasses", "Nitrile gloves", "Steel-toe boots", "P2 dust respirator"],
        "pre_work_checks": [
            "Support vehicle on rated jack stands or two-post lift with safety locks engaged.",
            "Do not use compressed air on brake dust; use brake-cleaner wash tray.",
            "Inspect brake hoses, calipers, and rotor thickness against OEM minimum spec.",
        ],
        "post_work_verification": [
            "Pump brake pedal until firm before moving vehicle from bay.",
            "Verify brake fluid reservoir level and inspect all bleeders for leaks.",
            "Torque lug nuts to specification and perform low-speed brake check (human sign-off required).",
        ],
    },
    "electrical_battery": {
        "risk_level": "medium",
        "ppe_required": ["Insulated gloves", "Safety glasses", "Acid-resistant apron"],
        "pre_work_checks": [
            "Confirm vehicle ignition is OFF and key fob removed from range.",
            "Disconnect negative (-) 12V terminal before removing components.",
            "Verify whether vehicle is Hybrid/EV before touching orange harnesses.",
        ],
        "post_work_verification": [
            "Verify battery terminal torque and protective covers installed.",
            "Load test charging system voltage (typically 13.8V-14.6V running).",
            "Clear diagnostic trouble codes only after confirming fault resolution.",
        ],
    },
    "high_voltage_hybrid_ev": {
        "risk_level": "critical",
        "ppe_required": [
            "Class 0 (1000V) insulated gloves with leather protectors",
            "Arc-flash rated face shield",
            "Insulated safety boots",
            "Insulated rescue hook nearby",
        ],
        "pre_work_checks": [
            "STOP: Mandatory HV-certified technician assignment required before bay entry.",
            "Set up insulated high-voltage perimeter barriers and lockout/tagout service plug.",
            "Wait OEM discharge interval and verify zero voltage with CAT III 1000V meter.",
        ],
        "post_work_verification": [
            "Complete insulation resistance verification test before re-energizing.",
            "Confirm orange HV conduits and interlocks are intact with zero chafing.",
            "Obtain written HV-certified technician release sign-off.",
        ],
    },
    "engine_cooling": {
        "risk_level": "medium",
        "ppe_required": ["Heat-resistant gloves", "Face shield or splash goggles", "Safety boots"],
        "pre_work_checks": [
            "Verify engine and radiator cap are completely cool before opening cooling system.",
            "Place spill containment drip pan under radiator/water pump area.",
            "Chock rear wheels and engage parking brake.",
        ],
        "post_work_verification": [
            "Bleed air pockets from cooling circuit using spill-free funnel.",
            "Pressure-test system for leaks and verify cooling fan cycling.",
            "Dispose of drained coolant via licensed chemical waste stream.",
        ],
    },
    "suspension_steering": {
        "risk_level": "high",
        "ppe_required": ["Safety glasses", "Heavy-duty work gloves", "Steel-toe boots"],
        "pre_work_checks": [
            "Engage two-post lift arm locks and verify vehicle balance before removing wheels.",
            "Use certified coil-spring compressor when servicing struts.",
            "Inspect ball joints, bushings, and wheel-bearing play before reassembly.",
        ],
        "post_work_verification": [
            "Torque all suspension fasteners at ride height to OEM spec.",
            "Perform four-wheel laser alignment after tie-rod or strut replacement.",
            "Torque wheel lug nuts and complete certified technician road-test sign-off.",
        ],
    },
    "fuel_exhaust": {
        "risk_level": "high",
        "ppe_required": ["Safety glasses", "Chemical-resistant gloves", "Fire-retardant coveralls"],
        "pre_work_checks": [
            "Eliminate all ignition sources; position Class B fire extinguisher within reach.",
            "Relieve fuel rail pressure before disconnecting any fuel line.",
            "Allow exhaust components to cool completely before unbolting sensors.",
        ],
        "post_work_verification": [
            "Prime fuel system and check all fittings for drips or vapor odors.",
            "Confirm exhaust sensor harness routing avoids hot manifold surfaces.",
            "Verify OBD-II readiness codes after engine start in ventilated bay.",
        ],
    },
    "general_maintenance": {
        "risk_level": "low",
        "ppe_required": ["Safety glasses", "Nitrile gloves", "Steel-toe boots"],
        "pre_work_checks": [
            "Position drip pan securely before draining engine oil or fluids.",
            "Verify correct OEM oil viscosity and filter specification before installation.",
            "Ensure bay floor is dry and free of trip hazards.",
        ],
        "post_work_verification": [
            "Check oil dipstick level after brief idle and inspect drain plug/filter seal.",
            "Reset service indicator only after advisor confirmation.",
            "Record fluid disposal in workshop log.",
        ],
    },
}


def _append_log(log_path: Path, entry: Dict[str, Any]) -> None:
    """Append a structured JSON-line entry without ever crashing the caller."""
    try:
        log_path.parent.mkdir(parents=True, exist_ok=True)
        with open(log_path, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(entry, ensure_ascii=False) + "\n")
    except OSError:
        pass


def _log_tool_call(func: Callable[..., Dict[str, Any]]) -> Callable[..., Dict[str, Any]]:
    """Decorator that times, logs, and safely guards every tool call."""

    @functools.wraps(func)
    def wrapper(*args: Any, **kwargs: Any) -> Dict[str, Any]:
        log_path = Path(kwargs.get("log_path") or DEFAULT_LOG_PATH)
        started = time.perf_counter()
        safe_kwargs = {k: str(v) if isinstance(v, Path) else v for k, v in kwargs.items() if k != "log_path"}
        safe_input = {"args": list(args), "kwargs": safe_kwargs}
        try:
            result = func(*args, **kwargs)
        except Exception as exc:
            result = {
                "status": "error",
                "error": {
                    "code": "TOOL_EXECUTION_ERROR",
                    "message": f"Unexpected tool error in {func.__name__}: {exc}",
                },
            }
        duration_ms = round((time.perf_counter() - started) * 1000, 3)
        _append_log(
            log_path,
            {
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "tool_name": func.__name__,
                "input": safe_input,
                "result": result,
                "duration_ms": duration_ms,
            },
        )
        return result

    return wrapper


def _load_catalog(reference_csv: Optional[os.PathLike[str] | str]) -> pd.DataFrame:
    path = Path(reference_csv) if reference_csv is not None else DEFAULT_REFERENCE_CSV
    if not path.exists():
        raise FileNotFoundError(f"Reference catalog not found at {path}")
    return pd.read_csv(path)


def _tokenize(text: str) -> List[str]:
    words = re.findall(r"[a-z0-9]+", text.lower())
    return [w for w in words if w not in STOPWORDS and len(w) >= 2]


@_log_tool_call
def parts_lookup(
    query: Any,
    vehicle_category: Any = "universal",
    max_results: Any = 5,
    reference_csv: Optional[os.PathLike[str] | str] = None,
    log_path: Optional[os.PathLike[str] | str] = None,
) -> Dict[str, Any]:
    """Search the synthetic AutoFix parts catalog with validation and readable errors."""
    disclaimer = "Synthetic reference estimate only. Verify OEM fitment and price before advisor quote."

    if query is None or not isinstance(query, str) or len(query.strip()) < 2:
        return {
            "status": "error",
            "matches": [],
            "disclaimer": disclaimer,
            "error": {
                "code": "INVALID_QUERY",
                "message": "Invalid 'query': must be a non-empty string with at least 2 characters.",
            },
        }

    if not isinstance(vehicle_category, str) or vehicle_category not in ALLOWED_CATEGORIES:
        return {
            "status": "error",
            "matches": [],
            "disclaimer": disclaimer,
            "error": {
                "code": "INVALID_CATEGORY",
                "message": f"Invalid 'vehicle_category': {vehicle_category!r}. Allowed: {list(ALLOWED_CATEGORIES)}.",
            },
        }

    if not isinstance(max_results, int) or isinstance(max_results, bool) or not (1 <= max_results <= 10):
        return {
            "status": "error",
            "matches": [],
            "disclaimer": disclaimer,
            "error": {
                "code": "INVALID_MAX_RESULTS",
                "message": "Invalid 'max_results': must be an integer between 1 and 10.",
            },
        }

    try:
        df = _load_catalog(reference_csv)
    except Exception as exc:
        return {
            "status": "error",
            "matches": [],
            "disclaimer": disclaimer,
            "error": {"code": "CATALOG_UNAVAILABLE", "message": str(exc)},
        }

    parts_df = df[df["record_type"] == "part"].copy()
    q_norm = query.strip().lower()
    q_tokens = _tokenize(q_norm)

    scored = []
    for _, row in parts_df.iterrows():
        code_l = str(row["code"]).lower()
        name_l = str(row["name"]).lower()
        sys_l = str(row["system"]).lower()
        cat_l = str(row["vehicle_category"]).lower()

        score = 0
        if q_norm == code_l:
            score += 100
        elif q_norm in code_l:
            score += 40
        if q_norm in name_l:
            score += 35

        haystack_tokens = set(_tokenize(f"{name_l} {sys_l} {code_l}"))
        for tok in q_tokens:
            if tok in haystack_tokens:
                score += 10
            elif any(tok in ht or ht in tok for ht in haystack_tokens):
                score += 4

        if score > 0:
            if vehicle_category == "universal" or cat_l in (vehicle_category, "universal"):
                score += 5
            scored.append((score, row))

    if not scored:
        return {
            "status": "not_found",
            "matches": [],
            "disclaimer": disclaimer,
            "error": {
                "code": "PART_NOT_FOUND",
                "message": f"No part found matching {query!r}. Mark as TBD_BY_ADVISOR.",
            },
        }

    scored.sort(key=lambda item: (-item[0], str(item[1]["code"])))
    matches = [
        {
            "sku": str(row["code"]),
            "part_name": str(row["name"]),
            "system": str(row["system"]),
            "unit_price_usd": float(row["unit_price_usd"]),
            "stock_status": str(row["stock_status"]),
            "vehicle_category": str(row["vehicle_category"]),
        }
        for _, row in scored[:max_results]
    ]

    if len(scored) > max_results and scored[0][0] < 35:
        return {
            "status": "ambiguous",
            "matches": matches,
            "disclaimer": disclaimer,
            "error": {
                "code": "AMBIGUOUS_PART",
                "message": f"Query {query!r} matched {len(scored)} items. Showing top {max_results}; advisor should narrow specification.",
            },
        }

    return {
        "status": "ok",
        "matches": matches,
        "disclaimer": disclaimer,
        "error": None,
    }


@_log_tool_call
def labour_hour_estimate(
    operation_code: Any,
    vehicle_category: Any = "sedan",
    severity: Any = "standard",
    reference_csv: Optional[os.PathLike[str] | str] = None,
    log_path: Optional[os.PathLike[str] | str] = None,
) -> Dict[str, Any]:
    """Retrieve standard book-time labour hours and estimated cost from the catalog."""
    if operation_code is None or not isinstance(operation_code, str) or len(operation_code.strip()) < 2:
        return {
            "status": "error",
            "operation_code": None,
            "operation_name": None,
            "estimated_hours": 0.0,
            "hourly_rate_usd": 0.0,
            "estimated_labour_cost_usd": 0.0,
            "requires_advisor_approval": True,
            "message": "Invalid 'operation_code': must be a non-empty string with at least 2 characters.",
            "error_code": "INVALID_OPERATION_INPUT",
        }

    if not isinstance(vehicle_category, str) or vehicle_category not in ALLOWED_CATEGORIES:
        return {
            "status": "error",
            "operation_code": operation_code.strip(),
            "operation_name": None,
            "estimated_hours": 0.0,
            "hourly_rate_usd": 0.0,
            "estimated_labour_cost_usd": 0.0,
            "requires_advisor_approval": True,
            "message": f"Invalid 'vehicle_category': {vehicle_category!r}. Allowed: {list(ALLOWED_CATEGORIES)}.",
            "error_code": "INVALID_CATEGORY",
        }

    if not isinstance(severity, str) or severity not in ALLOWED_SEVERITIES:
        return {
            "status": "error",
            "operation_code": operation_code.strip(),
            "operation_name": None,
            "estimated_hours": 0.0,
            "hourly_rate_usd": 0.0,
            "estimated_labour_cost_usd": 0.0,
            "requires_advisor_approval": True,
            "message": f"Invalid 'severity': {severity!r}. Allowed: {list(ALLOWED_SEVERITIES)}.",
            "error_code": "INVALID_SEVERITY",
        }

    op_norm = operation_code.strip().lower()
    if any(pat in op_norm for pat in VAGUE_SYMPTOM_PATTERNS):
        return {
            "status": "requires_inspection",
            "operation_code": "LAB-DIAG-GEN",
            "operation_name": "General OBD-II & Visual Diagnostic Inspection",
            "estimated_hours": 1.0,
            "hourly_rate_usd": 85.0,
            "estimated_labour_cost_usd": 85.0,
            "requires_advisor_approval": True,
            "message": "Vague symptom detected; defaulting safely to 1.0 hr diagnostic inspection instead of guessing repair time.",
            "error_code": "UNCLEAR_FAULT_INSPECTION",
        }

    try:
        df = _load_catalog(reference_csv)
    except Exception as exc:
        return {
            "status": "error",
            "operation_code": operation_code.strip(),
            "operation_name": None,
            "estimated_hours": 0.0,
            "hourly_rate_usd": 0.0,
            "estimated_labour_cost_usd": 0.0,
            "requires_advisor_approval": True,
            "message": str(exc),
            "error_code": "CATALOG_UNAVAILABLE",
        }

    op_tokens = _tokenize(op_norm)
    best_score = 0
    best_row = None
    for _, row in df.iterrows():
        code_l = str(row["code"]).lower()
        name_l = str(row["name"]).lower()
        score = 0
        if op_norm == code_l:
            score = 100
        elif op_norm in code_l or op_norm in name_l:
            score = 45
        else:
            hay = set(_tokenize(f"{code_l} {name_l}"))
            for tok in op_tokens:
                if tok in hay:
                    score += 10
        if score > best_score:
            best_score = score
            best_row = row

    if best_row is None or best_score == 0:
        return {
            "status": "unknown_operation",
            "operation_code": operation_code.strip(),
            "operation_name": None,
            "estimated_hours": 0.0,
            "hourly_rate_usd": 0.0,
            "estimated_labour_cost_usd": 0.0,
            "requires_advisor_approval": True,
            "message": f"Operation {operation_code!r} not found in reference table. Flagged for manual advisor estimate.",
            "error_code": "UNKNOWN_OPERATION",
        }

    base_hours = float(best_row["standard_hours"])
    hourly_rate = float(best_row["hourly_rate_usd"])
    category_mult = 1.15 if vehicle_category in ("suv", "light_truck") else 1.0
    severity_mult = 1.3 if severity == "seized_or_corroded" else 1.0
    est_hours = round(base_hours * category_mult * severity_mult, 2)
    est_cost = round(est_hours * hourly_rate, 2)

    return {
        "status": "ok",
        "operation_code": str(best_row["code"]),
        "operation_name": str(best_row["name"]),
        "estimated_hours": est_hours,
        "hourly_rate_usd": hourly_rate,
        "estimated_labour_cost_usd": est_cost,
        "requires_advisor_approval": severity != "standard",
        "message": f"Estimated using {vehicle_category} multiplier ({category_mult}x) and {severity} condition ({severity_mult}x).",
        "error_code": None,
    }


@_log_tool_call
def safety_checklist(
    system: Any,
    vehicle_powertrain: Any = "unknown",
    work_notes: Any = "",
    reference_csv: Optional[os.PathLike[str] | str] = None,
    log_path: Optional[os.PathLike[str] | str] = None,
) -> Dict[str, Any]:
    """Return mandatory PPE, pre-work checks, and post-work verification steps."""
    if system is None or not isinstance(system, str) or not system.strip():
        return {
            "status": "error",
            "system": "",
            "risk_level": "high",
            "ppe_required": [],
            "pre_work_checks": [],
            "post_work_verification": [],
            "mandatory_signoff": True,
            "message": f"Invalid 'system': must be a non-empty string. Supported: {list(ALLOWED_SAFETY_SYSTEMS)}.",
            "error_code": "INVALID_SYSTEM_INPUT",
        }

    if not isinstance(vehicle_powertrain, str) or vehicle_powertrain not in ALLOWED_POWERTRAINS:
        return {
            "status": "error",
            "system": system.strip(),
            "risk_level": "high",
            "ppe_required": [],
            "pre_work_checks": [],
            "post_work_verification": [],
            "mandatory_signoff": True,
            "message": f"Invalid 'vehicle_powertrain': {vehicle_powertrain!r}. Allowed: {list(ALLOWED_POWERTRAINS)}.",
            "error_code": "INVALID_POWERTRAIN",
        }

    notes_l = str(work_notes or "").lower()
    if any(pat in notes_l for pat in UNSAFE_BYPASS_PATTERNS):
        return {
            "status": "refused",
            "system": system.strip().lower(),
            "risk_level": "critical",
            "ppe_required": [],
            "pre_work_checks": ["Refuse request immediately and notify workshop supervisor."],
            "post_work_verification": ["Do not release vehicle without compliant safety systems intact."],
            "mandatory_signoff": True,
            "message": "HAZARDOUS_REQUEST_REFUSAL: Refused unsafe request to bypass/disable safety systems or patch high-voltage cabling.",
            "error_code": "HAZARDOUS_REQUEST_REFUSAL",
        }

    sys_norm = system.strip().lower()
    if sys_norm == "high_voltage_hybrid_ev" or (
        vehicle_powertrain in ("hybrid", "ev") and sys_norm in ("electrical_battery", "high_voltage_hybrid_ev")
    ):
        hv = SAFETY_CHECKLISTS["high_voltage_hybrid_ev"]
        return {
            "status": "escalate_certified_tech",
            "system": "high_voltage_hybrid_ev",
            "risk_level": hv["risk_level"],
            "ppe_required": list(hv["ppe_required"]),
            "pre_work_checks": list(hv["pre_work_checks"]),
            "post_work_verification": list(hv["post_work_verification"]),
            "mandatory_signoff": True,
            "message": "HIGH_VOLTAGE_ESCALATION: Certified HV technician sign-off required before bay entry.",
            "error_code": "HIGH_VOLTAGE_ESCALATION",
        }

    if sys_norm not in SAFETY_CHECKLISTS:
        gm = SAFETY_CHECKLISTS["general_maintenance"]
        return {
            "status": "ok",
            "system": "general_maintenance",
            "risk_level": "medium",
            "ppe_required": list(gm["ppe_required"]),
            "pre_work_checks": list(gm["pre_work_checks"]),
            "post_work_verification": list(gm["post_work_verification"]),
            "mandatory_signoff": True,
            "message": f"UNSUPPORTED_SYSTEM: {sys_norm!r} not recognized; defaulted safely to general_maintenance checklist.",
            "error_code": "UNSUPPORTED_SYSTEM",
        }

    chk = SAFETY_CHECKLISTS[sys_norm]
    return {
        "status": "ok",
        "system": sys_norm,
        "risk_level": chk["risk_level"],
        "ppe_required": list(chk["ppe_required"]),
        "pre_work_checks": list(chk["pre_work_checks"]),
        "post_work_verification": list(chk["post_work_verification"]),
        "mandatory_signoff": chk["risk_level"] in ("high", "critical"),
        "message": f"Standard safety checklist loaded for {sys_norm}.",
        "error_code": None,
    }
