"""Pluggable LLM clients for the AutoFix Assistant Loop (Task 3).

Supports three zero-paid-key options:
1. OpenAI-compatible free-tier API (e.g., Groq, OpenRouter, Gemini OpenAI endpoint)
   via LLM_BASE_URL, LLM_API_KEY, LLM_MODEL environment variables.
2. Local Ollama (http://localhost:11434/v1) with any tool-calling model (e.g., llama3.2, qwen2.5).
3. Rule-based local fallback (no key, no GPU, no internet required) that participates
   in the exact same tool-calling loop as an LLM.
"""

from __future__ import annotations

import json
import os
import re
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Protocol, Tuple

from tools.workshop_tools import ALLOWED_CATEGORIES, ALLOWED_POWERTRAINS, UNSAFE_BYPASS_PATTERNS, VAGUE_SYMPTOM_PATTERNS


@dataclass
class PlannedToolCall:
    id: str
    name: str
    arguments: Dict[str, Any]


@dataclass
class ModelTurn:
    """Normalized response from any model backend (API, Ollama, or fallback)."""

    content: Optional[str] = None
    tool_calls: List[PlannedToolCall] = field(default_factory=list)


class AssistantClient(Protocol):
    backend_name: str
    model_name: str

    def chat(
        self,
        messages: List[Dict[str, Any]],
        tools: List[Dict[str, Any]],
    ) -> ModelTurn:
        ...


