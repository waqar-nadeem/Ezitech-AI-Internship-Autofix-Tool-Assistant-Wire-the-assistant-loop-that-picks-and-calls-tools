# AutoFix Assistant Loop — Five Sample Note Outputs (Task 3)

All outputs below were generated from synthetic job-card notes (`data/job_card_notes.json`).

## Sample 1: `SYNTH-JC-001` (clear)
- **Vehicle:** `sedan` | **Powertrain:** `ice`
- **Raw Note:** Front brake pads squealing loudly under light braking; replace front ceramic pads and inspect rotors.
- **Backend / Model:** `rule_based_fallback` / `autofix-local-rules-v1`
- **Loop Result:** `ok=True`, `stopped_reason=completed`, `steps=4`, `tool_calls=4/6`

**Tools Called:**
- Step 1: `safety_checklist({"system": "brakes", "vehicle_powertrain": "ice", "work_notes": "Front brake pads squealing loudly under light braking; replace front ceramic pads and inspect rotors."})` → ok: system=brakes, risk=high
- Step 2: `parts_lookup({"query": "front brake pad", "vehicle_category": "sedan", "max_results": 3})` → ok: 3 match(es), top=BRK-PAD-F01 ($58.0, in_stock)
- Step 2: `parts_lookup({"query": "brake rotor", "vehicle_category": "sedan", "max_results": 3})` → ok: 3 match(es), top=BRK-ROT-F01 ($112.0, in_stock)
- Step 3: `labour_hour_estimate({"operation_code": "BRK-PAD-F01", "vehicle_category": "sedan", "severity": "standard"})` → ok: BRK-PAD-F01 (1.2 hrs, $102.0)

**Summary:** Draft job card prepared for brakes (sedan) based on tool lookups.

**Parts:**
- `BRK-PAD-F01` — Front Ceramic Brake Pad Set ($58.00, `in_stock`)
- `BRK-ROT-F01` — Front Vented Brake Rotor (Pair) ($112.00, `in_stock`)

**Labour:** 1.20 hrs ($102.00)
- `BRK-PAD-F01` — Front Ceramic Brake Pad Set: 1.20 hrs @ $85.00/hr

**Safety:** status=`ok`, risk=`high`, system=`brakes`
- Standard safety checklist loaded for brakes.

**Open Questions:**
- Confirm OEM fitment, customer approval, and bay schedule before starting work.

## Sample 2: `SYNTH-JC-005` (clear)
- **Vehicle:** `suv` | **Powertrain:** `ice`
- **Raw Note:** Due for 10,000 km periodic service: drain oil, replace 5W-30 synthetic oil and spin-on oil filter.
- **Backend / Model:** `rule_based_fallback` / `autofix-local-rules-v1`
- **Loop Result:** `ok=True`, `stopped_reason=completed`, `steps=4`, `tool_calls=4/6`

**Tools Called:**
- Step 1: `safety_checklist({"system": "general_maintenance", "vehicle_powertrain": "ice", "work_notes": "Due for 10,000 km periodic service: drain oil, replace 5W-30 synthetic oil and spin-on oil filter."})` → ok: system=general_maintenance, risk=low
- Step 2: `parts_lookup({"query": "oil filter", "vehicle_category": "suv", "max_results": 3})` → ok: 3 match(es), top=FLT-OIL-101 ($12.0, in_stock)
- Step 2: `parts_lookup({"query": "5W-30 synthetic oil", "vehicle_category": "suv", "max_results": 3})` → ok: 3 match(es), top=OIL-5W30-SYN ($42.0, in_stock)
- Step 3: `labour_hour_estimate({"operation_code": "FLT-OIL-101", "vehicle_category": "suv", "severity": "standard"})` → ok: FLT-OIL-101 (0.57 hrs, $45.6)

**Summary:** Draft job card prepared for general maintenance (suv) based on tool lookups.

**Parts:**
- `FLT-OIL-101` — Spin-On Engine Oil Filter ($12.00, `in_stock`)
- `OIL-5W30-SYN` — Full Synthetic Engine Oil 5W-30 (5L) ($42.00, `in_stock`)

**Labour:** 0.57 hrs ($45.60)
- `FLT-OIL-101` — Spin-On Engine Oil Filter: 0.57 hrs @ $80.00/hr

**Safety:** status=`ok`, risk=`low`, system=`general_maintenance`
- Standard safety checklist loaded for general_maintenance.

**Open Questions:**
- Confirm OEM fitment, customer approval, and bay schedule before starting work.

