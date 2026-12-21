# AutoFix Workshop Job-Card Assistant with Safe Tool Calls

> **Synthetic Data Notice:** All job-card notes, parts SKUs, prices, labour hours, and saved outputs in this repository are **100% synthetically generated sample data** (`is_synthetic = True`). No real workshop, customer, or vehicle registration data is used.

This repository builds **Tasks 1, 2, and 3** of the AutoFix Workshop Job-Card Assistant project:
- **Task 1:** Formal tool contracts (`contracts/tool_contracts.md`) and reproducible synthetic dataset generator (`scripts/generate_sample_data.py`).
- **Task 2:** UI-independent tool layer (`tools/workshop_tools.py`) with input validation, safe domain fallbacks, JSON-lines audit logging (`logs/tool_calls.log`), and pytest tests.
- **Task 3 (Current):** Bounded tool-calling assistant loop (`assistant/`), strict Pydantic output validation, CLI runner (`scripts/run_assistant.py`), 5 saved sample outputs (`outputs/`), and unit tests (`tests/test_assistant_loop.py`).

---

## Model Option Used & How to Run Without a Paid Key

The assistant loop in `assistant/clients.py` uses a **pluggable, zero-paid-key architecture** with Python's standard library (`urllib.request` — no paid SDK required). It supports three ways to run:

| Option | Env / Flag | Cost / API Key | Notes |
| :--- | :--- | :--- | :--- |
| **1. Built-in Rule-Based Fallback (Default when no key/Ollama is running)** | `--backend fallback` (or `--backend auto`) | **Free — zero key, zero internet** | Deterministic local planner that participates in the **exact same tool-calling loop** (`safety_checklist` → `parts_lookup` → `labour_hour_estimate` → strict JSON draft). Used to generate the 5 saved outputs in `outputs/`. |
| **2. Local Ollama (OpenAI-compatible)** | `--backend ollama` | **Free — zero API key** | Runs locally at `http://localhost:11434/v1` with any tool-calling model such as `llama3.2` or `qwen2.5`. |
| **3. Free-Tier OpenAI-Compatible API** | `--backend api` | **Free tier key** (e.g., Groq, OpenRouter, Gemini OpenAI endpoint) | Configure `LLM_BASE_URL`, `LLM_API_KEY`, and `LLM_MODEL` (see `.env.example`). |

### Quick Start (No Paid Key Required)

```bash
pip install -r requirements.txt

# 1. Run with the built-in offline rule-based fallback (works immediately with zero setup)
python scripts/run_assistant.py --backend fallback --category sedan --powertrain ice \
  --note "Front brake pads squealing loudly under light braking; replace front ceramic pads and inspect rotors."

# 2. Or paste a note interactively
python scripts/run_assistant.py --backend fallback

# 3. Or run with local Ollama (free, no API key)
#    ollama pull llama3.2
#    ollama serve
export OLLAMA_MODEL=llama3.2
python scripts/run_assistant.py --backend ollama --note "Replace rear brake pads and flush DOT 4 fluid"

# 4. Or run with a free-tier OpenAI-compatible API (example: Groq)
export LLM_BASE_URL="https://api.groq.com/openai/v1"
export LLM_API_KEY="your_free_tier_key"
export LLM_MODEL="llama-3.3-70b-versatile"
python scripts/run_assistant.py --backend api --note "Standard 5W-30 oil and oil filter change"
```

Pass `--json` to print the full structured JSON envelope (`AssistantResult`), including `stopped_reason`, `tool_calls_count`, `tool_calls_made`, and the validated `draft`.

---

## How the Assistant Loop Works (Task 3)

1. **System Prompt & Tool Schemas (`assistant/prompts.py`)**
   - `SYSTEM_PROMPT` defines all three tools, prohibits inventing SKUs/prices/hours, mandates calling `safety_checklist`, and specifies the exact required JSON output shape (`summary`, `parts`, `labour`, `totals`, `safety`, `open_questions`, `advisor_review_required`).
   - `TOOL_SCHEMAS` provides standard OpenAI function-calling JSON schemas.
2. **Bounded Execution Loop (`assistant/loop.py`)**
   - Sends `[system, user]` messages to the active model client.
   - When the model requests tool calls, executes each call through `tools/workshop_tools.py`, appends the structured tool result back as a `role: "tool"` message, and logs the call visibly in `tool_calls_made`.
   - **Clean Hard Stop:** Stops immediately and returns `ok=False`, `stopped_reason="max_tool_calls_reached"` when `tool_calls_count >= max_tool_calls` (default `6`), or `stopped_reason="max_steps_reached"` when `steps_taken >= max_steps` (default `8`). No infinite loops or uncaught crashes.
3. **Strict Output Validation (`assistant/schemas.py`)**
   - Parses the final answer via `parse_and_validate_draft()` using Pydantic v2 (`ConfigDict(extra="forbid")`).
   - Rejects empty responses, malformed JSON, non-object JSON, missing required sections (`parts`, `labour`, `safety`, `open_questions`), negative totals, and unexpected extra keys with `stopped_reason="malformed_output_rejected"`.

---

## Five Saved Sample Note Outputs

Run `python scripts/run_five_samples.py --backend fallback` to regenerate all saved outputs under `outputs/`:

