import asyncio
import json
import os
from flask import Flask, request, jsonify, render_template
import anthropic
from dotenv import load_dotenv

load_dotenv()

app = Flask(__name__)

# ─── CONFIG ──────────────────────────────────────────────────────────────────
API_KEY  = os.getenv("TOKENROUTER_API_KEY")
BASE_URL = os.getenv("TOKENROUTER_BASE_URL", "https://api.tokenrouter.com")
MODEL    = "claude-sonnet-4-6"

# ─── DEMO FACILITY DATA ──────────────────────────────────────────────────────
DEMO_FACILITY = {
    "name": "Meridian Corporate Center",
    "type": "Office Building",
    "sqft": 52000,
    "year_built": 2003,
    "location": "Charlotte, NC",
    "occupancy_hours": "6am–10pm weekdays, 8am–6pm weekends",
    "employees": 210,
    "electricity_kwh": 1456000,
    "electricity_rate": 0.112,
    "electricity_demand_kw": 380,
    "natural_gas": None,
    "steam": None,
    "propane": None,
    "systems": {
        "lighting": "T8 fluorescent throughout, no occupancy sensors, 2003 vintage",
        "hvac": "4 rooftop package units (RTU), 15–20 years old, no BAS/BMS, pneumatic controls",
        "compressed_air": "75 HP reciprocating compressor running 16 hrs/day, estimated 25% leak rate",
        "motors": "Mix of standard efficiency motors on AHUs and pumps, no VSDs on HVAC fans",
        "envelope": "Single-pane windows on south/west face, aging roof insulation, no window film"
    }
}

# ─── SYSTEM PROMPT HELPERS ───────────────────────────────────────────────────
def ecm_screener_prompt(facility: dict, mode: str) -> str:
    has_gas    = facility.get("natural_gas") is not None
    has_steam  = facility.get("steam") is not None
    has_ca     = "compressed_air" in (facility.get("systems") or {})

    return f"""You are an expert Energy Conservation Measure (ECM) Screener for a commercial energy audit tool called VoltIQ.

FACILITY DATA:
{json.dumps(facility, indent=2)}

CRITICAL RULE: Only recommend ECMs that are DIRECTLY SUPPORTED by the input data provided.
- No natural gas data provided → do NOT recommend boiler ECMs, gas heating upgrades, or steam trap surveys
- No compressed air data → do NOT recommend compressed air ECMs
- Apply this rule to every system

Data availability:
- Electricity: YES
- Natural gas: {"YES" if has_gas else "NO — exclude all gas/boiler ECMs"}
- Steam: {"YES" if has_steam else "NO — exclude steam ECMs"}
- Compressed air system data: {"YES" if has_ca else "NO — exclude if not in systems dict"}

MODE: {mode.upper()}
{"In DEMO mode: use conservative assumptions from industry benchmarks. Do not ask follow-up questions." if mode=="demo" else "In REAL mode: you may flag where more data would sharpen the estimate, but still provide a calculation."}

Your job: Screen and identify ALL applicable ECMs from this list, based only on available data:
1. LED Lighting Retrofit
2. Occupancy Sensor Installation
3. HVAC Equipment Replacement (RTU)
4. Building Automation System (BAS) Installation
5. Compressed Air Leak Detection & Repair
6. Variable Speed Drives (VSDs) on HVAC Fans/Pumps
7. Window Film / Solar Control
8. Roof Insulation Upgrade
9. Power Factor Correction
10. Energy Management System (EMS)

For each applicable ECM, return a JSON array. Each ECM object must have exactly these fields:
{{
  "ecm_id": "ECM-001",
  "name": "LED Lighting Retrofit",
  "system": "Lighting",
  "description": "Replace T8 fluorescent lamps and ballasts with LED fixtures throughout the facility",
  "formula": "Savings = (Watts_old - Watts_new) × Operating_hours / 1000",
  "annual_kwh_savings": 145000,
  "annual_dollar_savings": 16240,
  "implementation_cost_low": 85000,
  "implementation_cost_high": 110000,
  "payback_years": 5.8,
  "utility_rebates": "Duke Energy NC offers $0.08–$0.12/kWh saved for lighting retrofits",
  "difficulty": "Medium",
  "evidence": "Facility has 2003 T8 fluorescent lighting with no occupancy controls"
}}

Return ONLY a valid JSON array. No markdown, no explanation, no preamble. Just the JSON array."""


