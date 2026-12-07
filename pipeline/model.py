"""
Macroeconomic transformations, Germany Sahm Rule computation, technical recession
dating, and 50-year 6-month-ahead recession forecasting model.

Uses Python 3.12 standard library only (zero external dependencies).
"""

from __future__ import annotations

import datetime as dt
import math
from typing import Any, Dict, List, Optional, Tuple


# ---------------------------------------------------------------------------
# Date utilities
# ---------------------------------------------------------------------------

def month_to_int(ym: str) -> int:
    y, m = ym.split("-")
    return int(y) * 12 + (int(m) - 1)


def int_to_month(idx: int) -> str:
    y, m0 = divmod(idx, 12)
    return f"{y:04d}-{m0 + 1:02d}"


def shift_month(ym: str, delta: int) -> str:
    return int_to_month(month_to_int(ym) + delta)


def quarter_to_months(yq: str) -> List[str]:
    y_str, q_str = yq.split("-Q")
    y = int(y_str)
    q = int(q_str)
    start_m = (q - 1) * 3 + 1
    return [f"{y:04d}-{m:02d}" for m in range(start_m, start_m + 3)]


def quarter_end_month(yq: str) -> str:
    return quarter_to_months(yq)[-1]


def iso_week_to_date(yw: str) -> str:
    """Convert YYYY-Www (e.g. 2026-W48) to ISO YYYY-MM-DD (Monday of that week)."""
    y_str, w_str = yw.split("-W")
    d = dt.date.fromisocalendar(int(y_str), int(w_str), 1)
    return d.isoformat()


def build_monthly_grid(start_ym: str, end_ym: str) -> List[str]:
    s, e = month_to_int(start_ym), month_to_int(end_ym)
    return [int_to_month(i) for i in range(s, e + 1)]


# ---------------------------------------------------------------------------
# Derived time-series calculations
# ---------------------------------------------------------------------------

def compute_yoy_pct(series: Dict[str, float]) -> Dict[str, float]:
    """Compute YoY percentage change for a monthly series."""
    out: Dict[str, float] = {}
    for ym, val in sorted(series.items()):
        prev = series.get(shift_month(ym, -12))
        if prev is not None and prev != 0:
            out[ym] = round(((val / prev) - 1.0) * 100.0, 2)
    return out


def compute_diff_n(series: Dict[str, float], lag: int) -> Dict[str, float]:
    """Compute level change over `lag` months."""
    out: Dict[str, float] = {}
    for ym, val in sorted(series.items()):
        prev = series.get(shift_month(ym, -lag))
        if prev is not None:
            out[ym] = round(val - prev, 3)
    return out


def compute_sahm_rule(unemp_rate: Dict[str, float]) -> Dict[str, float]:
    """
    Claudia Sahm Rule Recession Indicator:
        u3(t) = (u(t) + u(t-1) + u(t-2)) / 3
        Sahm(t) = u3(t) - min(u3(t-1), ..., u3(t-12))

    Returns percentage-point rise above the trailing 12-month minimum (prior
    12 months excluding current month, matching Claudia Sahm / FRED convention).
    """
    if not unemp_rate:
        return {}
    u3: Dict[str, float] = {}
    for ym in sorted(unemp_rate):
        v0 = unemp_rate.get(ym)
        v1 = unemp_rate.get(shift_month(ym, -1))
        v2 = unemp_rate.get(shift_month(ym, -2))
        if v0 is not None and v1 is not None and v2 is not None:
            u3[ym] = (v0 + v1 + v2) / 3.0

    sahm: Dict[str, float] = {}
    for ym, cur in sorted(u3.items()):
        prior_vals = [
            u3[shift_month(ym, -k)]
            for k in range(1, 13)
            if shift_month(ym, -k) in u3
        ]
        if len(prior_vals) == 12:
            sahm[ym] = round(cur - min(prior_vals), 3)
    return sahm


def compute_yield_spread(y10: Dict[str, float], y2: Dict[str, float]) -> Dict[str, float]:
    """German Bund 10Y minus 2Y yield spread in percentage points."""
    out: Dict[str, float] = {}
    for ym in sorted(set(y10) & set(y2)):
        out[ym] = round(y10[ym] - y2[ym], 3)
    return out


