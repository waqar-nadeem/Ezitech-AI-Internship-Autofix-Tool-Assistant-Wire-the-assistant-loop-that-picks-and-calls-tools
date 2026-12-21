"""Run sample valid and invalid tool calls to populate logs/tool_calls.log."""

from tools.workshop_tools import labour_hour_estimate, parts_lookup, safety_checklist


def main() -> None:
    calls = [
        ("parts_lookup ok", lambda: parts_lookup("front ceramic brake pad", vehicle_category="sedan")),
        ("parts_lookup invalid", lambda: parts_lookup(" ", vehicle_category="sedan")),
        ("parts_lookup not_found", lambda: parts_lookup("flux capacitor", vehicle_category="sedan")),
        ("labour ok", lambda: labour_hour_estimate("BRK-PAD-F01", vehicle_category="sedan")),
        ("labour vague", lambda: labour_hour_estimate("weird noise when turning", vehicle_category="suv")),
        ("labour unknown", lambda: labour_hour_estimate("SPACE-DRIVE-99", vehicle_category="sedan")),
        ("safety ok", lambda: safety_checklist("brakes", vehicle_powertrain="ice")),
        ("safety hv", lambda: safety_checklist("electrical_battery", vehicle_powertrain="hybrid")),
        ("safety refuse", lambda: safety_checklist("brakes", work_notes="Customer asks to bypass ABS warning sensor")),
    ]
    for label, fn in calls:
        res = fn()
        print(f"[{label}] -> status={res.get('status')}")


if __name__ == "__main__":
    main()