def benchmarker_prompt(facility: dict) -> str:
    return f"""You are a DOE/ASHRAE Energy Benchmarking expert for the VoltIQ energy audit platform.

FACILITY DATA:
{json.dumps(facility, indent=2)}

Your job: Benchmark this facility against DOE Commercial Buildings Energy Consumption Survey (CBECS) and ASHRAE Standard 100 targets.

Calculate and return a JSON object with exactly these fields:
{{
  "eui_actual": 33.8,
  "eui_unit": "kBtu/sqft/yr",
  "eui_cbecs_median": 22.5,
  "eui_ashrae_target": 18.0,
  "eui_percentile": "Top 35% energy user (worse than median)",
  "energy_star_estimated_score": 42,
  "electricity_intensity_kwh_sqft": 28.0,
  "cbecs_electricity_median_kwh_sqft": 18.5,
  "excess_consumption_kwh": 494000,
  "excess_consumption_pct": 34,
  "benchmark_summary": "This facility uses 34% more energy per square foot than the CBECS median for office buildings. Significant improvement potential exists in HVAC and lighting systems.",
  "doe_category": "Office",
  "ashrae_standard": "ASHRAE 100-2018",
  "comparable_buildings": "Similar-vintage office buildings in the Southeast average 26 kBtu/sqft/yr"
}}

Use kBtu/sqft/yr for EUI. Convert kWh: 1 kWh = 3.412 kBtu.
Return ONLY valid JSON. No markdown, no explanation."""


def utility_analyst_prompt(facility: dict) -> str:
    return f"""You are a Utility Rate & Incentive Analyst for the VoltIQ energy audit platform.

FACILITY DATA:
{json.dumps(facility, indent=2)}

Your job: Analyze utility costs, demand charges, and available rebate programs.

Return a JSON object with exactly these fields:
{{
  "annual_energy_cost": 163072,
  "cost_per_sqft": 3.14,
  "demand_charge_estimate_annual": 28000,
  "demand_charge_pct_of_bill": 17.2,
  "peak_demand_kw": 380,
  "utility_name": "Duke Energy Carolinas",
  "rate_schedule": "General Service Time-of-Use (GS-TOU)",
  "available_rebates": [
    {{
      "program": "Duke Energy Smart $aver Business",
      "type": "Lighting",
      "incentive": "$0.08–0.12 per kWh saved",
      "estimated_value": 11600,
      "deadline": "Rolling — apply before project start"
    }},
    {{
      "program": "Duke Energy Smart $aver Business",
      "type": "HVAC/Controls",
      "incentive": "$50–150 per kW demand reduced",
      "estimated_value": 19000,
      "deadline": "Rolling — apply before project start"
    }},
    {{
      "program": "NC Utilities Commission Demand Response",
      "type": "Demand Response",
      "incentive": "$6–10/kW-month for curtailable load",
      "estimated_value": 27360,
      "deadline": "Enrollment open Q1/Q3"
    }}
  ],
  "total_rebate_potential": 57960,
  "net_cost_after_rebates_note": "Rebates can reduce project payback by 1–2 years on average",
  "carbon_footprint_mtco2": 587,
  "carbon_intensity_lbs_kwh": 0.728,
  "utility_analysis_notes": "Demand charges represent 17% of total bill — VSDs and BAS with demand control ventilation would reduce peak demand and provide significant bill savings beyond energy savings alone."
}}

Return ONLY valid JSON. No markdown, no explanation."""