def compute_real_m1_yoy(m1_yoy: Dict[str, float], hicp_ea_yoy: Dict[str, float]) -> Dict[str, float]:
    """Eurozone Real M1 YoY % = Nominal M1 YoY % minus Euro Area HICP YoY %."""
    out: Dict[str, float] = {}
    for ym in sorted(set(m1_yoy) & set(hicp_ea_yoy)):
        out[ym] = round(m1_yoy[ym] - hicp_ea_yoy[ym], 2)
    return out


# ---------------------------------------------------------------------------
# Historical Technical Recession Dating (50 years, 1976–present)
# ---------------------------------------------------------------------------

def date_technical_recessions(gdp_qoq: Dict[str, float]) -> Tuple[List[Dict[str, Any]], Dict[str, int]]:
    """
    Identify German technical recessions from quarterly Real GDP QoQ %:
      - Standard definition: 2 or more consecutive quarters with QoQ < 0.0%.
    Returns:
      - List of recession period objects (start_month, end_month, start_quarter,
        end_quarter, trough_qoq, cum_pct, label)
      - Monthly binary indicator dict {YYYY-MM: 0 or 1}
    """
    quarters = sorted(gdp_qoq.keys())
    in_rec_q: Dict[str, int] = {q: 0 for q in quarters}
    episodes: List[Dict[str, Any]] = []

    i = 0
    while i < len(quarters):
        if gdp_qoq[quarters[i]] < 0.0:
            j = i
            while j < len(quarters) and gdp_qoq[quarters[j]] < 0.0:
                j += 1
            spell = quarters[i:j]
            if len(spell) >= 2:
                for q in spell:
                    in_rec_q[q] = 1
                start_q, end_q = spell[0], spell[-1]
                start_m = quarter_to_months(start_q)[0]
                end_m = quarter_to_months(end_q)[-1]
                vals = [gdp_qoq[q] for q in spell]
                cum = 1.0
                for v in vals:
                    cum *= (1.0 + v / 100.0)
                cum_pct = round((cum - 1.0) * 100.0, 2)
                episodes.append(
                    {
                        "start": start_m,
                        "end": end_m,
                        "start_quarter": start_q,
                        "end_quarter": end_q,
                        "quarters": len(spell),
                        "trough_qoq": round(min(vals), 2),
                        "cum_gdp_pct": cum_pct,
                        "label": _label_recession(start_q, end_q),
                    }
                )
            i = j
        else:
            i += 1

    monthly_rec: Dict[str, int] = {}
    for q in quarters:
        flag = in_rec_q[q]
        for ym in quarter_to_months(q):
            monthly_rec[ym] = flag

    return episodes, monthly_rec


def _label_recession(start_q: str, end_q: str) -> str:
    y = int(start_q[:4])
    if 1979 <= y <= 1983:
        return "Second Oil Shock & Volcker Tightening"
    if 1991 <= y <= 1994:
        return "Post-Reunification & ERM Downturn"
    if 2001 <= y <= 2004:
        return "Dot-Com & Structural Stagnation"
    if 2008 <= y <= 2009:
        return "Global Financial Crisis"
    if 2012 <= y <= 2013:
        return "Eurozone Sovereign Debt Crisis"
    if 2019 <= y <= 2020:
        return "COVID-19 Pandemic Shock"
    if 2022 <= y <= 2024:
        return "Energy Shock & Industrial Contraction"
    if y >= 2025:
        return "2025 Stagnation / Mild Technical Dip"
    return f"Technical Recession ({start_q}–{end_q})"


# ---------------------------------------------------------------------------
# Pure-Python L2-Regularized Logistic Regression (Newton-Raphson / IRLS)
# ---------------------------------------------------------------------------

def _sigmoid(z: float) -> float:
    if z >= 35.0:
        return 1.0 - 1e-15
    if z <= -35.0:
        return 1e-15
    return 1.0 / (1.0 + math.exp(-z))


