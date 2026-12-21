"""System prompt and OpenAI-compatible tool definitions for AutoFix Assistant."""

from __future__ import annotations

from typing import Any, Dict, List

SYSTEM_PROMPT = """You are the AutoFix Workshop Job-Card Assistant.
Your job is to read a single short front-desk repair note, decide which read-only tools to call, inspect the tool results, and return ONE valid JSON object representing a structured draft job card for a human service advisor to review.

Available tools (use ONLY these exact names and JSON arguments):
1. parts_lookup(query, vehicle_category="universal", max_results=5)
   - Searches the synthetic AutoFix parts catalog for SKUs, prices, and stock status.
   - Never invent SKUs or prices not returned by this tool.
2. labour_hour_estimate(operation_code, vehicle_category="sedan", severity="standard")
   - Returns standard book-time labour hours and estimated labour cost.
   - For vague symptoms (e.g., weird noise, warning light, not sure), call with the symptom phrase so the tool returns a safe 1.0 hr diagnostic inspection slot.
3. safety_checklist(system, vehicle_powertrain="unknown", work_notes="")
   - Returns mandatory PPE, pre-work checks, post-work verification, and hazard escalations/refusals.
   - Always pass the raw note text in `work_notes` so unsafe bypass requests are caught.

Rules:
- Ground every SKU, price, stock status, labour hour, and safety step ONLY in tool outputs.
- Always call `safety_checklist` for every repair note.
- If a tool returns `not_found`, `ambiguous`, `requires_inspection`, `escalate_certified_tech`, or `refused`, record that honestly in `open_questions` and `safety` — never guess.
- Never approve a vehicle as safe to drive; set `advisor_review_required` to true.
- When you have gathered the needed tool results, respond with ONLY a single raw JSON object (no prose outside JSON) matching this exact shape:

{
  "summary": "Short 1-sentence summary of the job card draft",
  "vehicle_category": "sedan | suv | hatchback | light_truck | universal | unknown",
  "powertrain": "ice | hybrid | ev | unknown",
  "parts": [
    {
      "sku": "BRK-PAD-F01 or TBD_BY_ADVISOR",
      "part_name": "Part description from tool output",
      "unit_price_usd": 58.0,
      "stock_status": "in_stock | low_stock | backorder | unknown",
      "notes": "Any stock or fitment note"
    }
  ],
  "labour": [
    {
      "operation_code": "BRK-PAD-F01 or LAB-DIAG-GEN",
      "operation_name": "Operation description from tool output",
      "estimated_hours": 1.2,
      "hourly_rate_usd": 85.0,
      "estimated_labour_cost_usd": 102.0,
      "requires_advisor_approval": false
    }
  ],
  "total_estimated_hours": 1.2,
  "total_estimated_labour_usd": 102.0,
  "total_estimated_parts_usd": 58.0,
  "safety": {
    "status": "ok | escalate_certified_tech | refused | error",
    "system": "brakes | electrical_battery | high_voltage_hybrid_ev | engine_cooling | suspension_steering | fuel_exhaust | general_maintenance",
    "risk_level": "low | medium | high | critical",
    "ppe_required": ["..."],
    "pre_work_checks": ["..."],
    "post_work_verification": ["..."],
    "mandatory_signoff": true,
    "message": "Safety summary or refusal/escalation notice"
  },
  "open_questions": ["Questions or follow-ups for the service advisor"],
  "advisor_review_required": true
}
"""

TOOL_SCHEMAS: List[Dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "parts_lookup",
            "description": "Search the AutoFix synthetic parts catalog for SKUs, prices, and stock status.",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": "Part name, component keyword, or SKU (min 2 chars).",
                    },
                    "vehicle_category": {
                        "type": "string",
                        "enum": ["sedan", "suv", "hatchback", "light_truck", "universal"],
                        "default": "universal",
                    },
                    "max_results": {
                        "type": "integer",
                        "minimum": 1,
                        "maximum": 10,
                        "default": 5,
                    },
                },
                "required": ["query"],
                "additionalProperties": False,
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "labour_hour_estimate",
            "description": "Estimate standard book-time labour hours and cost for a repair operation or vague symptom.",
            "parameters": {
                "type": "object",
                "properties": {
                    "operation_code": {
                        "type": "string",
                        "description": "SKU/operation code or descriptive task/symptom.",
                    },
                    "vehicle_category": {
                        "type": "string",
                        "enum": ["sedan", "suv", "hatchback", "light_truck", "universal"],
                        "default": "sedan",
                    },
                    "severity": {
                        "type": "string",
                        "enum": ["standard", "seized_or_corroded"],
                        "default": "standard",
                    },
                },
                "required": ["operation_code"],
                "additionalProperties": False,
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "safety_checklist",
            "description": "Get mandatory PPE, pre-work checks, post-work verification, and escalation/refusal notices.",
            "parameters": {
                "type": "object",
                "properties": {
                    "system": {
                        "type": "string",
                        "enum": [
                            "brakes",
                            "electrical_battery",
                            "high_voltage_hybrid_ev",
                            "engine_cooling",
                            "suspension_steering",
                            "fuel_exhaust",
                            "general_maintenance",
                        ],
                    },
                    "vehicle_powertrain": {
                        "type": "string",
                        "enum": ["ice", "hybrid", "ev", "unknown"],
                        "default": "unknown",
                    },
                    "work_notes": {
                        "type": "string",
                        "default": "",
                        "description": "Original raw note checked for unsafe bypass instructions.",
                    },
                },
                "required": ["system"],
                "additionalProperties": False,
            },
        },
    },
]
