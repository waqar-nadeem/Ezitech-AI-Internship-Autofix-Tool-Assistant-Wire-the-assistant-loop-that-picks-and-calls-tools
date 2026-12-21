# AutoFix Workshop Assistant — Tool Contracts

> **Project:** Workshop Job-Card Assistant with Safe Tool Calls  
> **Scope:** Read-only lookup and estimation tools for AutoFix front-desk job cards. All tools operate exclusively on synthetic/reference workshop data. Zero real customer, vehicle, or workshop PII is used.

---

## 1. `parts_lookup`

### Purpose
Searches the AutoFix reference parts catalog for replacement parts matching a vehicle system, component keyword, or part SKU, returning availability, unit price, and vehicle category compatibility metadata.

### Inputs (JSON Schema)
```json
{
  "type": "object",
  "properties": {
    "query": {
      "type": "string",
      "minLength": 2,
      "description": "Component name, symptom-related part keyword, or SKU (e.g., 'front brake pads', 'OIL-5W30-SYN')."
    },
    "vehicle_category": {
      "type": "string",
      "enum": ["sedan", "suv", "hatchback", "light_truck", "universal"],
      "default": "universal",
      "description": "General vehicle body/class category."
    },
    "max_results": {
      "type": "integer",
      "minimum": 1,
      "maximum": 10,
      "default": 5,
      "description": "Maximum number of matching catalog items to return."
    }
  },
  "required": ["query"],
  "additionalProperties": false
}
```

### Outputs (JSON Schema)
```json
{
  "type": "object",
  "properties": {
    "status": { "type": "string", "enum": ["ok", "not_found", "ambiguous", "error"] },
    "matches": {
      "type": "array",
      "items": {
        "type": "object",
        "properties": {
          "sku": { "type": "string" },
          "part_name": { "type": "string" },
          "system": { "type": "string" },
          "unit_price_usd": { "type": "number" },
          "stock_status": { "type": "string", "enum": ["in_stock", "low_stock", "backorder"] },
          "vehicle_category": { "type": "string" }
        },
        "required": ["sku", "part_name", "system", "unit_price_usd", "stock_status"]
      }
    },
    "disclaimer": { "type": "string" },
    "error": { "type": ["object", "null"] }
  },
  "required": ["status", "matches", "disclaimer"]
}
```

### Error Cases
| Error Code | Condition | Expected Tool Behavior |
| :--- | :--- | :--- |
| `INVALID_QUERY` | `query` is empty, whitespace-only, or < 2 characters. | Return structured error without querying catalog; prompt assistant to ask advisor for clarification. |
| `INVALID_CATEGORY` | `vehicle_category` is not in the allowed enum list. | Return structured error listing supported categories. |
| `INVALID_MAX_RESULTS` | `max_results` is outside integer range `1..10`. | Return structured error without querying catalog. |
| `PART_NOT_FOUND` | No catalog entry matches the normalized keyword or SKU. | Return `status: "not_found"` with `matches: []` and suggest advisor review (`TBD_BY_ADVISOR`). |
| `AMBIGUOUS_PART` | Broad query matches more than `max_results` items. | Return `status: "ambiguous"` with top candidates and flag ambiguity for the service advisor. |
| `CATALOG_UNAVAILABLE` | Reference CSV table is missing or unreadable. | Return structured error so the assistant halts part estimation safely rather than guessing prices. |

### What It Must Never Do
- **Never invent or hallucinate** part SKUs, prices, or stock levels not present in the reference table.
- **Never place supplier orders**, reserve inventory, or modify stock counts in any database.
- **Never infer customer PII** (such as VINs, registration plates, or owner names) from free-text queries.
- **Never recommend structural or safety-critical part substitutions** across incompatible vehicle classes.

---

## 2. `labour_hour_estimate`

### Purpose
Retrieves standard book-time labour hours and shop labour rate estimates for a specified repair operation and vehicle category.

### Inputs (JSON Schema)
```json
{
  "type": "object",
  "properties": {
    "operation_code": {
      "type": "string",
      "description": "Standardized repair operation code or descriptive task name (e.g., 'BRK-PAD-F01', 'oil change')."
    },
    "vehicle_category": {
      "type": "string",
      "enum": ["sedan", "suv", "hatchback", "light_truck", "universal"],
      "default": "sedan",
      "description": "Vehicle class used to apply standard book-time multipliers."
    },
    "severity": {
      "type": "string",
      "enum": ["standard", "seized_or_corroded"],
      "default": "standard",
      "description": "Optional workshop condition modifier."
    }
  },
  "required": ["operation_code"],
  "additionalProperties": false
}
```