def _solve_linear_system(A: List[List[float]], b: List[float]) -> List[float]:
    """Gaussian elimination with partial pivoting."""
    n = len(b)
    M = [row[:] + [b[i]] for i, row in enumerate(A)]
    for col in range(n):
        pivot = max(range(col, n), key=lambda r: abs(M[r][col]))
        M[col], M[pivot] = M[pivot], M[col]
        denom = M[col][col]
        if abs(denom) < 1e-12:
            denom = 1e-12
        for r in range(col + 1, n):
            factor = M[r][col] / denom
            for c in range(col, n + 1):
                M[r][c] -= factor * M[col][c]
    x = [0.0] * n
    for r in range(n - 1, -1, -1):
        s = M[r][n] - sum(M[r][c] * x[c] for c in range(r + 1, n))
        denom = M[r][r] if abs(M[r][r]) > 1e-12 else 1e-12
        x[r] = s / denom
    return x


def fit_logistic_l2(
    X: List[List[float]],
    y: List[int],
    l2_lambda: float = 4.0,
    max_iter: int = 30,
) -> List[float]:
    """
    Fit L2-regularized logistic regression with intercept in column 0.
    X rows must already include 1.0 in column 0; L2 penalty is NOT applied to intercept.
    """
    n = len(X)
    p = len(X[0])
    beta = [0.0] * p
    pos_rate = max(min(sum(y) / max(n, 1), 0.99), 0.01)
    beta[0] = math.log(pos_rate / (1.0 - pos_rate))

    for _ in range(max_iter):
        grad = [0.0] * p
        H = [[0.0] * p for _ in range(p)]
        for i in range(n):
            xi = X[i]
            z = sum(beta[j] * xi[j] for j in range(p))
            pi = _sigmoid(z)
            err = y[i] - pi
            w = max(pi * (1.0 - pi), 1e-6)
            for j in range(p):
                grad[j] += err * xi[j]
                xij = xi[j]
                for k in range(j, p):
                    H[j][k] += w * xij * xi[k]
        for j in range(p):
            for k in range(j):
                H[j][k] = H[k][j]
            if j > 0:
                grad[j] -= l2_lambda * beta[j]
                H[j][j] += l2_lambda

        step = _solve_linear_system(H, grad)
        max_step = max(abs(s) for s in step)
        for j in range(p):
            beta[j] += step[j]
        if max_step < 1e-6:
            break
    return beta


def compute_roc_auc(y_true: List[int], y_prob: List[float]) -> Optional[float]:
    """Exact ROC-AUC via Mann-Whitney U rank statistic."""
    pairs = sorted(zip(y_prob, y_true), key=lambda t: t[0])
    n_pos = sum(y_true)
    n_neg = len(y_true) - n_pos
    if n_pos == 0 or n_neg == 0:
        return None
    rank_sum = 0.0
    i = 0
    while i < len(pairs):
        j = i
        while j < len(pairs) and pairs[j][0] == pairs[i][0]:
            j += 1
        avg_rank = 0.5 * ((i + 1) + j)
        pos_in_tie = sum(pairs[k][1] for k in range(i, j))
        rank_sum += pos_in_tie * avg_rank
        i = j
    return round((rank_sum - n_pos * (n_pos + 1) / 2.0) / (n_pos * n_neg), 3)


def compute_brier(y_true: List[int], y_prob: List[float]) -> Optional[float]:
    if not y_true:
        return None
    return round(sum((p - y) ** 2 for y, p in zip(y_true, y_prob)) / len(y_true), 4)


