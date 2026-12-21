"""Strict Pydantic schemas for the AutoFix Job-Card Assistant (Task 3).

Defines the fixed JSON output structure for job-card drafts and rejects
malformed JSON, missing required sections, or invalid field types.
"""

from __future__ import annotations

import json
import re
from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, ValidationError


class PartDraftItem(BaseModel):
    """One proposed replacement part grounded in parts_lookup tool output."""

    model_config = ConfigDict(extra="forbid")

    sku: str = Field(..., min_length=1, description="Catalog SKU or TBD_BY_ADVISOR if not found.")
    part_name: str = Field(..., min_length=1)
    unit_price_usd: Optional[float] = Field(default=None, ge=0.0)
    stock_status: str = Field(default="unknown")
    notes: str = Field(default="")


class LabourDraftItem(BaseModel):
    """One estimated labour line grounded in labour_hour_estimate tool output."""

    model_config = ConfigDict(extra="forbid")

    operation_code: str = Field(..., min_length=1)
    operation_name: str = Field(..., min_length=1)
    estimated_hours: float = Field(..., ge=0.0)
    hourly_rate_usd: float = Field(..., ge=0.0)
    estimated_labour_cost_usd: float = Field(..., ge=0.0)
    requires_advisor_approval: bool = Field(default=False)


class SafetyDraft(BaseModel):
    """Safety notes grounded in safety_checklist tool output."""

    model_config = ConfigDict(extra="forbid")

    status: Literal["ok", "escalate_certified_tech", "refused", "error"]
    system: str = Field(..., min_length=1)
    risk_level: Literal["low", "medium", "high", "critical"]
    ppe_required: List[str] = Field(default_factory=list)
    pre_work_checks: List[str] = Field(default_factory=list)
    post_work_verification: List[str] = Field(default_factory=list)
    mandatory_signoff: bool = Field(default=True)
    message: str = Field(default="")


class JobCardDraft(BaseModel):
    """Fixed final JSON output contract returned by the assistant loop."""

    model_config = ConfigDict(extra="forbid")

    summary: str = Field(..., min_length=1)
    vehicle_category: str = Field(default="unknown")
    powertrain: str = Field(default="unknown")
    parts: List[PartDraftItem] = Field(default_factory=list)
    labour: List[LabourDraftItem] = Field(default_factory=list)
    total_estimated_hours: float = Field(..., ge=0.0)
    total_estimated_labour_usd: float = Field(..., ge=0.0)
    total_estimated_parts_usd: float = Field(..., ge=0.0)
    safety: SafetyDraft
    open_questions: List[str] = Field(default_factory=list)
    advisor_review_required: bool = Field(default=True)


class ToolCallRecord(BaseModel):
    """Visible trace entry for every tool invocation executed by the loop."""

    step: int = Field(..., ge=1)
    tool_name: str
    arguments: Dict[str, Any]
    status: str
    summary: str
    raw_result: Dict[str, Any]


class AssistantResult(BaseModel):
    """Envelope returned by run_assistant()."""

    ok: bool
    backend_used: str
    model_used: str
    stopped_reason: Literal[
        "completed",
        "max_tool_calls_reached",
        "max_steps_reached",
        "malformed_output_rejected",
        "client_error",
    ]
    steps_taken: int = Field(..., ge=0)
    tool_calls_count: int = Field(..., ge=0)
    max_tool_calls: int = Field(..., ge=1)
    tool_calls_made: List[ToolCallRecord] = Field(default_factory=list)
    draft: Optional[JobCardDraft] = None
    error: Optional[str] = None
    raw_final_output: Optional[str] = None


def _strip_code_fences(text: str) -> str:
    """Strip optional markdown ```json ... ``` fences around a JSON object."""
    stripped = text.strip()
    match = re.match(r"^```(?:json)?\s*(.*?)\s*```$", stripped, flags=re.DOTALL | re.IGNORECASE)
    if match:
        return match.group(1).strip()
    return stripped


def parse_and_validate_draft(raw_text: str) -> JobCardDraft:
    """Parse raw model text into a strict JobCardDraft or raise ValueError.

    Rejects:
    - Empty or non-JSON text
    - Non-object JSON (e.g., list, string, number)
    - Missing required sections (summary, parts, labour, safety, totals, open_questions)
    - Unexpected extra keys (extra='forbid')
    - Invalid field types or negative numbers
    """
    if not isinstance(raw_text, str) or not raw_text.strip():
        raise ValueError("Malformed output: final assistant response is empty.")

    cleaned = _strip_code_fences(raw_text)
    try:
        payload = json.loads(cleaned)
    except json.JSONDecodeError as exc:
        raise ValueError(f"Malformed JSON in final assistant output: {exc}") from exc

    if not isinstance(payload, dict):
        raise ValueError(f"Malformed output: expected JSON object, got {type(payload).__name__}.")

    try:
        return JobCardDraft.model_validate(payload)
    except ValidationError as exc:
        raise ValueError(f"Malformed job-card draft schema: {exc}") from exc