# ─── ASYNC SUB-AGENTS ────────────────────────────────────────────────────────
async def run_agent(client: anthropic.Anthropic, system_prompt: str, label: str) -> dict:
    def _call():
        msg = client.messages.create(
            model=MODEL,
            max_tokens=8192,
            messages=[{"role": "user", "content": system_prompt}]
        )
        raw = msg.content[0].text.strip()
        if raw.startswith("```"):
            raw = raw.split("```")[1]
            if raw.startswith("json"):
                raw = raw[4:]
        return json.loads(raw)

    try:
        result = await asyncio.to_thread(_call)
        return {"agent": label, "status": "ok", "data": result}
    except Exception as e:
        print(f"AGENT ERROR [{label}]: {e}")
        return {"agent": label, "status": "error", "error": str(e), "data": None}


async def orchestrate(facility: dict, mode: str) -> dict:
    client = anthropic.Anthropic(
        api_key=API_KEY,
        base_url=BASE_URL
    )

    ecm_prompt     = ecm_screener_prompt(facility, mode)
    bench_prompt   = benchmarker_prompt(facility)
    utility_prompt = utility_analyst_prompt(facility)

    results = await asyncio.gather(
        run_agent(client, ecm_prompt,     "ECM Screener"),
        run_agent(client, bench_prompt,   "DOE/ASHRAE Benchmarker"),
        run_agent(client, utility_prompt, "Utility Analyst"),
        return_exceptions=False
    )

    ecm_result, bench_result, utility_result = results

    ecms = ecm_result.get("data") or []
    if isinstance(ecms, list):
        ecms.sort(key=lambda x: x.get("payback_years", 99))

    return {
        "facility": facility,
        "mode": mode,
        "ecms": ecms,
        "benchmark": bench_result.get("data") or {},
        "utility": utility_result.get("data") or {},
        "agent_statuses": {
            "ecm_screener":    ecm_result.get("status"),
            "benchmarker":     bench_result.get("status"),
            "utility_analyst": utility_result.get("status"),
        }
    }


# ─── FLASK ROUTES ─────────────────────────────────────────────────────────────
@app.route("/")
def index():
    return render_template("index.html")


@app.route("/audit", methods=["POST"])
def audit():
    body = request.get_json()
    mode = body.get("mode", "demo")

    if mode == "demo":
        facility = DEMO_FACILITY
    else:
        facility = {
            "name":               body.get("facility_name", "My Facility"),
            "type":               body.get("facility_type", "Office"),
            "sqft":               float(body.get("sqft", 0)),
            "year_built":         int(body.get("year_built", 2000)),
            "location":           body.get("location", ""),
            "occupancy_hours":    body.get("occupancy_hours", ""),
            "employees":          int(body.get("employees", 0)),
            "electricity_kwh":    float(body.get("electricity_kwh", 0)) if body.get("electricity_kwh") else None,
            "electricity_rate":   float(body.get("electricity_rate", 0.11)) if body.get("electricity_rate") else None,
            "electricity_demand_kw": float(body.get("electricity_demand_kw", 0)) if body.get("electricity_demand_kw") else None,
            "natural_gas":        float(body.get("natural_gas_therms", 0)) if body.get("natural_gas_therms") else None,
            "steam":              body.get("steam_mlbs") or None,
            "propane":            body.get("propane_gallons") or None,
            "systems": {
                "lighting":       body.get("lighting_desc", ""),
                "hvac":           body.get("hvac_desc", ""),
                "compressed_air": body.get("ca_desc", "") if body.get("ca_desc") else None,
                "motors":         body.get("motors_desc", ""),
                "envelope":       body.get("envelope_desc", ""),
            }
        }
        facility["systems"] = {k: v for k, v in facility["systems"].items() if v}

    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    try:
        result = loop.run_until_complete(orchestrate(facility, mode))
    finally:
        loop.close()

    return jsonify(result)


if __name__ == "__main__":
    app.run(debug=True, port=5000)