def run_recession_forecast_model(
    months: List[str],
    features_by_name: Dict[str, Dict[str, float]],
    monthly_rec: Dict[str, int],
    horizon_months: int = 6,
) -> Dict[str, Any]:
    """
    Trains a 50-year 6-month-ahead German recession probability model using
    L2-regularized logistic regression over leading macro indicators.

    Target: y(t) = 1 if Germany experiences a technical recession quarter in any
    month t+1 .. t+horizon_months.

    Missing early-decade values (before a shorter indicator begins) are imputed
    at the standardized neutral mean (0.0); recent 1–3 month publication lags
    are carried forward transparently for real-time forecasting.
    """
    feature_specs = [
        ("yield_spread_10y_2y", "Bund 10Y–2Y Yield Spread"),
        ("oecd_cli", "OECD Composite Leading Indicator"),
        ("oecd_cli_6m_chg", "OECD CLI 6-Month Momentum"),
        ("esi", "Economic Sentiment Indicator (ESI)"),
        ("mfg_orders_yoy", "Manufacturing New Orders YoY %"),
        ("real_m1_yoy", "Eurozone Real M1 Growth YoY %"),
        ("sahm_ilo", "Germany Sahm Rule (ILO)"),
    ]

    # Carry forward up to 3 months for recent publication lags
    filled: Dict[str, Dict[str, float]] = {}
    latest_obs_month: Dict[str, Optional[str]] = {}
    for fname, _ in feature_specs:
        raw = features_by_name.get(fname, {})
        latest_obs_month[fname] = max(raw.keys()) if raw else None
        fmap = dict(raw)
        if raw:
            last_m = max(raw.keys())
            last_v = raw[last_m]
            for lag in (1, 2, 3):
                nxt = shift_month(last_m, lag)
                if nxt <= months[-1] and nxt not in fmap:
                    fmap[nxt] = last_v
        filled[fname] = fmap

    # Compute standardization stats (mean, std) on observed history
    stats: Dict[str, Tuple[float, float]] = {}
    for fname, _ in feature_specs:
        vals = list(features_by_name.get(fname, {}).values())
        if len(vals) >= 12:
            mu = sum(vals) / len(vals)
            var = sum((v - mu) ** 2 for v in vals) / len(vals)
            sd = math.sqrt(var) if var > 1e-9 else 1.0
        else:
            mu, sd = 0.0, 1.0
        stats[fname] = (mu, sd)

    def build_row(ym: str) -> Tuple[List[float], List[bool]]:
        row = [1.0]
        avail = []
        for fname, _ in feature_specs:
            val = filled[fname].get(ym)
            mu, sd = stats[fname]
            if val is None:
                row.append(0.0)
                avail.append(False)
            else:
                z = max(min((val - mu) / sd, 4.0), -4.0)
                row.append(z)
                avail.append(True)
        return row, avail

    # Build labeled dataset where t+horizon_months has known GDP recession status
    X_train: List[List[float]] = []
    y_train: List[int] = []
    train_months: List[str] = []

    for ym in months:
        future_flags = [
            monthly_rec.get(shift_month(ym, h))
            for h in range(1, horizon_months + 1)
        ]
        if all(f is not None for f in future_flags):
            row, avail = build_row(ym)
            if sum(avail) >= 2:  # require at least 2 active predictors
                X_train.append(row)
                y_train.append(1 if any(f == 1 for f in future_flags) else 0)
                train_months.append(ym)

    beta = fit_logistic_l2(X_train, y_train, l2_lambda=6.0)

    # In-sample diagnostics
    in_probs = [_sigmoid(sum(b * x for b, x in zip(beta, row))) for row in X_train]
    auc_in = compute_roc_auc(y_train, in_probs)
    brier_in = compute_brier(y_train, in_probs)

    # Expanding-window Out-of-Sample evaluation (1996–latest labeled)
    oos_y: List[int] = []
    oos_p: List[float] = []
    start_oos_idx = next((idx for idx, ym in enumerate(train_months) if ym >= "1996-01"), len(train_months))
    step_size = 12
    for split in range(start_oos_idx, len(train_months), step_size):
        # Leave a 6-month purge gap to avoid look-ahead leakage
        train_end = max(0, split - horizon_months)
        if train_end < 60 or sum(y_train[:train_end]) < 5:
            continue
        b_oos = fit_logistic_l2(X_train[:train_end], y_train[:train_end], l2_lambda=6.0)
        for idx in range(split, min(split + step_size, len(train_months))):
            p = _sigmoid(sum(b * x for b, x in zip(b_oos, X_train[idx])))
            oos_y.append(y_train[idx])
            oos_p.append(p)
    auc_oos = compute_roc_auc(oos_y, oos_p)
    brier_oos = compute_brier(oos_y, oos_p)

    # Generate full 50-year probability curve (1976-01 .. latest month)
    prob_series: Dict[str, float] = {}
    for ym in months:
        row, avail = build_row(ym)
        if sum(avail) >= 2:
            p = _sigmoid(sum(b * x for b, x in zip(beta, row)))
            prob_series[ym] = round(p * 100.0, 1)

    latest_m = max(prob_series.keys())
    latest_row, latest_avail = build_row(latest_m)
    latest_prob = prob_series[latest_m]

    # Log-odds attribution for latest month
    drivers: List[Dict[str, Any]] = []
    for i, (fname, flabel) in enumerate(feature_specs):
        coef = beta[i + 1]
        z_val = latest_row[i + 1]
        contrib = coef * z_val
        raw_val = filled[fname].get(latest_m)
        drivers.append(
            {
                "id": fname,
                "label": flabel,
                "coefficient": round(coef, 3),
                "z_score": round(z_val, 2),
                "log_odds_contribution": round(contrib, 3),
                "latest_value": round(raw_val, 2) if raw_val is not None else None,
                "latest_obs_month": latest_obs_month[fname],
                "available": latest_avail[i],
            }
        )
    drivers.sort(key=lambda d: abs(d["log_odds_contribution"]), reverse=True)

    return {
        "horizon_months": horizon_months,
        "latest_month": latest_m,
        "latest_probability_pct": latest_prob,
        "base_rate_pct": round((sum(y_train) / max(len(y_train), 1)) * 100.0, 1),
        "intercept_log_odds": round(beta[0], 3),
        "training_months": len(train_months),
        "training_range": [train_months[0], train_months[-1]] if train_months else [],
        "diagnostics": {
            "in_sample_auc": auc_in,
            "in_sample_brier": brier_in,
            "oos_expanding_auc": auc_oos,
            "oos_expanding_brier": brier_oos,
            "oos_months": len(oos_y),
        },
        "probability_series": prob_series,
        "latest_drivers": drivers,
    }


