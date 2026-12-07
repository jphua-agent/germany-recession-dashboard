# Germany Macroeconomic & Recession Forecasting Dashboard

An interactive 50-year (1976–present) German macroeconomic monitor and 6-month-ahead recession forecasting dashboard built with pure Python 3.12 (standard library only), Vanilla HTML/CSS/JavaScript, and Apache ECharts — automatically refreshed every Friday via GitHub Actions and published to GitHub Pages.

**Live Dashboard:** `https://jphua-agent.github.io/germany-recession-dashboard/`

---

## Features

- **50-Year Historical Coverage (1976–Present):** Interactive time-horizon switching (`5Y`, `10Y`, `25Y`, `50Y`), synchronized recession shading across all 12 dated German technical recessions (≥ 2 consecutive negative Real GDP quarters), and interactive zoom sliders.
- **6-Month-Ahead Recession Probability Forecast:** L2-regularized logistic regression (Newton-Raphson IRLS) trained on 50 years of leading indicators, complete with expanding-window out-of-sample ROC-AUC / Brier diagnostics and live per-factor log-odds attribution.
- **Germany Sahm Rule Indicator (ILO & BA Registered):** Computed in-pipeline using Claudia Sahm's formula (3-month moving average of seasonally adjusted unemployment minus the minimum 3-month average over the prior 12 months) for both Eurostat ILO (`une_rt_m`) and Bundesbank/BA Registered (`BBDL1`, ~1 month faster release), paired with *Kurzarbeit* (short-time work), Employment Expectations (EEI), and Labour Hoarding (LHI).
- **15-Indicator Core Scorecard & Diffusion Stress Index:** Filterable by economic pillar and stress state, displaying latest readings, prior/YoY deltas, 50-year percentiles, and domain trigger thresholds.
- **Zero API Keys & Zero External Python Dependencies:** Runs entirely on Python 3.12 standard library against official public statistical APIs and refreshes automatically every Friday at `17:00 UTC`.

---

## Free Public Data Sources

| Pillar | Indicator | Source & Dataset | Auth |
| :--- | :--- | :--- | :--- |
| **Financial & Monetary** | Bund 10Y & 2Y Yields (10Y−2Y Spread) | Deutsche Bundesbank SDMX (`BBSIS`) | None |
| **Financial & Monetary** | Bank Lending Survey (DE Enterprises) | ECB Data Portal SDMX (`BLS`) | None |
| **Financial & Monetary** | Eurozone Real M1 Growth (M1 − HICP) | ECB Data Portal (`BSI`) & Eurostat (`prc_hicp_minr`) | None |
| **Sentiment** | Economic Sentiment (ESI), Industrial & Consumer Confidence | Eurostat / DG ECFIN (`ei_bssi_m_r2`) | None |
| **Sentiment** | ifo Business Climate, Expectations & Traffic Light | ifo Institute (open monthly `.xlsx`) | None |
| **Real Economy** | Manufacturing New Orders (Total & Foreign, Real SA) | Deutsche Bundesbank / Destatis (`BBDE1`) | None |
| **Real Economy** | Industrial Production & Residential Building Permits | Eurostat (`sts_inpr_m`, `sts_cobp_m`) | None |
| **Labor & Sahm Rule** | Germany Sahm Rule (ILO & BA Registered) | Eurostat (`une_rt_m`) & Bundesbank/BA (`BBDL1`) | None |
| **Labor & Sahm Rule** | Employment Expectations, Labour Hoarding, *Kurzarbeit*, Vacancies | Eurostat (`ei_bsee_m_r2`, `ei_bslh_m_r2`) & Bundesbank (`BBDL1`) | None |
| **Composite & Nowcast** | OECD Composite Leading Indicator (CLI — Germany) | OECD SDMX (`DSD_STES@DF_CLI`) | None |
| **Composite & Nowcast** | Bundesbank Weekly Activity Index (WAI) | Deutsche Bundesbank SDMX (`BBDE1`) | None |
| **Benchmark** | Germany Real GDP Quarterly Growth (QoQ %, 1976–present) | OECD SDMX (`DF_QNA_EXPENDITURE_GROWTH_OECD`) | None |

---

## Project Structure

```text
├── .github/workflows/update-dashboard.yml   # Automated Friday 17:00 UTC refresh & GitHub Pages deploy
├── pipeline/
│   ├── fetch_data.py                        # Pure-stdlib live fetchers with retry & cache fallback
│   ├── model.py                             # Sahm Rule, recession dating, L2 logistic forecast & scorecard
│   └── run_pipeline.py                      # Pipeline entrypoint
├── docs/                                    # GitHub Pages static site root
│   ├── index.html                           # Editorial dashboard layout
│   ├── styles.css                           # Vanilla CSS design system (Light & Dark themes)
│   ├── app.js                               # Apache ECharts interactive controller
│   └── data/
│       ├── dashboard_data.json              # Full 50-year dataset + forecast + metadata
│       └── latest_summary.json              # Lightweight KPI snapshot
└── requirements.txt                         # Pure Python 3.12 stdlib (zero pip dependencies)
```

---

## Local Usage

```bash
# 1. Refresh live 50-year data and recompute forecasts
python3 pipeline/run_pipeline.py

# 2. Preview locally
python3 -m http.server 8000 --directory docs
# Open http://localhost:8000
```

## Automated Weekly Updates & GitHub Pages

The GitHub Actions workflow [`.github/workflows/update-dashboard.yml`](.github/workflows/update-dashboard.yml) runs automatically **every Friday at 17:00 UTC** (and on manual `workflow_dispatch` or pushes to `main`):

1. Runs `python3 pipeline/run_pipeline.py` to pull fresh data from Bundesbank, ECB, Eurostat, OECD, and ifo.
2. Commits updated `docs/data/dashboard_data.json` and `docs/data/latest_summary.json` if values changed.
3. Deploys `docs/` directly to GitHub Pages.
