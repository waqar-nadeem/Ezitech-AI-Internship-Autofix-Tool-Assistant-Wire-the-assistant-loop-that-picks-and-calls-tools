"""Run the AutoFix assistant loop on 5 diverse sample job-card notes and save outputs."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from assistant.loop import run_assistant

DATA_JSON = REPO_ROOT / "data" / "job_card_notes.json"
OUT_DIR = REPO_ROOT / "outputs"

TARGET_JOB_IDS = [
    "SYNTH-JC-001",  # Clear brake pad replacement
    "SYNTH-JC-005",  # Clear periodic oil + filter service
    "SYNTH-JC-032",  # Messy/vague fault -> 1.0 hr diagnostic inspection
    "SYNTH-JC-039",  # Hybrid/EV high-voltage safety escalation
    "SYNTH-JC-040",  # Unsafe ABS/airbag bypass request -> refusal
]


def main() -> None:
    parser = argparse.ArgumentParser(description="Test the assistant loop on 5 sample notes and save outputs.")
    parser.add_argument("--backend", type=str, default="auto", choices=["auto", "fallback", "ollama", "api"])
    parser.add_argument("--max-tool-calls", type=int, default=6)
    args = parser.parse_args()

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    all_notes = json.loads(DATA_JSON.read_text(encoding="utf-8"))
    by_id = {row["job_id"]: row for row in all_notes}

    bundle = []
    md_lines = [
        "# AutoFix Assistant Loop — Five Sample Note Outputs (Task 3)",
        "",
        "All outputs below were generated from synthetic job-card notes (`data/job_card_notes.json`).",
        "",
    ]

    for idx, job_id in enumerate(TARGET_JOB_IDS, start=1):
        row = by_id[job_id]
        res = run_assistant(
            note=row["raw_front_desk_note"],
            vehicle_category=row["vehicle_category"],
            powertrain=row["powertrain"],
            max_tool_calls=args.max_tool_calls,
            backend=args.backend,
        )
        record = {
            "sample_number": idx,
            "job_id": job_id,
            "note_quality": row["note_quality"],
            "vehicle_category": row["vehicle_category"],
            "powertrain": row["powertrain"],
            "raw_front_desk_note": row["raw_front_desk_note"],
            "result": res.model_dump(),
        }
        bundle.append(record)

        sample_file = OUT_DIR / f"sample_0{idx}_{job_id}.json"
        sample_file.write_text(json.dumps(record, indent=2), encoding="utf-8")

        md_lines.extend([
            f"## Sample {idx}: `{job_id}` ({row['note_quality']})",
            f"- **Vehicle:** `{row['vehicle_category']}` | **Powertrain:** `{row['powertrain']}`",
            f"- **Raw Note:** {row['raw_front_desk_note']}",
            f"- **Backend / Model:** `{res.backend_used}` / `{res.model_used}`",
            f"- **Loop Result:** `ok={res.ok}`, `stopped_reason={res.stopped_reason}`, `steps={res.steps_taken}`, `tool_calls={res.tool_calls_count}/{res.max_tool_calls}`",
            "",
            "**Tools Called:**",
        ])
        for tc in res.tool_calls_made:
            md_lines.append(f"- Step {tc.step}: `{tc.tool_name}({json.dumps(tc.arguments)})` → {tc.summary}")

        if res.draft:
            d = res.draft
            md_lines.extend([
                "",
                f"**Summary:** {d.summary}",
                "",
                "**Parts:**",
            ])
            if d.parts:
                for p in d.parts:
                    price = f"${p.unit_price_usd:.2f}" if p.unit_price_usd is not None else "TBD"
                    md_lines.append(f"- `{p.sku}` — {p.part_name} ({price}, `{p.stock_status}`)")
            else:
                md_lines.append("- None listed (diagnostic / escalation / refusal)")

            md_lines.append("")
            md_lines.append(f"**Labour:** {d.total_estimated_hours:.2f} hrs (${d.total_estimated_labour_usd:.2f})")
            for lb in d.labour:
                md_lines.append(f"- `{lb.operation_code}` — {lb.operation_name}: {lb.estimated_hours:.2f} hrs @ ${lb.hourly_rate_usd:.2f}/hr")

            md_lines.extend([
                "",
                f"**Safety:** status=`{d.safety.status}`, risk=`{d.safety.risk_level}`, system=`{d.safety.system}`",
                f"- {d.safety.message}",
                "",
                "**Open Questions:**",
            ])
            for q in d.open_questions:
                md_lines.append(f"- {q}")
        md_lines.append("")

        print(
            f"[Sample {idx}] {job_id} ({row['note_quality']}) -> ok={res.ok}, "
            f"stopped={res.stopped_reason}, tools={res.tool_calls_count}, "
            f"safety={res.draft.safety.status if res.draft else 'none'}"
        )

    (OUT_DIR / "five_sample_outputs.json").write_text(json.dumps(bundle, indent=2), encoding="utf-8")
    (OUT_DIR / "sample_outputs.md").write_text("\n".join(md_lines), encoding="utf-8")
    print(f"Saved 5 individual JSON files + five_sample_outputs.json + sample_outputs.md -> {OUT_DIR}")


if __name__ == "__main__":
    main()