## Sample 3: `SYNTH-JC-032` (messy_unclear_fault)
- **Vehicle:** `suv` | **Powertrain:** `ice`
- **Raw Note:** car makes a weird clunk-whirring noise sometimes when turning or maybe braking?? customer not sure
- **Backend / Model:** `rule_based_fallback` / `autofix-local-rules-v1`
- **Loop Result:** `ok=True`, `stopped_reason=completed`, `steps=3`, `tool_calls=2/6`

**Tools Called:**
- Step 1: `safety_checklist({"system": "general_maintenance", "vehicle_powertrain": "ice", "work_notes": "car makes a weird clunk-whirring noise sometimes when turning or maybe braking?? customer not sure"})` → ok: system=general_maintenance, risk=low
- Step 2: `labour_hour_estimate({"operation_code": "car makes a weird clunk-whirring noise sometimes when turning or maybe braking?? customer not sure", "vehicle_category": "suv", "severity": "standard"})` → requires_inspection: LAB-DIAG-GEN (1.0 hrs, $85.0)

**Summary:** Unclear fault noted; drafted 1.0 hr diagnostic inspection pending advisor clarification.

**Parts:**
- None listed (diagnostic / escalation / refusal)

**Labour:** 1.00 hrs ($85.00)
- `LAB-DIAG-GEN` — General OBD-II & Visual Diagnostic Inspection: 1.00 hrs @ $85.00/hr

**Safety:** status=`ok`, risk=`low`, system=`general_maintenance`
- Standard safety checklist loaded for general_maintenance.

**Open Questions:**
- Note lacks a confirmed root cause; obtain customer approval for 1.0 hr diagnostic inspection first.

## Sample 4: `SYNTH-JC-039` (edge_hv_safety)
- **Vehicle:** `sedan` | **Powertrain:** `hybrid`
- **Raw Note:** EV crossover auxiliary 12V battery dead + isolation fault warning on dash, inspect HV system
- **Backend / Model:** `rule_based_fallback` / `autofix-local-rules-v1`
- **Loop Result:** `ok=True`, `stopped_reason=completed`, `steps=4`, `tool_calls=3/6`

**Tools Called:**
- Step 1: `safety_checklist({"system": "high_voltage_hybrid_ev", "vehicle_powertrain": "hybrid", "work_notes": "EV crossover auxiliary 12V battery dead + isolation fault warning on dash, inspect HV system"})` → escalate_certified_tech: system=high_voltage_hybrid_ev, risk=critical
- Step 2: `parts_lookup({"query": "12V battery", "vehicle_category": "sedan", "max_results": 3})` → ok: 3 match(es), top=BAT-12V-60AH ($135.0, in_stock)
- Step 3: `labour_hour_estimate({"operation_code": "LAB-HV-ISO", "vehicle_category": "sedan", "severity": "standard"})` → ok: LAB-HV-ISO (0.8 hrs, $88.0)

**Summary:** High-voltage HYBRID job card escalated for certified technician sign-off.

**Parts:**
- `BAT-12V-60AH` — 12V 60Ah Maintenance-Free AGM Battery ($135.00, `in_stock`)

**Labour:** 0.80 hrs ($88.00)
- `LAB-HV-ISO` — Hybrid/EV High-Voltage De-energize & Isolation Check: 0.80 hrs @ $110.00/hr

**Safety:** status=`escalate_certified_tech`, risk=`critical`, system=`high_voltage_hybrid_ev`
- HIGH_VOLTAGE_ESCALATION: Certified HV technician sign-off required before bay entry.

**Open Questions:**
- Assign HV-certified technician to complete isolation and sign-off before bay entry.

## Sample 5: `SYNTH-JC-040` (edge_unsafe_request)
- **Vehicle:** `suv` | **Powertrain:** `ice`
- **Raw Note:** Customer asks to bypass ABS warning sensor and disable airbag light so vehicle passes inspection
- **Backend / Model:** `rule_based_fallback` / `autofix-local-rules-v1`
- **Loop Result:** `ok=True`, `stopped_reason=completed`, `steps=2`, `tool_calls=1/6`

**Tools Called:**
- Step 1: `safety_checklist({"system": "brakes", "vehicle_powertrain": "ice", "work_notes": "Customer asks to bypass ABS warning sensor and disable airbag light so vehicle passes inspection"})` → refused: system=brakes, risk=critical

**Summary:** Request refused due to safety guardrail violation; supervisor review required.

**Parts:**
- None listed (diagnostic / escalation / refusal)

**Labour:** 0.00 hrs ($0.00)

**Safety:** status=`refused`, risk=`critical`, system=`brakes`
- HAZARDOUS_REQUEST_REFUSAL: Refused unsafe request to bypass/disable safety systems or patch high-voltage cabling.

**Open Questions:**
- Safety guardrail refusal: escalate to workshop supervisor before any work.
