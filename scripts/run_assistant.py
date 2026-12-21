"""Interactive CLI for the AutoFix Workshop Job-Card Assistant (Task 3).

Examples:
    python scripts/run_assistant.py --note "Front brake pads squealing; replace front ceramic pads" --category sedan
    python scripts/run_assistant.py --backend fallback --json --note "Hybrid sedan orange HV cable chafed"
    python scripts/run_assistant.py   # prompts you to paste a job-card note
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from assistant.loop import run_assistant
from assistant.schemas import AssistantResult


def format_result(res: AssistantResult) -> str:
    lines = [
        "=" * 72,
        "AUTOFIX WORKSHOP — STRUCTURED JOB-CARD DRAFT",
        "=" * 72,
        f"Backend / Model : {res.backend_used} / {res.model_used}",
        f"Status          : {'OK' if res.ok else 'STOPPED / REJECTED'} ({res.stopped_reason})",
        f"Steps / Tools   : {res.steps_taken} step(s) | {res.tool_calls_count}/{res.max_tool_calls} tool call(s)",
        "",
        "--- TOOLS CALLED ---",
    ]
    if res.tool_calls_made:
        for tc in res.tool_calls_made:
            lines.append(f"  {tc.step}. {tc.tool_name}({tc.arguments}) -> {tc.summary}")
    else:
        lines.append("  (none)")

    if not res.ok or res.draft is None:
        lines.extend(["", "--- ERROR ---", f"  {res.error}"])
        return "\n".join(lines)

    d = res.draft
    lines.extend([
        "",
        f"Summary         : {d.summary}",
        f"Vehicle         : {d.vehicle_category} | Powertrain: {d.powertrain}",
        "",
        "--- PARTS ---",
    ])
    if d.parts:
        for p in d.parts:
            price = f"${p.unit_price_usd:.2f}" if p.unit_price_usd is not None else "TBD"
            note = f" | {p.notes}" if p.notes else ""
            lines.append(f"  - [{p.sku}] {p.part_name} | {price} | {p.stock_status}{note}")
    else:
        lines.append("  - None listed yet (diagnostic or advisor review required).")

    lines.extend(["", "--- LABOUR HOURS ---"])
    if d.labour:
        for lb in d.labour:
            flag = " [advisor approval]" if lb.requires_advisor_approval else ""
            lines.append(
                f"  - [{lb.operation_code}] {lb.operation_name}: "
                f"{lb.estimated_hours:.2f} hrs @ ${lb.hourly_rate_usd:.2f}/hr = ${lb.estimated_labour_cost_usd:.2f}{flag}"
            )
    else:
        lines.append("  - No labour estimate generated.")
    lines.append(
        f"  Totals: {d.total_estimated_hours:.2f} hrs | "
        f"Labour ${d.total_estimated_labour_usd:.2f} | Parts ${d.total_estimated_parts_usd:.2f}"
    )

    lines.extend([
        "",
        "--- SAFETY NOTES ---",
        f"  Status / Risk   : {d.safety.status} | {d.safety.risk_level.upper()} | System: {d.safety.system}",
        f"  Mandatory Sign  : {'Yes' if d.safety.mandatory_signoff else 'No'}",
    ])
    if d.safety.message:
        lines.append(f"  Notice          : {d.safety.message}")
    if d.safety.ppe_required:
        lines.append(f"  PPE             : {', '.join(d.safety.ppe_required)}")
    for chk in d.safety.pre_work_checks:
        lines.append(f"  [Pre]  {chk}")
    for ver in d.safety.post_work_verification:
        lines.append(f"  [Post] {ver}")

    lines.extend(["", "--- OPEN QUESTIONS ---"])
    for q in d.open_questions:
        lines.append(f"  ? {q}")
    lines.append("=" * 72)
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the AutoFix tool-calling assistant on one job-card note.")
    parser.add_argument("--note", type=str, default=None, help="Raw front-desk job-card note text.")
    parser.add_argument("--category", type=str, default="sedan", help="Vehicle category (sedan, suv, hatchback, light_truck, universal).")
    parser.add_argument("--powertrain", type=str, default="unknown", help="Powertrain (ice, hybrid, ev, unknown).")
    parser.add_argument("--backend", type=str, default="auto", choices=["auto", "fallback", "ollama", "api"], help="Model backend.")
    parser.add_argument("--max-tool-calls", type=int, default=6, help="Maximum number of tool calls before stopping cleanly.")
    parser.add_argument("--max-steps", type=int, default=8, help="Maximum number of loop steps before stopping cleanly.")
    parser.add_argument("--json", action="store_true", help="Output raw structured JSON instead of formatted text.")
    args = parser.parse_args()

    note = args.note
    if not note:
        print("Paste the front-desk job-card note below (press Enter when done):")
        note = input("> ").strip()

    if not note:
        print("Error: job-card note cannot be empty.", file=sys.stderr)
        sys.exit(1)

    res = run_assistant(
        note=note,
        vehicle_category=args.category,
        powertrain=args.powertrain,
        max_tool_calls=args.max_tool_calls,
        max_steps=args.max_steps,
        backend=args.backend,
    )
    if args.json:
        print(res.model_dump_json(indent=2))
    else:
        print(format_result(res))


if __name__ == "__main__":
    main()
