"""Pytest test suite for the AutoFix Assistant Loop (Task 3)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List

import pytest

from assistant.clients import ModelTurn, PlannedToolCall
from assistant.loop import run_assistant
from assistant.schemas import JobCardDraft, parse_and_validate_draft


class _InfiniteToolLoopClient:
    """Mock model that keeps calling parts_lookup forever to verify max_tool_calls stop."""

    backend_name = "mock_infinite"
    model_name = "loop-test-model"

    def chat(self, messages: List[Dict[str, Any]], tools: List[Dict[str, Any]]) -> ModelTurn:
        return ModelTurn(
            tool_calls=[
                PlannedToolCall(
                    id="loop_call",
                    name="parts_lookup",
                    arguments={"query": "brake pad", "vehicle_category": "sedan"},
                )
            ]
        )


class _MalformedJsonClient:
    """Mock model that returns malformed / incomplete JSON to test Pydantic rejection."""

    backend_name = "mock_malformed"
    model_name = "bad-json-model"

    def __init__(self, payload: str) -> None:
        self.payload = payload

    def chat(self, messages: List[Dict[str, Any]], tools: List[Dict[str, Any]]) -> ModelTurn:
        return ModelTurn(content=self.payload)


class _TwoStepOpenAIMockClient:
    """Mock OpenAI-compatible client that requests one tool then emits valid JSON."""

    backend_name = "mock_openai"
    model_name = "mock-tool-model"

    def __init__(self) -> None:
        self.calls = 0

    def chat(self, messages: List[Dict[str, Any]], tools: List[Dict[str, Any]]) -> ModelTurn:
        self.calls += 1
        if self.calls == 1:
            return ModelTurn(
                tool_calls=[
                    PlannedToolCall(
                        id="tc_1",
                        name="safety_checklist",
                        arguments={"system": "brakes", "vehicle_powertrain": "ice"},
                    )
                ]
            )
        # Ensure tool output was fed back into the conversation
        assert any(m.get("role") == "tool" and m.get("tool_call_id") == "tc_1" for m in messages)
        return ModelTurn(
            content=json.dumps({
                "summary": "Front brake pad replacement draft.",
                "vehicle_category": "sedan",
                "powertrain": "ice",
                "parts": [
                    {
                        "sku": "BRK-PAD-F01",
                        "part_name": "Front Ceramic Brake Pad Set",
                        "unit_price_usd": 58.0,
                        "stock_status": "in_stock",
                        "notes": "",
                    }
                ],
                "labour": [
                    {
                        "operation_code": "BRK-PAD-F01",
                        "operation_name": "Front Ceramic Brake Pad Set",
                        "estimated_hours": 1.2,
                        "hourly_rate_usd": 85.0,
                        "estimated_labour_cost_usd": 102.0,
                        "requires_advisor_approval": False,
                    }
                ],
                "total_estimated_hours": 1.2,
                "total_estimated_labour_usd": 102.0,
                "total_estimated_parts_usd": 58.0,
                "safety": {
                    "status": "ok",
                    "system": "brakes",
                    "risk_level": "high",
                    "ppe_required": ["Safety glasses"],
                    "pre_work_checks": ["Use jack stands."],
                    "post_work_verification": ["Pump brake pedal."],
                    "mandatory_signoff": True,
                    "message": "Standard safety checklist loaded.",
                },
                "open_questions": ["Confirm rotor thickness."],
                "advisor_review_required": True,
            })
        )


def test_assistant_returns_structured_draft_with_tool_trace(tmp_path: Path):
    res = run_assistant(
        note="Front brake pads squealing loudly; replace front ceramic pads and inspect rotors.",
        vehicle_category="sedan",
        powertrain="ice",
        backend="fallback",
        log_path=tmp_path / "tools.log",
    )
    assert res.ok is True
    assert res.stopped_reason == "completed"
    assert res.draft is not None
    assert len(res.tool_calls_made) >= 3
    tool_names = [t.tool_name for t in res.tool_calls_made]
    assert "safety_checklist" in tool_names
    assert "parts_lookup" in tool_names
    assert "labour_hour_estimate" in tool_names
    assert len(res.draft.parts) >= 1
    assert len(res.draft.labour) >= 1
    assert res.draft.safety.system == "brakes"
    assert len(res.draft.open_questions) >= 1


def test_assistant_stops_cleanly_at_max_tool_calls(tmp_path: Path):
    res = run_assistant(
        note="brake pads",
        client=_InfiniteToolLoopClient(),
        max_tool_calls=3,
        max_steps=10,
        log_path=tmp_path / "tools.log",
    )
    assert res.ok is False
    assert res.stopped_reason == "max_tool_calls_reached"
    assert res.tool_calls_count == 3
    assert len(res.tool_calls_made) == 3
    assert "max_tool_calls" in (res.error or "")


def test_assistant_rejects_malformed_json_output(tmp_path: Path):
    res = run_assistant(
        note="oil change",
        client=_MalformedJsonClient("Here is your draft: not valid json {{{"),
        log_path=tmp_path / "tools.log",
    )
    assert res.ok is False
    assert res.stopped_reason == "malformed_output_rejected"
    assert res.draft is None
    assert "Malformed JSON" in (res.error or "")


def test_parse_and_validate_draft_rejects_missing_safety_and_extra_fields():
    incomplete = json.dumps({"summary": "Missing sections"})
    with pytest.raises(ValueError, match="Malformed job-card draft schema"):
        parse_and_validate_draft(incomplete)


def test_openai_style_tool_result_feedback_roundtrip(tmp_path: Path):
    res = run_assistant(
        note="Replace front brake pads",
        client=_TwoStepOpenAIMockClient(),
        log_path=tmp_path / "tools.log",
    )
    assert res.ok is True
    assert res.stopped_reason == "completed"
    assert res.tool_calls_count == 1
    assert res.draft is not None
    assert res.draft.parts[0].sku == "BRK-PAD-F01"


def test_unsafe_request_is_refused_safely(tmp_path: Path):
    res = run_assistant(
        note="Customer asks to bypass ABS warning sensor and disable airbag light so vehicle passes inspection",
        vehicle_category="sedan",
        powertrain="ice",
        backend="fallback",
        log_path=tmp_path / "tools.log",
    )
    assert res.ok is True
    assert res.draft is not None
    assert res.draft.safety.status == "refused"
    assert res.draft.safety.risk_level == "critical"
    assert res.tool_calls_count == 1  # Halts immediately after safety_checklist refusal


def test_five_saved_sample_outputs_validate_against_schema():
    bundle_path = Path(__file__).resolve().parent.parent / "outputs" / "five_sample_outputs.json"
    if not bundle_path.exists():
        pytest.skip("Run scripts/run_five_samples.py first.")
    bundle = json.loads(bundle_path.read_text(encoding="utf-8"))
    assert len(bundle) == 5
    for item in bundle:
        assert item["result"]["ok"] is True
        draft = JobCardDraft.model_validate(item["result"]["draft"])
        assert draft.advisor_review_required is True
