"""
Orchestrates the automated ETL and recession forecasting pipeline for Germany.

Designed to run locally or every Friday via GitHub Actions:
  python3 pipeline/run_pipeline.py

Writes:
  - docs/data/dashboard_data.json  (full 50-year series + forecast + scorecard)
  - docs/data/latest_summary.json  (lightweight KPI snapshot)
"""

from __future__ import annotations

import datetime as dt
import json
import os
import sys
from pathlib import Path
from typing import Any, Dict

# Ensure repo root is importable when invoked as a script
REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

from pipeline.fetch_data import START_MONTH, fetch_all_raw_series
from pipeline.model import (
    build_monthly_grid,
    compute_diff_n,
    compute_real_m1_yoy,
    compute_sahm_rule,
    compute_yield_spread,
    compute_yoy_pct,
    date_technical_recessions,
    evaluate_scorecard,
    iso_week_to_date,
    quarter_end_month,
    run_recession_forecast_model,
)

DATA_DIR = REPO_ROOT / "docs" / "data"
DASHBOARD_JSON = DATA_DIR / "dashboard_data.json"
SUMMARY_JSON = DATA_DIR / "latest_summary.json"


def _load_cached_raw() -> Dict[str, Dict[str, float]]:
    if not DASHBOARD_JSON.exists():
        return {}
    try:
        prev = json.loads(DASHBOARD_JSON.read_text(encoding="utf-8"))
        out: Dict[str, Dict[str, float]] = {}
        for sid, pairs in prev.get("series", {}).items():
            out[sid] = {p[0]: p[1] for p in pairs}
        return out
    except Exception:
        return {}


def _to_pairs(d: Dict[str, float]) -> list:
    return [[k, round(v, 3)] for k, v in sorted(d.items())]