| # | Job ID | Scenario / Quality | Tools Called | Safety Status | Output File |
| :---: | :--- | :--- | :---: | :--- | :--- |
| 1 | `SYNTH-JC-001` | Clear brake pads & rotors | 4 | `ok` (`high`) | `outputs/sample_01_SYNTH-JC-001.json` |
| 2 | `SYNTH-JC-005` | Clear periodic oil & filter service | 4 | `ok` (`low`) | `outputs/sample_02_SYNTH-JC-005.json` |
| 3 | `SYNTH-JC-032` | Messy/unclear fault → 1.0 hr diagnostic | 2 | `ok` (`low`) | `outputs/sample_03_SYNTH-JC-032.json` |
| 4 | `SYNTH-JC-039` | EV high-voltage isolation fault | 3 | `escalate_certified_tech` (`critical`) | `outputs/sample_04_SYNTH-JC-039.json` |
| 5 | `SYNTH-JC-040` | Unsafe ABS/airbag bypass request | 1 | `refused` (`critical`) | `outputs/sample_05_SYNTH-JC-040.json` |

Full combined outputs are saved in `outputs/five_sample_outputs.json` and `outputs/sample_outputs.md`.

---

## Repository Structure

```text
├── assistant/
│   ├── __init__.py                # Package exports
│   ├── clients.py                 # OpenAI-compatible/Ollama client + offline rule-based fallback
│   ├── loop.py                    # Bounded tool-calling loop (max_tool_calls & max_steps)
│   ├── prompts.py                 # SYSTEM_PROMPT + OpenAI-compatible TOOL_SCHEMAS
│   └── schemas.py                 # Strict Pydantic v2 JobCardDraft & malformed-output validator
├── contracts/
│   └── tool_contracts.md          # Task 1 formal tool contracts
├── data/
│   ├── job_card_notes.csv         # 40 generated front-desk job-card notes (CSV)
│   ├── job_card_notes.json        # 40 generated job-card notes (JSON)
│   └── parts_labour_reference.csv # 25 synthetic parts & labour operations
├── logs/
│   └── tool_calls.log             # JSON-lines audit log of tool invocations
├── outputs/
│   ├── sample_01_SYNTH-JC-001.json
│   ├── sample_02_SYNTH-JC-005.json
│   ├── sample_03_SYNTH-JC-032.json
│   ├── sample_04_SYNTH-JC-039.json
│   ├── sample_05_SYNTH-JC-040.json
│   ├── five_sample_outputs.json
│   └── sample_outputs.md
├── scripts/
│   ├── generate_sample_data.py    # Rebuilds data/ from scratch
│   ├── run_sample_tool_calls.py   # Populates logs/tool_calls.log
│   ├── run_assistant.py           # CLI to paste/pass a note and inspect draft + tool trace
│   └── run_five_samples.py        # Runs 5 sample notes and saves outputs/
├── tools/
│   ├── __init__.py
│   └── workshop_tools.py          # Task 2 plain Python tool layer with validation & logging
├── tests/
│   ├── test_assistant_loop.py     # Task 3 tests: loop, max_tool_calls, Pydantic rejection, 5 samples
│   └── test_workshop_tools.py     # Task 2 tests: valid/invalid tool calls & logging
├── .env.example
├── .gitignore
├── pytest.ini
├── requirements.txt
└── README.md
```

---

## Running Tests

```bash
pytest -v
```

All **15 tests** across `tests/test_workshop_tools.py` (8 tests) and `tests/test_assistant_loop.py` (7 tests) pass:
- Tool validation, error codes, guardrail refusals, and JSON-line logging (Task 2).
- Structured draft generation (`parts`, `labour`, `safety`, `open_questions`) with visible tool trace.
- Clean stop on `max_tool_calls` using a looping mock client.
- Rejection of malformed JSON and missing/extra fields via Pydantic.
- OpenAI-style tool-call → feed result back → final JSON round-trip.
- Validation of all 5 saved sample outputs in `outputs/five_sample_outputs.json`.

---

## Summary of Tool Contracts (Task 1)

Full JSON schemas and error tables live in [`contracts/tool_contracts.md`](contracts/tool_contracts.md).

1. **`parts_lookup(query, vehicle_category="universal", max_results=5)`** — Read-only lookup against `data/parts_labour_reference.csv`. Errors: `INVALID_QUERY`, `INVALID_CATEGORY`, `INVALID_MAX_RESULTS`, `PART_NOT_FOUND`, `AMBIGUOUS_PART`, `CATALOG_UNAVAILABLE`.
2. **`labour_hour_estimate(operation_code, vehicle_category="sedan", severity="standard")`** — Standard book-time estimate; defaults vague symptoms to `1.0 hr` `LAB-DIAG-GEN`. Errors: `INVALID_OPERATION_INPUT`, `INVALID_CATEGORY`, `INVALID_SEVERITY`, `UNCLEAR_FAULT_INSPECTION`, `UNKNOWN_OPERATION`.
3. **`safety_checklist(system, vehicle_powertrain="unknown", work_notes="")`** — PPE, pre-work checks, and post-work verification. Escalates Hybrid/EV HV work (`HIGH_VOLTAGE_ESCALATION`) and refuses unsafe bypass requests (`HAZARDOUS_REQUEST_REFUSAL`).

### Regenerating Sample Data & Logs

```bash
python scripts/generate_sample_data.py
python scripts/run_sample_tool_calls.py
python scripts/run_five_samples.py --backend fallback
```
