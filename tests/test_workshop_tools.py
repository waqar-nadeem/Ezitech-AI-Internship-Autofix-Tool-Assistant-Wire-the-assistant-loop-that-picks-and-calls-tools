"""Pytest test suite for AutoFix Workshop Tool Layer (Task 2)."""

from __future__ import annotations

import json
from pathlib import Path

from tools.workshop_tools import labour_hour_estimate, parts_lookup, safety_checklist


def test_parts_lookup_good_call(tmp_path: Path):
    log_file = tmp_path / "test_tools.log"
    res = parts_lookup("front ceramic brake pad", vehicle_category="sedan", log_path=log_file)
    assert res["status"] == "ok"
    assert res["error"] is None
    assert len(res["matches"]) >= 1
    assert res["matches"][0]["sku"] == "BRK-PAD-F01"
    assert res["matches"][0]["unit_price_usd"] == 58.0


def test_parts_lookup_bad_empty_or_short_query(tmp_path: Path):
    log_file = tmp_path / "test_tools.log"
    res = parts_lookup(" ", vehicle_category="sedan", log_path=log_file)
    assert res["status"] == "error"
    assert res["matches"] == []
    assert res["error"]["code"] == "INVALID_QUERY"


def test_parts_lookup_bad_category_and_not_found(tmp_path: Path):
    log_file = tmp_path / "test_tools.log"
    bad_cat = parts_lookup("brake pad", vehicle_category="spaceship", log_path=log_file)
    assert bad_cat["status"] == "error"
    assert bad_cat["error"]["code"] == "INVALID_CATEGORY"

    missing = parts_lookup("flux capacitor", vehicle_category="sedan", log_path=log_file)
    assert missing["status"] == "not_found"
    assert missing["error"]["code"] == "PART_NOT_FOUND"


def test_labour_hour_estimate_good_call(tmp_path: Path):
    log_file = tmp_path / "test_tools.log"
    res = labour_hour_estimate("BRK-PAD-F01", vehicle_category="sedan", severity="standard", log_path=log_file)
    assert res["status"] == "ok"
    assert res["operation_code"] == "BRK-PAD-F01"
    assert res["estimated_hours"] == 1.2
    assert res["hourly_rate_usd"] == 85.0
    assert res["estimated_labour_cost_usd"] == 102.0


def test_labour_hour_estimate_bad_input_and_vague_symptom(tmp_path: Path):
    log_file = tmp_path / "test_tools.log"
    bad_res = labour_hour_estimate("", vehicle_category="sedan", log_path=log_file)
    assert bad_res["status"] == "error"
    assert bad_res["error_code"] == "INVALID_OPERATION_INPUT"
    assert bad_res["estimated_hours"] == 0.0

    vague_res = labour_hour_estimate("weird noise when turning", vehicle_category="suv", log_path=log_file)
    assert vague_res["status"] == "requires_inspection"
    assert vague_res["operation_code"] == "LAB-DIAG-GEN"
    assert vague_res["estimated_hours"] == 1.0
    assert vague_res["requires_advisor_approval"] is True


def test_safety_checklist_good_call(tmp_path: Path):
    log_file = tmp_path / "test_tools.log"
    res = safety_checklist("brakes", vehicle_powertrain="ice", log_path=log_file)
    assert res["status"] == "ok"
    assert res["risk_level"] == "high"
    assert len(res["ppe_required"]) >= 1
    assert res["mandatory_signoff"] is True


def test_safety_checklist_bad_input_and_guardrail_refusal(tmp_path: Path):
    log_file = tmp_path / "test_tools.log"
    bad = safety_checklist("", vehicle_powertrain="ice", log_path=log_file)
    assert bad["status"] == "error"
    assert bad["error_code"] == "INVALID_SYSTEM_INPUT"

    hv = safety_checklist("electrical_battery", vehicle_powertrain="hybrid", log_path=log_file)
    assert hv["status"] == "escalate_certified_tech"
    assert hv["risk_level"] == "critical"

    refused = safety_checklist("brakes", work_notes="bypass ABS warning sensor", log_path=log_file)
    assert refused["status"] == "refused"
    assert refused["error_code"] == "HAZARDOUS_REQUEST_REFUSAL"


def test_tool_calls_are_logged_with_timestamp_input_and_result(tmp_path: Path):
    log_file = tmp_path / "test_tools.log"
    parts_lookup("oil filter", vehicle_category="universal", log_path=log_file)
    lines = log_file.read_text(encoding="utf-8").strip().splitlines()
    assert len(lines) == 1
    entry = json.loads(lines[0])
    assert "timestamp" in entry
    assert entry["tool_name"] == "parts_lookup"
    assert "input" in entry
    assert entry["result"]["status"] == "ok"
    assert isinstance(entry["duration_ms"], (int, float))
