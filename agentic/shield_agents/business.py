"""Business case for the agentic version: sizing, run cost and payback under stress.

Every input is an assumption, labelled and editable (the Excel sheet "Sizing & cost" uses live formulas on the same
inputs). Value and build figures come from the submitted business case (vshield/impact.py); this module adds what the
agentic production version costs to build on top and to run on GKE, and shows the payback is robust to both.
"""
from __future__ import annotations

import math

from vshield import impact

# ---- Value (from the submitted business case) ----------------------------------------------------------------------
TRANSFERS_PER_YEAR = impact.BRIEF["transfers_per_year"]          # 3.65M transferred calls a year (the brief)
SECONDS_SAVED = impact.BRIEF["seconds_saved"]                     # 75 s (the brief's 60-90 s)
HOURLY_COST = impact.BRIEF["hourly_cost"]                         # $30/hour
BASE_BUILD = impact.build_cost()[2]                               # $55,000 (580 internal hours)
SUBMITTED_RUN_COST = impact.RUN_COST_PER_YEAR                     # $2,000/year: the team's estimate for model hosting

# ---- Agentic increment (build): work packages on top of the base build, internal hours at the sprint rate card ---
AGENTIC_PACKAGES = [   # (work package, developer/IT hours, business/SME hours)
    ("LangGraph agent service, tools and shared call state on GKE", 80, 0),
    ("LLM layer: prompts, guardrails, validation, evaluation set", 60, 10),
    ("Human approval in the agent desktop (owner push, holds, fraud transfer)", 40, 20),
    ("Learning loop: outcome labels, calibration, red team, champion/challenger", 80, 20),
    ("Observability and audit: LangSmith / OpenTelemetry, decision log", 30, 0),
]


def agentic_build() -> tuple[int, int, float]:
    dev = sum(p[1] for p in AGENTIC_PACKAGES)
    biz = sum(p[2] for p in AGENTIC_PACKAGES)
    return dev, biz, dev * impact.RATE_CARD["developer"] + biz * impact.RATE_CARD["business"]


TOTAL_BUILD = BASE_BUILD + agentic_build()[2]

# ---- Sizing assumptions (replace with Looker and contact-centre data) ---------------------------------------------
SIZING = {
    "calls_per_day": 50_000,          # care calls reaching an agent (assumption)
    "busy_hour_share": 0.12,          # share of the day's calls in the busiest hour
    "handle_minutes": 8.0,            # average handle time
    "asr_streams_per_gpu": 100,       # concurrent streaming-ASR sessions per NVIDIA L4 (conservative; load-test)
    "windows_per_call_minute": 6,     # 4 s voice windows scored per call per minute
    "gpu_ms_per_window": 20,          # both voice models, one window, batched on L4 (load-test)
    "gpu_target_utilisation": 0.5,
    "headroom": 1.25,                 # spare capacity for failover and peaks
    "gpu_node_per_hour": 0.85,        # g2-standard-8 (1x L4), on-demand list price, approx.; check the GCP calculator
    "calls_per_cpu_node": 100,        # concurrent calls per n2-standard-8 for media gateway + agents
    "cpu_node_per_hour": 0.39,        # n2-standard-8 on-demand, approx.
    "managed_services_per_month": 4_000,   # Memorystore, AlloyDB, Pub/Sub, BigQuery, logging (assumption)
    "llm_share_of_calls": 0.30,       # calls that need an LLM hint or summary (step-up, escalated, transferred)
    "llm_calls_per_call": 2,
    "llm_tokens_in": 3_000,
    "llm_tokens_out": 300,
    "llm_price_in_per_m": 1.00,       # placeholder: set to the approved model's price
    "llm_price_out_per_m": 5.00,
}
PILOT = {**SIZING, "calls_per_day": 2_000, "managed_services_per_month": 1_000}   # one high-risk queue


def run_cost(s: dict = SIZING) -> dict:
    """GPU, CPU, managed services and LLM cost per year for the given assumptions."""
    concurrent = s["calls_per_day"] * s["busy_hour_share"] * s["handle_minutes"] / 60
    asr_gpus = concurrent / s["asr_streams_per_gpu"]
    model_gpus = concurrent * s["windows_per_call_minute"] / 60 * s["gpu_ms_per_window"] / 1000 \
        / s["gpu_target_utilisation"]
    gpus = max(2, math.ceil((asr_gpus + model_gpus) * s["headroom"]))           # at least 2 for availability
    cpu_nodes = max(2, math.ceil(concurrent / s["calls_per_cpu_node"] * s["headroom"]))
    hours = 24 * 365
    llm_per_call = (s["llm_tokens_in"] * s["llm_price_in_per_m"] + s["llm_tokens_out"] * s["llm_price_out_per_m"]) / 1e6
    out = {
        "peak_concurrent_calls": round(concurrent),
        "gpus": gpus, "cpu_nodes": cpu_nodes,
        "gpu": gpus * s["gpu_node_per_hour"] * hours,
        "cpu": cpu_nodes * s["cpu_node_per_hour"] * hours,
        "managed": s["managed_services_per_month"] * 12,
        "llm": s["calls_per_day"] * 365 * s["llm_share_of_calls"] * s["llm_calls_per_call"] * llm_per_call,
    }
    out["total"] = out["gpu"] + out["cpu"] + out["managed"] + out["llm"]
    return out


def savings(share_verified: float = 1.0) -> float:
    return impact.transfer_savings(TRANSFERS_PER_YEAR, SECONDS_SAVED, share_verified, HOURLY_COST)[1]


def payback_days(build: float, savings_per_year: float, run_per_year: float) -> float:
    net = (savings_per_year - run_per_year) / 365
    return build / net if net > 0 else float("inf")


def stress_table() -> list[dict]:
    """Payback (days) for the full agentic build, at several shares of verified transfers and run costs."""
    runs = {"Submitted estimate ($2k/yr)": SUBMITTED_RUN_COST, "Pilot scale": run_cost(PILOT)["total"],
            "Full production scale": run_cost()["total"], "Full scale x2 (stress)": 2 * run_cost()["total"]}
    rows = []
    for share in (1.0, 0.7, 0.5, 0.3):
        row = {"share_verified": share, "savings": savings(share)}
        for name, rc in runs.items():
            row[name] = payback_days(TOTAL_BUILD, savings(share), rc)
        rows.append(row)
    return rows


def headline() -> dict:
    full, pilot = run_cost(), run_cost(PILOT)
    return {
        "savings_full": savings(1.0), "savings_half": savings(0.5),
        "base_build": BASE_BUILD, "agentic_build": agentic_build()[2], "total_build": TOTAL_BUILD,
        "run_full": full["total"], "run_pilot": pilot["total"], "submitted_run": SUBMITTED_RUN_COST,
        "payback_full_scale_all_verified": payback_days(TOTAL_BUILD, savings(1.0), full["total"]),
        "payback_full_scale_half_verified": payback_days(TOTAL_BUILD, savings(0.5), full["total"]),
        "payback_stress_x2_30pct": payback_days(TOTAL_BUILD, savings(0.3), 2 * full["total"]),
    }


if __name__ == "__main__":
    import json
    print(json.dumps({"full": run_cost(), "pilot": run_cost(PILOT), "headline": headline()}, indent=2))
    for r in stress_table():
        print(r)