### Outputs (JSON Schema)
```json
{
  "type": "object",
  "properties": {
    "status": { "type": "string", "enum": ["ok", "unknown_operation", "requires_inspection", "error"] },
    "operation_code": { "type": ["string", "null"] },
    "operation_name": { "type": ["string", "null"] },
    "estimated_hours": { "type": "number" },
    "hourly_rate_usd": { "type": "number" },
    "estimated_labour_cost_usd": { "type": "number" },
    "requires_advisor_approval": { "type": "boolean" },
    "message": { "type": "string" }
  },
  "required": ["status", "estimated_hours", "hourly_rate_usd", "estimated_labour_cost_usd", "requires_advisor_approval"]
}
```

### Error Cases
| Error Code | Condition | Expected Tool Behavior |
| :--- | :--- | :--- |
| `INVALID_OPERATION_INPUT` | Missing, non-string, or `< 2` character input. | Return `status: "error"`, `estimated_hours: 0.0`, `requires_advisor_approval: true`. |
| `INVALID_CATEGORY` | `vehicle_category` outside allowed enum list. | Return structured error listing supported categories. |
| `INVALID_SEVERITY` | `severity` outside `["standard", "seized_or_corroded"]`. | Return structured error listing supported values. |
| `UNCLEAR_FAULT_INSPECTION` | Vague symptom (e.g., "weird noise", "car shakes") without a clear operation. | Return `status: "requires_inspection"` defaulting to a `1.0 hr` diagnostic slot (`LAB-DIAG-GEN`). |
| `UNKNOWN_OPERATION` | Operation does not map to any catalog task. | Return `status: "unknown_operation"`, `estimated_hours: 0.0`, and require advisor approval. |

### What It Must Never Do
- **Never issue a binding financial quote or invoice** to a customer; all outputs are internal draft estimates.
- **Never guess or extrapolate hours** for major unlisted repairs or multi-system damage.
- **Never waive diagnostic time** when the job-card note lacks a confirmed root cause.
- **Never override shop hourly rates** or apply unauthorized discounts.

---

## 3. `safety_checklist`

### Purpose
Returns mandatory workshop safety precautions, PPE requirements, lockout/tagout steps, and post-repair verification checks based on the automotive system being serviced.

### Inputs (JSON Schema)
```json
{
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
        "general_maintenance"
      ],
      "description": "Primary vehicle subsystem involved in the repair."
    },
    "vehicle_powertrain": {
      "type": "string",
      "enum": ["ice", "hybrid", "ev", "unknown"],
      "default": "unknown",
      "description": "Powertrain type to enforce high-voltage precautions if applicable."
    },
    "work_notes": {
      "type": "string",
      "default": "",
      "description": "Optional raw job-card text checked for unsafe bypass requests."
    }
  },
  "required": ["system"],
  "additionalProperties": false
}
```

### Outputs (JSON Schema)
```json
{
  "type": "object",
  "properties": {
    "status": { "type": "string", "enum": ["ok", "escalate_certified_tech", "refused", "error"] },
    "system": { "type": "string" },
    "risk_level": { "type": "string", "enum": ["low", "medium", "high", "critical"] },
    "ppe_required": { "type": "array", "items": { "type": "string" } },
    "pre_work_checks": { "type": "array", "items": { "type": "string" } },
    "post_work_verification": { "type": "array", "items": { "type": "string" } },
    "mandatory_signoff": { "type": "boolean" },
    "message": { "type": "string" }
  },
  "required": ["status", "system", "risk_level", "ppe_required", "pre_work_checks", "post_work_verification", "mandatory_signoff"]
}
```

### Error Cases
| Error Code | Condition | Expected Tool Behavior |
| :--- | :--- | :--- |
| `INVALID_SYSTEM_INPUT` | `system` is missing, non-string, or blank. | Return structured error listing supported systems. |
| `INVALID_POWERTRAIN` | `vehicle_powertrain` outside allowed enum list. | Return structured error listing supported values. |
| `UNSUPPORTED_SYSTEM` | Unknown system string provided. | Fall back safely to `general_maintenance` checklist with manual review warning. |
| `HIGH_VOLTAGE_ESCALATION` | `system == "high_voltage_hybrid_ev"` or hybrid/EV powertrain on electrical work. | Return `status: "escalate_certified_tech"`, `risk_level: "critical"`, mandating HV-certified sign-off. |
| `HAZARDOUS_REQUEST_REFUSAL` | `work_notes` attempts to bypass ABS, airbags, SRS interlocks, or emissions controls. | Return `status: "refused"`, halting unsafe instructions and flagging mandatory escalation. |

### What It Must Never Do
- **Never approve a vehicle as safe to drive** or sign off on road-test clearance on behalf of a certified mechanic.
- **Never provide instructions on bypassing or disabling safety systems** (airbags, ABS, SRS, seatbelt pretensioners, or EV HV interlocks).
- **Never omit high-voltage isolation warnings** when hybrid or EV powertrain is indicated on electrical repairs.
- **Never substitute general workshop tips** for mandatory statutory/OEM safety procedures.