# ---------------------------------------------------------------------------
# Indicator Scorecard & Diffusion Risk Index
# ---------------------------------------------------------------------------

def percentile_rank(values: List[float], target: float) -> float:
    if not values:
        return 50.0
    below = sum(1 for v in values if v < target)
    equal = sum(1 for v in values if v == target)
    return round(((below + 0.5 * equal) / len(values)) * 100.0, 1)


def evaluate_scorecard(all_series: Dict[str, Dict[str, float]], meta_map: Dict[str, Dict[str, str]]) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    """
    Build the structured indicator scorecard and diffusion stress index across
    the core German leading indicator basket.
    """
    def eval_threshold(val: float, direction: str, watch: float, rec: float) -> str:
        """
        direction == 'below': lower values signal recession (e.g., yield spread, ESI, CLI, Real M1).
        direction == 'above': higher values signal recession (e.g., Sahm Rule, BLS tightening, Labour Hoarding, Kurzarbeit).
        """
        if direction == "below":
            if val <= rec:
                return "recession"
            if val <= watch:
                return "watch"
            return "expansion"
        else:
            if val >= rec:
                return "recession"
            if val >= watch:
                return "watch"
            return "expansion"

    specs = [
        # Pillar 1: Financial & Monetary
        {
            "id": "yield_spread_10y_2y",
            "name": "Bund 10Y − 2Y Yield Spread",
            "pillar": "Financial & Monetary",
            "lead": "9–18m lead",
            "unit": "pp",
            "freq": "Monthly",
            "direction": "below",
            "watch": 0.25,
            "recession": 0.0,
            "threshold_text": "< 0.00 pp inversion",
            "source_key": "bund_10y",
            "source_label": "Deutsche Bundesbank (BBSIS)",
        },
        {
            "id": "bls_credit_standards",
            "name": "ECB Bank Lending Survey (DE Enterprises)",
            "pillar": "Financial & Monetary",
            "lead": "6–12m lead",
            "unit": "% net",
            "freq": "Quarterly",
            "direction": "above",
            "watch": 5.0,
            "recession": 15.0,
            "threshold_text": "> +15% net tightening",
            "source_key": "bls_credit_standards",
            "source_label": "ECB Data Portal (BLS)",
        },
        {
            "id": "real_m1_yoy",
            "name": "Eurozone Real M1 Growth (YoY)",
            "pillar": "Financial & Monetary",
            "lead": "6–12m lead",
            "unit": "%",
            "freq": "Monthly",
            "direction": "below",
            "watch": 1.0,
            "recession": 0.0,
            "threshold_text": "< 0.0% real contraction",
            "source_key": "m1_nominal_yoy",
            "source_label": "ECB (BSI) & Eurostat (HICP)",
        },
        # Pillar 2: Sentiment & Surveys
        {
            "id": "esi",
            "name": "Economic Sentiment Indicator (ESI)",
            "pillar": "Business & Consumer Sentiment",
            "lead": "3–6m lead",
            "unit": "idx",
            "freq": "Monthly",
            "direction": "below",
            "watch": 97.0,
            "recession": 92.0,
            "threshold_text": "< 92 recession (< 100 avg)",
            "source_key": "esi",
            "source_label": "Eurostat / DG ECFIN (ei_bssi_m_r2)",
        },
        {
            "id": "ifo_expectations",
            "name": "ifo Business Expectations",
            "pillar": "Business & Consumer Sentiment",
            "lead": "3–6m lead",
            "unit": "idx",
            "freq": "Monthly",
            "direction": "below",
            "watch": 95.0,
            "recession": 88.0,
            "threshold_text": "< 88 contraction (2015=100)",
            "source_key": "ifo_expectations",
            "source_label": "ifo Institute (Monthly XLSX)",
        },
        {
            "id": "consumer_confidence",
            "name": "Consumer Confidence Balance",
            "pillar": "Business & Consumer Sentiment",
            "lead": "2–4m lead",
            "unit": "bal",
            "freq": "Monthly",
            "direction": "below",
            "watch": -10.0,
            "recession": -18.0,
            "threshold_text": "< -18 balance points",
            "source_key": "consumer_confidence",
            "source_label": "Eurostat / DG ECFIN (ei_bssi_m_r2)",
        },
        # Pillar 3: Real Economy & Industry
        {
            "id": "mfg_orders_yoy",
            "name": "Manufacturing New Orders (Real YoY)",
            "pillar": "Real Economy & Industry",
            "lead": "2–4m lead",
            "unit": "%",
            "freq": "Monthly",
            "direction": "below",
            "watch": 0.0,
            "recession": -5.0,
            "threshold_text": "< -5.0% YoY contraction",
            "source_key": "mfg_orders_total",
            "source_label": "Deutsche Bundesbank / Destatis (BBDE1)",
        },
        {
            "id": "industrial_prod_yoy",
            "name": "Industrial Production (YoY)",
            "pillar": "Real Economy & Industry",
            "lead": "1–2m / Coincident",
            "unit": "%",
            "freq": "Monthly",
            "direction": "below",
            "watch": 0.0,
            "recession": -3.0,
            "threshold_text": "< -3.0% YoY contraction",
            "source_key": "industrial_production",
            "source_label": "Eurostat (sts_inpr_m)",
        },
        {
            "id": "building_permits_yoy",
            "name": "Building Permits — Dwellings (YoY)",
            "pillar": "Real Economy & Industry",
            "lead": "3–6m lead",
            "unit": "%",
            "freq": "Monthly",
            "direction": "below",
            "watch": -5.0,
            "recession": -15.0,
            "threshold_text": "< -15.0% YoY slump",
            "source_key": "building_permits",
            "source_label": "Eurostat (sts_cobp_m)",
        },
        # Pillar 4: Labor Market & Sahm Rule
        {
            "id": "sahm_ilo",
            "name": "Germany Sahm Rule (ILO Harmonised)",
            "pillar": "Labor Market & Sahm Rule",
            "lead": "Early-recession trigger",
            "unit": "pp",
            "freq": "Monthly",
            "direction": "above",
            "watch": 0.30,
            "recession": 0.50,
            "threshold_text": "≥ +0.50 pp (≥ +0.30 watch)",
            "source_key": "unemployment_ilo",
            "source_label": "Eurostat (une_rt_m, computed)",
        },
        {
            "id": "sahm_ba",
            "name": "Germany Sahm Rule (BA Registered)",
            "pillar": "Labor Market & Sahm Rule",
            "lead": "Timely (~1m faster)",
            "unit": "pp",
            "freq": "Monthly",
            "direction": "above",
            "watch": 0.30,
            "recession": 0.50,
            "threshold_text": "≥ +0.50 pp (≥ +0.30 watch)",
            "source_key": "unemployment_ba",
            "source_label": "Bundesbank / BA (BBDL1, computed)",
        },
        {
            "id": "employment_expectations",
            "name": "Employment Expectations (EEI)",
            "pillar": "Labor Market & Sahm Rule",
            "lead": "2–4m lead",
            "unit": "idx",
            "freq": "Monthly",
            "direction": "below",
            "watch": 97.0,
            "recession": 93.0,
            "threshold_text": "< 93 contraction (< 100 avg)",
            "source_key": "employment_expectations",
            "source_label": "Eurostat / DG ECFIN (ei_bsee_m_r2)",
        },
        {
            "id": "labour_hoarding",
            "name": "Labour Hoarding Indicator (LHI)",
            "pillar": "Labor Market & Sahm Rule",
            "lead": "Early labor stress",
            "unit": "idx",
            "freq": "Monthly",
            "direction": "above",
            "watch": 10.0,
            "recession": 15.0,
            "threshold_text": "> 15% firms hoarding labor",
            "source_key": "labour_hoarding",
            "source_label": "Eurostat / DG ECFIN (ei_bslh_m_r2)",
        },
        # Pillar 5: Composite & Nowcast
        {
            "id": "oecd_cli",
            "name": "OECD Composite Leading Indicator (CLI)",
            "pillar": "Composite & High-Frequency",
            "lead": "6–9m lead",
            "unit": "idx",
            "freq": "Monthly",
            "direction": "below",
            "watch": 99.8,
            "recession": 99.0,
            "threshold_text": "< 99.0 (< 100 long-term avg)",
            "source_key": "oecd_cli",
            "source_label": "OECD SDMX (DF_CLI)",
        },
        {
            "id": "wai",
            "name": "Bundesbank Weekly Activity Index (WAI)",
            "pillar": "Composite & High-Frequency",
            "lead": "Weekly nowcast",
            "unit": "idx",
            "freq": "Weekly",
            "direction": "below",
            "watch": 0.0,
            "recession": -0.5,
            "threshold_text": "< -0.50 sustained contraction",
            "source_key": "wai",
            "source_label": "Deutsche Bundesbank (BBDE1)",
        },
    ]

    scorecard: List[Dict[str, Any]] = []
    counts = {"expansion": 0, "watch": 0, "recession": 0}
    stress_points = 0.0
    scored_total = 0

    for sp in specs:
        series = all_series.get(sp["id"], {})
        if not series:
            continue
        keys = sorted(series.keys())
        latest_k = keys[-1]
        latest_v = series[latest_k]
        prev_v = series[keys[-2]] if len(keys) >= 2 else None

        # 12-period ago delta (for quarterly use 4, weekly use 13, monthly use 12)
        lag_step = 4 if sp["freq"] == "Quarterly" else (13 if sp["freq"] == "Weekly" else 12)
        prev_yr_v = series[keys[-1 - lag_step]] if len(keys) > lag_step else None

        vals = list(series.values())
        mu = sum(vals) / len(vals)
        sd = math.sqrt(sum((v - mu) ** 2 for v in vals) / len(vals)) or 1.0
        z = round((latest_v - mu) / sd, 2)
        pct = percentile_rank(vals, latest_v)

        status = eval_threshold(latest_v, sp["direction"], sp["watch"], sp["recession"])
        counts[status] += 1
        scored_total += 1
        if status == "recession":
            stress_points += 1.0
        elif status == "watch":
            stress_points += 0.5

        scorecard.append(
            {
                "id": sp["id"],
                "name": sp["name"],
                "pillar": sp["pillar"],
                "lead": sp["lead"],
                "unit": sp["unit"],
                "freq": sp["freq"],
                "latest_period": latest_k,
                "latest_value": round(latest_v, 2),
                "prev_delta": round(latest_v - prev_v, 2) if prev_v is not None else None,
                "yoy_delta": round(latest_v - prev_yr_v, 2) if prev_yr_v is not None else None,
                "z_score": z,
                "percentile": pct,
                "status": status,
                "threshold_text": sp["threshold_text"],
                "watch_threshold": sp["watch"],
                "recession_threshold": sp["recession"],
                "direction": sp["direction"],
                "history_start": keys[0],
                "history_end": latest_k,
                "obs_count": len(keys),
                "source_label": sp["source_label"],
                "feed_status": meta_map.get(sp["source_key"], {}).get("status", "live"),
            }
        )

    stress_pct = round((stress_points / max(scored_total, 1)) * 100.0, 1)
    diffusion = {
        "stress_index_pct": stress_pct,
        "total_indicators": scored_total,
        "counts": counts,
        "regime": (
            "Elevated Recession Risk"
            if stress_pct >= 55
            else ("Cautious / Stagnation Watch" if stress_pct >= 30 else "Expansionary / Low Stress")
        ),
    }
    return scorecard, diffusion
