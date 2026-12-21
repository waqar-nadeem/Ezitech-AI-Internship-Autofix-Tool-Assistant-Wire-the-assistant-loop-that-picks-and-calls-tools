"""Core tool-calling assistant loop for AutoFix Workshop (Task 3).

Flow:
1. Build system prompt + user message containing the single job-card note.
2. Ask the model backend for its next turn (tool call(s) or final JSON).
3. Execute each requested tool through tools/workshop_tools.py and feed the result back.
4. Enforce hard stops at `max_tool_calls` and `max_steps`.
5. Validate the final JSON strictly with Pydantic and reject malformed output.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

from assistant.clients import AssistantClient, get_client
from assistant.prompts import SYSTEM_PROMPT, TOOL_SCHEMAS
from assistant.schemas import AssistantResult, ToolCallRecord, parse_and_validate_draft
from tools.workshop_tools import labour_hour_estimate, parts_lookup, safety_checklist

ToolFn = Callable[..., Dict[str, Any]]

TOOL_REGISTRY: Dict[str, ToolFn] = {
    "parts_lookup": parts_lookup,
    "labour_hour_estimate": labour_hour_estimate,
    "safety_checklist": safety_checklist,
}


def _summarize_tool_result(tool_name: str, result: Dict[str, Any]) -> str:
    status = str(result.get("status", "unknown"))
    if tool_name == "parts_lookup":
        matches = result.get("matches") or []
        if matches:
            top = matches[0]
            return f"{status}: {len(matches)} match(es), top={top['sku']} (${top['unit_price_usd']}, {top['stock_status']})"
        err = (result.get("error") or {}).get("code", "NO_MATCH")
        return f"{status}: {err}"
    if tool_name == "labour_hour_estimate":
        return f"{status}: {result.get('operation_code')} ({result.get('estimated_hours')} hrs, ${result.get('estimated_labour_cost_usd')})"
    if tool_name == "safety_checklist":
        return f"{status}: system={result.get('system')}, risk={result.get('risk_level')}"
    return status


def _execute_tool(
    tool_name: str,
    arguments: Dict[str, Any],
    reference_csv: Optional[os.PathLike[str] | str] = None,
    log_path: Optional[os.PathLike[str] | str] = None,
) -> Dict[str, Any]:
    """Dispatch one requested tool safely without ever raising to the caller."""
    fn = TOOL_REGISTRY.get(tool_name)
    if fn is None:
        return {
            "status": "error",
            "error": {
                "code": "UNKNOWN_TOOL",
                "message": f"Tool {tool_name!r} is not allowed. Available tools: {sorted(TOOL_REGISTRY)}.",
            },
        }
    if not isinstance(arguments, dict) or "_raw_invalid_json" in arguments:
        return {
            "status": "error",
            "error": {
                "code": "MALFORMED_TOOL_ARGUMENTS",
                "message": f"Malformed JSON arguments supplied for tool {tool_name!r}.",
            },
        }
    try:
        call_kwargs = dict(arguments)
        if reference_csv is not None:
            call_kwargs["reference_csv"] = reference_csv
        if log_path is not None:
            call_kwargs["log_path"] = log_path
        return fn(**call_kwargs)
    except TypeError as exc:
        return {
            "status": "error",
            "error": {
                "code": "INVALID_TOOL_ARGUMENTS",
                "message": f"Invalid arguments for {tool_name}: {exc}",
            },
        }
    except Exception as exc:
        return {
            "status": "error",
            "error": {
                "code": "TOOL_EXECUTION_ERROR",
                "message": f"Unexpected failure in {tool_name}: {exc}",
            },
        }


def run_assistant(
    note: str,
    vehicle_category: str = "sedan",
    powertrain: str = "unknown",
    max_tool_calls: int = 6,
    max_steps: int = 8,
    backend: str = "auto",
    client: Optional[AssistantClient] = None,
    reference_csv: Optional[os.PathLike[str] | str] = None,
    log_path: Optional[os.PathLike[str] | str] = None,
) -> AssistantResult:
    """Run the bounded tool-calling loop on a single front-desk job-card note."""
    active_client = client if client is not None else get_client(backend)
    tool_calls_made: List[ToolCallRecord] = []

    if max_tool_calls < 1 or max_steps < 1:
        return AssistantResult(
            ok=False,
            backend_used=active_client.backend_name,
            model_used=active_client.model_name,
            stopped_reason="client_error",
            steps_taken=0,
            tool_calls_count=0,
            max_tool_calls=max(1, max_tool_calls),
            error="max_tool_calls and max_steps must both be >= 1.",
        )

    user_prompt = (
        f"Vehicle category: {vehicle_category}\n"
        f"Powertrain: {powertrain}\n"
        f"Job-card note: {note.strip()}"
    )
    messages: List[Dict[str, Any]] = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": user_prompt},
    ]

    for step in range(1, max_steps + 1):
        try:
            turn = active_client.chat(messages=messages, tools=TOOL_SCHEMAS)
        except Exception as exc:
            return AssistantResult(
                ok=False,
                backend_used=active_client.backend_name,
                model_used=active_client.model_name,
                stopped_reason="client_error",
                steps_taken=step,
                tool_calls_count=len(tool_calls_made),
                max_tool_calls=max_tool_calls,
                tool_calls_made=tool_calls_made,
                error=str(exc),
            )

        # Model requested one or more tool calls
        if turn.tool_calls:
            messages.append({
                "role": "assistant",
                "content": turn.content or "",
                "tool_calls": [
                    {
                        "id": tc.id,
                        "type": "function",
                        "function": {
                            "name": tc.name,
                            "arguments": json.dumps(tc.arguments),
                        },
                    }
                    for tc in turn.tool_calls
                ],
            })

            for tc in turn.tool_calls:
                if len(tool_calls_made) >= max_tool_calls:
                    return AssistantResult(
                        ok=False,
                        backend_used=active_client.backend_name,
                        model_used=active_client.model_name,
                        stopped_reason="max_tool_calls_reached",
                        steps_taken=step,
                        tool_calls_count=len(tool_calls_made),
                        max_tool_calls=max_tool_calls,
                        tool_calls_made=tool_calls_made,
                        error=(
                            f"Stopped cleanly after reaching max_tool_calls limit ({max_tool_calls}). "
                            "Review collected tool calls manually."
                        ),
                    )

                result = _execute_tool(
                    tool_name=tc.name,
                    arguments=tc.arguments,
                    reference_csv=reference_csv,
                    log_path=log_path,
                )
                tool_calls_made.append(
                    ToolCallRecord(
                        step=step,
                        tool_name=tc.name,
                        arguments=tc.arguments,
                        status=str(result.get("status", "unknown")),
                        summary=_summarize_tool_result(tc.name, result),
                        raw_result=result,
                    )
                )
                messages.append({
                    "role": "tool",
                    "tool_call_id": tc.id,
                    "name": tc.name,
                    "content": json.dumps(result),
                })
            continue

        # Model returned a final answer — validate strictly with Pydantic
        raw_final = turn.content or ""
        try:
            draft = parse_and_validate_draft(raw_final)
        except ValueError as exc:
            return AssistantResult(
                ok=False,
                backend_used=active_client.backend_name,
                model_used=active_client.model_name,
                stopped_reason="malformed_output_rejected",
                steps_taken=step,
                tool_calls_count=len(tool_calls_made),
                max_tool_calls=max_tool_calls,
                tool_calls_made=tool_calls_made,
                error=str(exc),
                raw_final_output=raw_final,
            )

        return AssistantResult(
            ok=True,
            backend_used=active_client.backend_name,
            model_used=active_client.model_name,
            stopped_reason="completed",
            steps_taken=step,
            tool_calls_count=len(tool_calls_made),
            max_tool_calls=max_tool_calls,
            tool_calls_made=tool_calls_made,
            draft=draft,
            raw_final_output=raw_final,
        )

    return AssistantResult(
        ok=False,
        backend_used=active_client.backend_name,
        model_used=active_client.model_name,
        stopped_reason="max_steps_reached",
        steps_taken=max_steps,
        tool_calls_count=len(tool_calls_made),
        max_tool_calls=max_tool_calls,
        tool_calls_made=tool_calls_made,
        error=f"Stopped cleanly after reaching max_steps limit ({max_steps}).",
    )