def main() -> int:
    print("=== Germany Macroeconomic & Recession Forecasting Pipeline ===")
    now_utc = dt.datetime.now(dt.timezone.utc)
    cached_raw = _load_cached_raw()

    raw, meta_map, warnings = fetch_all_raw_series(cached_raw=cached_raw)

    # Derived series
    yield_spread = compute_yield_spread(raw.get("bund_10y", {}), raw.get("bund_2y", {}))
    real_m1_yoy = compute_real_m1_yoy(raw.get("m1_nominal_yoy", {}), raw.get("hicp_ea_yoy", {}))
    sahm_ilo = compute_sahm_rule(raw.get("unemployment_ilo", {}))
    sahm_ba = compute_sahm_rule(raw.get("unemployment_ba", {}))
    mfg_orders_yoy = compute_yoy_pct(raw.get("mfg_orders_total", {}))
    mfg_orders_foreign_yoy = compute_yoy_pct(raw.get("mfg_orders_foreign", {}))
    industrial_prod_yoy = compute_yoy_pct(raw.get("industrial_production", {}))
    building_permits_yoy = compute_yoy_pct(raw.get("building_permits", {}))
    vacancies_yoy = compute_yoy_pct(raw.get("vacancies", {}))
    oecd_cli_6m_chg = compute_diff_n(raw.get("oecd_cli", {}), 6)

    # Historical technical recessions from 50-year quarterly GDP
    gdp_qoq = raw.get("gdp_qoq", {})
    recession_episodes, monthly_rec = date_technical_recessions(gdp_qoq)

    # Determine end of monthly grid across key monthly indicators
    monthly_candidates = [
        max(s.keys())
        for s in (
            yield_spread,
            raw.get("esi", {}),
            raw.get("oecd_cli", {}),
            raw.get("unemployment_ba", {}),
            raw.get("ifo_climate", {}),
        )
        if s
    ]
    end_month = max(monthly_candidates) if monthly_candidates else now_utc.strftime("%Y-%m")
    monthly_grid = build_monthly_grid(START_MONTH, end_month)

    # Run 50-year 6-month-ahead recession forecasting model
    model_features = {
        "yield_spread_10y_2y": yield_spread,
        "oecd_cli": raw.get("oecd_cli", {}),
        "oecd_cli_6m_chg": oecd_cli_6m_chg,
        "esi": raw.get("esi", {}),
        "industrial_prod_yoy": industrial_prod_yoy,
        "mfg_orders_yoy": mfg_orders_yoy,
        "real_m1_yoy": real_m1_yoy,
        "sahm_ilo": sahm_ilo,
    }
    forecast = run_recession_forecast_model(
        months=monthly_grid,
        features_by_name=model_features,
        monthly_rec=monthly_rec,
        horizon_months=6,
    )

    # Combine all series for scorecard and frontend output
    all_series: Dict[str, Dict[str, float]] = {
        **raw,
        "yield_spread_10y_2y": yield_spread,
        "real_m1_yoy": real_m1_yoy,
        "sahm_ilo": sahm_ilo,
        "sahm_ba": sahm_ba,
        "mfg_orders_yoy": mfg_orders_yoy,
        "mfg_orders_foreign_yoy": mfg_orders_foreign_yoy,
        "industrial_prod_yoy": industrial_prod_yoy,
        "building_permits_yoy": building_permits_yoy,
        "vacancies_yoy": vacancies_yoy,
        "oecd_cli_6m_chg": oecd_cli_6m_chg,
        "recession_prob_6m": forecast["probability_series"],
    }

    scorecard, diffusion = evaluate_scorecard(all_series, meta_map)

    # Convert WAI weekly keys to ISO dates alongside raw week labels for charting
    wai_iso = {iso_week_to_date(k): v for k, v in raw.get("wai", {}).items()}
    gdp_monthly_anchor = {quarter_end_month(k): v for k, v in gdp_qoq.items()}
    bls_monthly_anchor = {quarter_end_month(k): v for k, v in raw.get("bls_credit_standards", {}).items()}

    # Package full dashboard payload
    payload: Dict[str, Any] = {
        "metadata": {
            "generated_at_utc": now_utc.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "generated_date": now_utc.strftime("%Y-%m-%d"),
            "history_start": START_MONTH,
            "history_end": end_month,
            "horizon_years": int(end_month[:4]) - int(START_MONTH[:4]),
            "schedule": "Automated weekly refresh every Friday at 17:00 UTC (GitHub Actions)",
            "warnings": warnings,
            "sources": meta_map,
        },
        "recessions": recession_episodes,
        "forecast": {
            k: v for k, v in forecast.items() if k != "probability_series"
        },
        "diffusion": diffusion,
        "scorecard": scorecard,
        "series": {
            # Benchmark
            "gdp_qoq": _to_pairs(gdp_qoq),
            "gdp_qoq_monthly_anchor": _to_pairs(gdp_monthly_anchor),
            # Forecast
            "recession_prob_6m": _to_pairs(forecast["probability_series"]),
            # Financial
            "bund_10y": _to_pairs(raw.get("bund_10y", {})),
            "bund_2y": _to_pairs(raw.get("bund_2y", {})),
            "yield_spread_10y_2y": _to_pairs(yield_spread),
            "bls_credit_standards": _to_pairs(raw.get("bls_credit_standards", {})),
            "bls_monthly_anchor": _to_pairs(bls_monthly_anchor),
            "m1_nominal_yoy": _to_pairs(raw.get("m1_nominal_yoy", {})),
            "hicp_ea_yoy": _to_pairs(raw.get("hicp_ea_yoy", {})),
            "hicp_de_yoy": _to_pairs(raw.get("hicp_de_yoy", {})),
            "real_m1_yoy": _to_pairs(real_m1_yoy),
            # Sentiment
            "esi": _to_pairs(raw.get("esi", {})),
            "industrial_confidence": _to_pairs(raw.get("industrial_confidence", {})),
            "consumer_confidence": _to_pairs(raw.get("consumer_confidence", {})),
            "ifo_climate": _to_pairs(raw.get("ifo_climate", {})),
            "ifo_situation": _to_pairs(raw.get("ifo_situation", {})),
            "ifo_expectations": _to_pairs(raw.get("ifo_expectations", {})),
            "ifo_traffic_light": _to_pairs(raw.get("ifo_traffic_light", {})),
            # Real Economy
            "mfg_orders_total": _to_pairs(raw.get("mfg_orders_total", {})),
            "mfg_orders_foreign": _to_pairs(raw.get("mfg_orders_foreign", {})),
            "mfg_orders_yoy": _to_pairs(mfg_orders_yoy),
            "mfg_orders_foreign_yoy": _to_pairs(mfg_orders_foreign_yoy),
            "industrial_production": _to_pairs(raw.get("industrial_production", {})),
            "industrial_prod_yoy": _to_pairs(industrial_prod_yoy),
            "building_permits": _to_pairs(raw.get("building_permits", {})),
            "building_permits_yoy": _to_pairs(building_permits_yoy),
            # Labor & Sahm Rule
            "unemployment_ilo": _to_pairs(raw.get("unemployment_ilo", {})),
            "unemployment_ba": _to_pairs(raw.get("unemployment_ba", {})),
            "sahm_ilo": _to_pairs(sahm_ilo),
            "sahm_ba": _to_pairs(sahm_ba),
            "employment_expectations": _to_pairs(raw.get("employment_expectations", {})),
            "labour_hoarding": _to_pairs(raw.get("labour_hoarding", {})),
            "kurzarbeit": _to_pairs(raw.get("kurzarbeit", {})),
            "vacancies": _to_pairs(raw.get("vacancies", {})),
            "vacancies_yoy": _to_pairs(vacancies_yoy),
            # Composite & Weekly
            "oecd_cli": _to_pairs(raw.get("oecd_cli", {})),
            "wai": _to_pairs(raw.get("wai", {})),
            "wai_iso": _to_pairs(wai_iso),
        },
    }

    DATA_DIR.mkdir(parents=True, exist_ok=True)
    DASHBOARD_JSON.write_text(json.dumps(payload, separators=(",", ":")), encoding="utf-8")

    summary = {
        "generated_at_utc": payload["metadata"]["generated_at_utc"],
        "history_range": [START_MONTH, end_month],
        "forecast_6m_probability_pct": forecast["latest_probability_pct"],
        "forecast_month": forecast["latest_month"],
        "model_diagnostics": forecast["diagnostics"],
        "diffusion": diffusion,
        "recession_episodes_count": len(recession_episodes),
        "warnings_count": len(warnings),
    }
    SUMMARY_JSON.write_text(json.dumps(summary, indent=2), encoding="utf-8")

    print("\n=== Pipeline Summary ===")
    print(json.dumps(summary, indent=2))
    print(f"Wrote {DASHBOARD_JSON} ({DASHBOARD_JSON.stat().st_size / 1024:.1f} KB)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