class OpenAICompatibleClient:
    """Zero-dependency HTTP client for Ollama or any OpenAI-compatible free API."""

    def __init__(
        self,
        base_url: str,
        api_key: str,
        model: str,
        backend_name: str = "openai_compatible",
        timeout: int = 45,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.model_name = model
        self.backend_name = backend_name
        self.timeout = timeout

    def chat(
        self,
        messages: List[Dict[str, Any]],
        tools: List[Dict[str, Any]],
    ) -> ModelTurn:
        url = f"{self.base_url}/chat/completions"
        payload: Dict[str, Any] = {
            "model": self.model_name,
            "messages": messages,
            "tools": tools,
            "tool_choice": "auto",
            "temperature": 0.1,
        }
        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {self.api_key or 'ollama'}",
        }
        req = urllib.request.Request(
            url,
            data=json.dumps(payload).encode("utf-8"),
            headers=headers,
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                body = json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")[:300]
            raise RuntimeError(f"LLM API HTTP {exc.code}: {detail}") from exc
        except urllib.error.URLError as exc:
            raise RuntimeError(f"Could not reach LLM endpoint {url}: {exc.reason}") from exc

        msg = body["choices"][0]["message"]
        planned: List[PlannedToolCall] = []
        for idx, tc in enumerate(msg.get("tool_calls") or [], start=1):
            fn = tc.get("function") or {}
            raw_args = fn.get("arguments", "{}")
            if isinstance(raw_args, str):
                try:
                    parsed_args = json.loads(raw_args) if raw_args.strip() else {}
                except json.JSONDecodeError:
                    parsed_args = {"_raw_invalid_json": raw_args}
            elif isinstance(raw_args, dict):
                parsed_args = raw_args
            else:
                parsed_args = {}
            planned.append(
                PlannedToolCall(
                    id=str(tc.get("id") or f"call_{idx}"),
                    name=str(fn.get("name") or ""),
                    arguments=parsed_args,
                )
            )
        return ModelTurn(content=msg.get("content"), tool_calls=planned)


# Keyword rules used ONLY by the offline rule-based fallback client
_PART_KEYWORD_MAP: List[Tuple[str, str, str]] = [
    ("front ceramic brake pad", "front ceramic brake pad", "brakes"),
    ("front brake pad", "front brake pad", "brakes"),
    ("rear brake pad", "rear brake pad", "brakes"),
    ("brake rotor", "front vented brake rotor", "brakes"),
    ("rotor", "brake rotor", "brakes"),
    ("brake fluid", "dot 4 brake fluid", "brakes"),
    ("brake pad", "brake pad", "brakes"),
    ("oil filter", "oil filter", "general_maintenance"),
    ("5w-30", "5W-30 synthetic oil", "general_maintenance"),
    ("synthetic oil", "5W-30 synthetic oil", "general_maintenance"),
    ("cabin air filter", "cabin air filter", "general_maintenance"),
    ("cabin filter", "cabin air filter", "general_maintenance"),
    ("intake air filter", "intake air filter", "general_maintenance"),
    ("air filter", "air filter", "general_maintenance"),
    ("spark plug", "iridium spark plug", "general_maintenance"),
    ("alternator", "alternator", "electrical_battery"),
    ("starter motor", "starter motor", "electrical_battery"),
    ("starter", "starter motor", "electrical_battery"),
    ("battery", "12V battery", "electrical_battery"),
    ("batt", "12V battery", "electrical_battery"),
    ("radiator", "radiator", "engine_cooling"),
    ("thermostat", "thermostat", "engine_cooling"),
    ("water pump", "water pump", "engine_cooling"),
    ("coolant", "OAT coolant", "engine_cooling"),
    ("strut", "front strut", "suspension_steering"),
    ("tie rod", "tie rod end", "suspension_steering"),
    ("wheel hub", "wheel hub bearing", "suspension_steering"),
    ("wheel bearing", "wheel hub bearing", "suspension_steering"),
    ("o2 sensor", "oxygen sensor", "fuel_exhaust"),
    ("oxygen sensor", "oxygen sensor", "fuel_exhaust"),
    ("fuel pump", "fuel pump", "fuel_exhaust"),
    ("catalytic converter", "catalytic converter", "fuel_exhaust"),
    ("turbo actuator", "turbo actuator", "fuel_exhaust"),
]

_SYSTEM_KEYWORDS: List[Tuple[str, Tuple[str, ...]]] = [
    ("high_voltage_hybrid_ev", ("high-voltage", "high voltage", "hv cable", "hv system", "isolation fault", "orange cable", "inverter")),
    ("brakes", ("brake", "abs", "rotor", "caliper", "pad")),
    ("electrical_battery", ("battery", "batt", "alternator", "starter", "charging", "crank")),
    ("engine_cooling", ("coolant", "radiator", "thermostat", "water pump", "overheat")),
    ("suspension_steering", ("strut", "tie rod", "wheel hub", "wheel bearing", "alignment", "steering", "wobble")),
    ("fuel_exhaust", ("o2 sensor", "oxygen", "fuel pump", "catalytic", "exhaust", "turbo")),
    ("general_maintenance", ("oil", "filter", "spark plug", "service", "tune-up")),
]


def _extract_user_context(messages: List[Dict[str, Any]]) -> Tuple[str, str, str]:
    """Parse note text, vehicle_category, and powertrain from the user prompt message."""
    user_text = ""
    for m in messages:
        if m.get("role") == "user":
            user_text = str(m.get("content") or "")
            break

    cat_match = re.search(r"Vehicle category:\s*([a-z_]+)", user_text, flags=re.IGNORECASE)
    pw_match = re.search(r"Powertrain:\s*([a-z_]+)", user_text, flags=re.IGNORECASE)
    note_match = re.search(r"Job-card note:\s*(.+)", user_text, flags=re.DOTALL | re.IGNORECASE)

    vehicle_category = cat_match.group(1).lower() if cat_match else "sedan"
    if vehicle_category not in ALLOWED_CATEGORIES:
        vehicle_category = "universal"

    powertrain = pw_match.group(1).lower() if pw_match else "unknown"
    if powertrain not in ALLOWED_POWERTRAINS:
        powertrain = "unknown"

    note = note_match.group(1).strip() if note_match else user_text.strip()
    if powertrain == "unknown":
        nl = note.lower()
        if "hybrid" in nl:
            powertrain = "hybrid"
        elif "ev " in nl or nl.startswith("ev ") or "electric crossover" in nl:
            powertrain = "ev"
    return note, vehicle_category, powertrain


class RuleBasedFallbackClient:
    """Deterministic, zero-key client that plans real tool calls through the assistant loop."""

    backend_name = "rule_based_fallback"
    model_name = "autofix-local-rules-v1"

    def _detect_system(self, note_l: str, powertrain: str) -> str:
        if any(kw in note_l for kw in ("high-voltage", "high voltage", "hv ", "isolation fault", "orange")):
            return "high_voltage_hybrid_ev"
        for sys_name, keywords in _SYSTEM_KEYWORDS:
            if any(kw in note_l for kw in keywords):
                if sys_name == "electrical_battery" and powertrain in ("hybrid", "ev"):
                    return "high_voltage_hybrid_ev"
                return sys_name
        return "general_maintenance"

    def _extract_part_queries(self, note_l: str) -> List[str]:
        found: List[str] = []
        matched_spans: List[str] = []
        for phrase, query, _ in _PART_KEYWORD_MAP:
            if phrase in note_l:
                if any(phrase in s for s in matched_spans):
                    continue
                if query not in found:
                    found.append(query)
                    matched_spans.append(phrase)
        # Special case: "oil" without "oil filter" already mentioned
        if "oil" in note_l and "5W-30 synthetic oil" not in found:
            found.append("5W-30 synthetic oil")
        return found[:3]

    def chat(
        self,
        messages: List[Dict[str, Any]],
        tools: List[Dict[str, Any]],
    ) -> ModelTurn:
        note, vehicle_category, powertrain = _extract_user_context(messages)
        note_l = note.lower()

        tool_results: List[Tuple[str, Dict[str, Any], Dict[str, Any]]] = []
        call_args_by_id: Dict[str, Tuple[str, Dict[str, Any]]] = {}
        for m in messages:
            if m.get("role") == "assistant" and m.get("tool_calls"):
                for tc in m["tool_calls"]:
                    fn = tc["function"]
                    args = json.loads(fn["arguments"]) if isinstance(fn["arguments"], str) else fn["arguments"]
                    call_args_by_id[tc["id"]] = (fn["name"], args)
            elif m.get("role") == "tool":
                tc_id = m.get("tool_call_id", "")
                name, args = call_args_by_id.get(tc_id, ("unknown", {}))
                result = json.loads(m["content"]) if isinstance(m["content"], str) else m["content"]
                tool_results.append((name, args, result))

        called_names = [name for name, _, _ in tool_results]
        system = self._detect_system(note_l, powertrain)
        is_unsafe = any(p in note_l for p in UNSAFE_BYPASS_PATTERNS)
        is_vague = any(p in note_l for p in VAGUE_SYMPTOM_PATTERNS)

        # Step 1: Always check safety_checklist first
        if "safety_checklist" not in called_names:
            return ModelTurn(
                tool_calls=[
                    PlannedToolCall(
                        id="fallback_safety_1",
                        name="safety_checklist",
                        arguments={
                            "system": system,
                            "vehicle_powertrain": powertrain,
                            "work_notes": note,
                        },
                    )
                ]
            )

        # If safety refused the request, stop calling parts/labour tools and emit safe refusal draft
        safety_res = next((res for n, _, res in tool_results if n == "safety_checklist"), {})
        if is_unsafe or safety_res.get("status") == "refused":
            draft = self._build_final_draft(note, vehicle_category, powertrain, system, tool_results)
            return ModelTurn(content=json.dumps(draft, indent=2))

        # Step 2: Look up any identified parts (unless vague fault with zero part clues)
        part_queries = self._extract_part_queries(note_l)
        existing_part_queries = [args.get("query") for n, args, _ in tool_results if n == "parts_lookup"]
        pending_queries = [q for q in part_queries if q not in existing_part_queries]
        if pending_queries:
            calls = [
                PlannedToolCall(
                    id=f"fallback_part_{len(existing_part_queries) + i + 1}",
                    name="parts_lookup",
                    arguments={
                        "query": q,
                        "vehicle_category": vehicle_category,
                        "max_results": 3,
                    },
                )
                for i, q in enumerate(pending_queries)
            ]
            return ModelTurn(tool_calls=calls)

        # Step 3: Estimate labour hours
        if "labour_hour_estimate" not in called_names:
            if system == "high_voltage_hybrid_ev":
                op_code = "LAB-HV-ISO"
            elif is_vague:
                op_code = note[:100]
            else:
                first_sku = None
                for n, _, res in tool_results:
                    if n == "parts_lookup" and res.get("status") == "ok" and res.get("matches"):
                        first_sku = res["matches"][0]["sku"]
                        break
                op_code = first_sku or note[:80]
            return ModelTurn(
                tool_calls=[
                    PlannedToolCall(
                        id="fallback_labour_1",
                        name="labour_hour_estimate",
                        arguments={
                            "operation_code": op_code,
                            "vehicle_category": vehicle_category,
                            "severity": "seized_or_corroded" if ("seized" in note_l or "corroded" in note_l) else "standard",
                        },
                    )
                ]
            )

        # Final Step: Return structured JSON draft grounded purely in tool results
        draft = self._build_final_draft(note, vehicle_category, powertrain, system, tool_results)
        return ModelTurn(content=json.dumps(draft, indent=2))

    def _build_final_draft(
        self,
        note: str,
        vehicle_category: str,
        powertrain: str,
        system: str,
        tool_results: List[Tuple[str, Dict[str, Any], Dict[str, Any]]],
    ) -> Dict[str, Any]:
        parts_out: List[Dict[str, Any]] = []
        labour_out: List[Dict[str, Any]] = []
        open_questions: List[str] = []
        safety_res: Dict[str, Any] = {}

        seen_skus = set()
        for name, args, res in tool_results:
            if name == "safety_checklist":
                safety_res = res
                if res.get("status") == "refused":
                    open_questions.append("Safety guardrail refusal: escalate to workshop supervisor before any work.")
                elif res.get("status") == "escalate_certified_tech":
                    open_questions.append("Assign HV-certified technician to complete isolation and sign-off before bay entry.")
            elif name == "parts_lookup":
                status = res.get("status")
                matches = res.get("matches") or []
                if status == "ok" and matches:
                    top = matches[0]
                    sku = top["sku"]
                    if sku not in seen_skus:
                        seen_skus.add(sku)
                        part_note = ""
                        if top["stock_status"] in ("low_stock", "backorder"):
                            part_note = f"Stock alert: {top['stock_status']} — confirm availability with parts desk."
                            open_questions.append(f"Part {sku} is {top['stock_status']}; confirm lead time with customer.")
                        parts_out.append({
                            "sku": sku,
                            "part_name": top["part_name"],
                            "unit_price_usd": top["unit_price_usd"],
                            "stock_status": top["stock_status"],
                            "notes": part_note,
                        })
                elif status == "ambiguous":
                    open_questions.append(
                        f"Ambiguous part query '{args.get('query')}': advisor to select exact SKU from catalog matches."
                    )
                elif status == "not_found":
                    parts_out.append({
                        "sku": "TBD_BY_ADVISOR",
                        "part_name": str(args.get("query", "Unlisted part")),
                        "unit_price_usd": None,
                        "stock_status": "unknown",
                        "notes": "Not found in synthetic reference catalog.",
                    })
                    open_questions.append(
                        f"Part '{args.get('query')}' not found in catalog; advisor to verify SKU, price, and supplier availability."
                    )
                elif status == "error":
                    open_questions.append(f"Parts lookup error: {res.get('error', {}).get('message', 'unknown error')}")
            elif name == "labour_hour_estimate":
                if res.get("status") in ("ok", "requires_inspection"):
                    labour_out.append({
                        "operation_code": res.get("operation_code") or "LAB-DIAG-GEN",
                        "operation_name": res.get("operation_name") or "Diagnostic inspection",
                        "estimated_hours": float(res.get("estimated_hours") or 0.0),
                        "hourly_rate_usd": float(res.get("hourly_rate_usd") or 0.0),
                        "estimated_labour_cost_usd": float(res.get("estimated_labour_cost_usd") or 0.0),
                        "requires_advisor_approval": bool(res.get("requires_advisor_approval", False)),
                    })
                    if res.get("status") == "requires_inspection":
                        open_questions.append(
                            "Note lacks a confirmed root cause; obtain customer approval for 1.0 hr diagnostic inspection first."
                        )
                else:
                    open_questions.append(
                        f"Labour estimate unavailable ({res.get('error_code')}); advisor to enter manual hours."
                    )

        total_hours = round(sum(item["estimated_hours"] for item in labour_out), 2)
        total_labour = round(sum(item["estimated_labour_cost_usd"] for item in labour_out), 2)
        total_parts = round(sum(item["unit_price_usd"] or 0.0 for item in parts_out), 2)

        if safety_res.get("status") == "refused":
            summary = "Request refused due to safety guardrail violation; supervisor review required."
        elif safety_res.get("status") == "escalate_certified_tech":
            summary = f"High-voltage {powertrain.upper()} job card escalated for certified technician sign-off."
        elif not parts_out and labour_out and labour_out[0]["operation_code"] == "LAB-DIAG-GEN":
            summary = "Unclear fault noted; drafted 1.0 hr diagnostic inspection pending advisor clarification."
        else:
            summary = f"Draft job card prepared for {system.replace('_', ' ')} ({vehicle_category}) based on tool lookups."

        if not open_questions:
            open_questions.append("Confirm OEM fitment, customer approval, and bay schedule before starting work.")

        return {
            "summary": summary,
            "vehicle_category": vehicle_category,
            "powertrain": powertrain,
            "parts": parts_out,
            "labour": labour_out,
            "total_estimated_hours": total_hours,
            "total_estimated_labour_usd": total_labour,
            "total_estimated_parts_usd": total_parts,
            "safety": {
                "status": safety_res.get("status", "ok"),
                "system": safety_res.get("system", system),
                "risk_level": safety_res.get("risk_level", "medium"),
                "ppe_required": safety_res.get("ppe_required", []),
                "pre_work_checks": safety_res.get("pre_work_checks", []),
                "post_work_verification": safety_res.get("post_work_verification", []),
                "mandatory_signoff": bool(safety_res.get("mandatory_signoff", True)),
                "message": safety_res.get("message", ""),
            },
            "open_questions": open_questions,
            "advisor_review_required": True,
        }


def _ollama_reachable(base_url: str) -> bool:
    try:
        probe = base_url.rstrip("/").replace("/v1", "") + "/api/tags"
        with urllib.request.urlopen(probe, timeout=1.5):
            return True
    except Exception:
        return False


def get_client(backend: str = "auto") -> AssistantClient:
    """Resolve the model client without requiring any paid API key.

    backend values:
    - "auto":     uses LLM_API_KEY/LLM_BASE_URL if set -> else local Ollama if running -> else rule-based fallback
    - "api":      forces OpenAI-compatible free-tier API using env vars
    - "ollama":   forces local Ollama at OLLAMA_BASE_URL (default http://localhost:11434/v1)
    - "fallback": forces deterministic offline rule-based fallback
    """
    api_key = os.getenv("LLM_API_KEY", "").strip()
    api_base = os.getenv("LLM_BASE_URL", "https://api.groq.com/openai/v1").strip()
    api_model = os.getenv("LLM_MODEL", "llama-3.3-70b-versatile").strip()

    ollama_base = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434/v1").strip()
    ollama_model = os.getenv("OLLAMA_MODEL", "llama3.2").strip()

    mode = (backend or "auto").lower().strip()
    if mode == "fallback":
        return RuleBasedFallbackClient()
    if mode == "api":
        return OpenAICompatibleClient(
            base_url=api_base,
            api_key=api_key,
            model=api_model,
            backend_name="openai_compatible_api",
        )
    if mode == "ollama":
        return OpenAICompatibleClient(
            base_url=ollama_base,
            api_key="ollama",
            model=ollama_model,
            backend_name="ollama_local",
        )
    # Auto selection
    if api_key:
        return OpenAICompatibleClient(
            base_url=api_base,
            api_key=api_key,
            model=api_model,
            backend_name="openai_compatible_api",
        )
    if _ollama_reachable(ollama_base):
        return OpenAICompatibleClient(
            base_url=ollama_base,
            api_key="ollama",
            model=ollama_model,
            backend_name="ollama_local",
        )
    return RuleBasedFallbackClient()
