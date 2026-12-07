"""
Live data fetchers for the Germany Macroeconomic & Recession Forecasting Dashboard.

Pulls 50-year historical time series (1976–present) from four official, keyless
public statistical APIs plus the ifo Institute's open monthly time-series workbook:
  - Deutsche Bundesbank SDMX REST API (Bund yields, Manufacturing New Orders,
    BA Registered Unemployment Rate, Short-Time Work / Kurzarbeit, Vacancies, WAI)
  - European Central Bank (ECB) Data Portal SDMX API (Eurozone M1 YoY, Bank Lending Survey)
  - Eurostat Dissemination JSON-stat API (ESI, Industrial/Consumer Confidence,
    Employment Expectations, Labour Hoarding, Industrial Production, Building Permits,
    ILO Unemployment Rate, HICP Inflation)
  - OECD SDMX REST API (50-year Composite Leading Indicator & 50-year Quarterly Real GDP)
  - ifo Institute open XLSX (ifo Business Climate, Expectations, Current Situation,
    and ifo Economic Traffic Light)

Uses Python 3.12 standard library only (zero external dependencies) for fast,
reliable automated Friday runs on GitHub Actions.
"""

from __future__ import annotations

import csv
import io
import json
import re
import time
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
import zipfile
from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple


USER_AGENT = "GermanyRecessionDashboard/1.0 (+https://github.com/jphua-agent/germany-recession-dashboard)"
START_YEAR = 1976
START_MONTH = f"{START_YEAR}-01"
START_QUARTER = f"{START_YEAR}-Q1"


@dataclass
class FetchResult:
    series_id: str
    data: Dict[str, float]
    source: str
    source_url: str
    notes: str = ""


def _http_get(url: str, timeout: int = 30, retries: int = 3) -> bytes:
    """HTTP GET with exponential backoff."""
    last_err: Optional[Exception] = None
    for attempt in range(retries):
        try:
            req = urllib.request.Request(
                url,
                headers={
                    "User-Agent": USER_AGENT,
                    "Accept": "*/*",
                },
            )
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return resp.read()
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            last_err = exc
            if attempt < retries - 1:
                time.sleep(1.5 * (2 ** attempt))
    raise RuntimeError(f"Failed GET {url}: {last_err}")


def fetch_bundesbank_csv(flow: str, key: str, start_period: str = START_MONTH) -> Tuple[Dict[str, float], str]:
    """Fetch a single Bundesbank SDMX series in bbk_csv format."""
    url = (
        f"https://api.statistiken.bundesbank.de/rest/data/{flow}/{key}"
        f"?format=bbk_csv&startPeriod={start_period}"
    )
    raw = _http_get(url).decode("utf-8-sig", errors="replace")
    series: Dict[str, float] = {}
    period_re = re.compile(r"^(\d{4}-(?:\d{2}|Q[1-4]|W\d{2}));([^;]*);")
    for line in raw.splitlines():
        m = period_re.match(line.strip())
        if not m:
            continue
        period, val_str = m.group(1), m.group(2).strip()
        if not val_str or val_str == ".":
            continue
        try:
            series[period] = float(val_str.replace(",", "."))
        except ValueError:
            continue
    return dict(sorted(series.items())), url


def fetch_ecb_csv(flow: str, key: str, start_period: str = START_MONTH) -> Tuple[Dict[str, float], str]:
    """Fetch a single ECB Data Portal SDMX series in csvdata format."""
    url = (
        f"https://data-api.ecb.europa.eu/service/data/{flow}/{key}"
        f"?format=csvdata&startPeriod={start_period}"
    )
    raw = _http_get(url).decode("utf-8-sig", errors="replace")
    reader = csv.DictReader(io.StringIO(raw))
    series: Dict[str, float] = {}
    for row in reader:
        period = (row.get("TIME_PERIOD") or "").strip()
        val_str = (row.get("OBS_VALUE") or "").strip()
        if not period or not val_str:
            continue
        try:
            series[period] = float(val_str)
        except ValueError:
            continue
    return dict(sorted(series.items())), url


def fetch_eurostat_json(dataset: str, params: Dict[str, str]) -> Tuple[Dict[str, float], str]:
    """Fetch a single-slice Eurostat JSON-stat 1.0 dataset."""
    qs = "&".join(f"{k}={v}" for k, v in params.items())
    url = f"https://ec.europa.eu/eurostat/api/dissemination/statistics/1.0/data/{dataset}?{qs}"
    payload = json.loads(_http_get(url).decode("utf-8"))

    dims: List[str] = payload["id"]
    sizes: List[int] = payload["size"]
    time_idx_map: Dict[str, int] = payload["dimension"]["time"]["category"]["index"]
    inv_time = {idx: period for period, idx in time_idx_map.items()}

    time_pos = dims.index("time")
    stride = 1
    for s in sizes[time_pos + 1 :]:
        stride *= s
    time_size = sizes[time_pos]

    # Verify non-time dimensions are singular; if not, only read slice 0 of extras
    values = payload.get("value", {})
    series: Dict[str, float] = {}
    if isinstance(values, dict):
        for k_str, val in values.items():
            if val is None:
                continue
            flat_idx = int(k_str)
            t_idx = (flat_idx // stride) % time_size
            period = inv_time.get(t_idx)
            if period:
                series[period] = float(val)
    elif isinstance(values, list):
        for flat_idx, val in enumerate(values):
            if val is None:
                continue
            t_idx = (flat_idx // stride) % time_size
            period = inv_time.get(t_idx)
            if period:
                series[period] = float(val)

    return dict(sorted(series.items())), url


def fetch_oecd_csv(dataflow: str, key: str, start_period: str = START_MONTH) -> Tuple[Dict[str, float], str]:
    """Fetch a single OECD SDMX series as CSV."""
    url = (
        f"https://sdmx.oecd.org/public/rest/data/{dataflow}/{key}"
        f"?startPeriod={start_period}&format=csvfilewithlabels"
    )
    raw = _http_get(url, timeout=40).decode("utf-8-sig", errors="replace")
    reader = csv.DictReader(io.StringIO(raw))
    series: Dict[str, float] = {}
    for row in reader:
        period = (row.get("TIME_PERIOD") or "").strip()
        val_str = (row.get("OBS_VALUE") or "").strip()
        if not period or not val_str:
            continue
        try:
            series[period] = float(val_str)
        except ValueError:
            continue
    return dict(sorted(series.items())), url


def _parse_xlsx_sheet1(raw_xlsx: bytes) -> List[Dict[str, str]]:
    """Minimal pure-stdlib XLSX sheet1 parser mapping column letters to cell strings."""
    ns = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
    col_re = re.compile(r"^([A-Z]+)")
    with zipfile.ZipFile(io.BytesIO(raw_xlsx)) as zf:
        shared_strings: List[str] = []
        if "xl/sharedStrings.xml" in zf.namelist():
            ss_root = ET.fromstring(zf.read("xl/sharedStrings.xml"))
            for si in ss_root:
                shared_strings.append(
                    "".join(t.text or "" for t in si.iter() if t.tag.endswith("t"))
                )
        sheet_root = ET.fromstring(zf.read("xl/worksheets/sheet1.xml"))
        parsed_rows: List[Dict[str, str]] = []
        for row_el in sheet_root.findall(f".//{ns}row"):
            row_map: Dict[str, str] = {}
            for cell in row_el.findall(f"{ns}c"):
                ref = cell.attrib.get("r", "")
                m = col_re.match(ref)
                if not m:
                    continue
                col = m.group(1)
                cell_type = cell.attrib.get("t")
                val_el = cell.find(f"{ns}v")
                if val_el is None or val_el.text is None:
                    continue
                if cell_type == "s":
                    row_map[col] = shared_strings[int(val_el.text)]
                else:
                    row_map[col] = val_el.text
            if row_map:
                parsed_rows.append(row_map)
        return parsed_rows


def fetch_ifo_business_climate() -> Tuple[Dict[str, Dict[str, float]], str]:
    """
    Dynamically discovers the latest monthly ifo Business Climate XLSX URL on
    ifo.de/en/ifo-time-series and extracts:
      - ifo_climate (col B, index 2015=100, SA)
      - ifo_situation (col C, index 2015=100, SA)
      - ifo_expectations (col D, index 2015=100, SA)
      - ifo_traffic_light (col I, ifo Konjunkturampel expansion probability %)
    """
    index_url = "https://www.ifo.de/en/ifo-time-series"
    html = _http_get(index_url, timeout=25).decode("utf-8", errors="replace")
    m = re.search(
        r'https://www\.ifo\.de/en/download/ifo-business-climate-[a-z]+-\d{4}',
        html,
        re.IGNORECASE,
    )
    if not m:
        raise RuntimeError("Could not discover monthly ifo Business Climate download URL.")
    xlsx_url = m.group(0)
    raw_xlsx = _http_get(xlsx_url, timeout=30)
    rows = _parse_xlsx_sheet1(raw_xlsx)

    date_re = re.compile(r"^\s*(\d{2})/(\d{4})\s*$")
    out: Dict[str, Dict[str, float]] = {
        "ifo_climate": {},
        "ifo_situation": {},
        "ifo_expectations": {},
        "ifo_traffic_light": {},
    }
    col_map = {
        "B": "ifo_climate",
        "C": "ifo_situation",
        "D": "ifo_expectations",
        "I": "ifo_traffic_light",
    }
    for row in rows:
        raw_date = row.get("A", "")
        dm = date_re.match(raw_date)
        if not dm:
            continue
        period = f"{dm.group(2)}-{dm.group(1)}"
        for col, key in col_map.items():
            val_str = row.get(col, "").strip()
            if not val_str:
                continue
            try:
                out[key][period] = round(float(val_str), 2)
            except ValueError:
                continue

    for k in out:
        out[k] = dict(sorted(out[k].items()))
    return out, xlsx_url


def fetch_all_raw_series(cached_raw: Optional[Dict[str, Dict[str, float]]] = None) -> Tuple[Dict[str, Dict[str, float]], Dict[str, Dict[str, str]], List[str]]:
    """
    Fetch all raw series for the Germany Recession Dashboard.
    Returns (series_map, metadata_map, warnings).
    If an individual upstream feed fails, falls back gracefully to cached_raw if available.
    """
    cached_raw = cached_raw or {}
    series_map: Dict[str, Dict[str, float]] = {}
    meta_map: Dict[str, Dict[str, str]] = {}
    warnings: List[str] = []

    jobs = [
        # --- Benchmark: 50-year Quarterly Real GDP QoQ % ---
        (
            "gdp_qoq",
            "OECD SDMX",
            lambda: fetch_oecd_csv(
                "OECD.SDD.NAD,DSD_NAMAIN1@DF_QNA_EXPENDITURE_GROWTH_OECD",
                "Q..DEU.S1..B1GQ......G1.",
                START_QUARTER,
            ),
        ),
        # --- Pillar 1: Financial & Monetary (6-18m lead) ---
        (
            "bund_10y",
            "Deutsche Bundesbank SDMX",
            lambda: fetch_bundesbank_csv(
                "BBSIS",
                "M.I.ZST.ZI.EUR.S1311.B.A604.R10XX.R.A.A._Z._Z.A",
                START_MONTH,
            ),
        ),
        (
            "bund_2y",
            "Deutsche Bundesbank SDMX",
            lambda: fetch_bundesbank_csv(
                "BBSIS",
                "M.I.ZST.ZI.EUR.S1311.B.A604.R02XX.R.A.A._Z._Z.A",
                START_MONTH,
            ),
        ),
        (
            "bls_credit_standards",
            "ECB Data Portal",
            lambda: fetch_ecb_csv(
                "BLS",
                "Q.DE.ALL.O.E.Z.B3.ST.S.FNET",
                "2000-Q1",
            ),
        ),
        (
            "m1_nominal_yoy",
            "ECB Data Portal",
            lambda: fetch_ecb_csv(
                "BSI",
                "M.U2.Y.V.M10.X.I.U2.2300.Z01.A",
                START_MONTH,
            ),
        ),
        (
            "hicp_ea_yoy",
            "Eurostat",
            lambda: fetch_eurostat_json(
                "prc_hicp_minr",
                {
                    "geo": "EA",
                    "coicop18": "TOTAL",
                    "unit": "RCH_A",
                    "sinceTimePeriod": "1997-01",
                },
            ),
        ),
        (
            "hicp_de_yoy",
            "Eurostat",
            lambda: fetch_eurostat_json(
                "prc_hicp_minr",
                {
                    "geo": "DE",
                    "coicop18": "TOTAL",
                    "unit": "RCH_A",
                    "sinceTimePeriod": "1997-01",
                },
            ),
        ),
        # --- Pillar 2: Business & Consumer Sentiment (3-6m lead) ---
        (
            "esi",
            "Eurostat (DG ECFIN)",
            lambda: fetch_eurostat_json(
                "ei_bssi_m_r2",
                {"geo": "DE", "s_adj": "SA", "indic": "BS-ESI-I", "sinceTimePeriod": START_MONTH},
            ),
        ),
        (
            "industrial_confidence",
            "Eurostat (DG ECFIN)",
            lambda: fetch_eurostat_json(
                "ei_bssi_m_r2",
                {"geo": "DE", "s_adj": "SA", "indic": "BS-ICI-BAL", "sinceTimePeriod": START_MONTH},
            ),
        ),
        (
            "consumer_confidence",
            "Eurostat (DG ECFIN)",
            lambda: fetch_eurostat_json(
                "ei_bssi_m_r2",
                {"geo": "DE", "s_adj": "SA", "indic": "BS-CSMCI-BAL", "sinceTimePeriod": START_MONTH},
            ),
        ),
        # --- Pillar 3: Real Economy & Industry (1-3m lead) ---
        (
            "mfg_orders_total",
            "Deutsche Bundesbank SDMX (Destatis)",
            lambda: fetch_bundesbank_csv(
                "BBDE1",
                "M.DE.Y.AEA1.A2P300000.F.C.I21.A",
                START_MONTH,
            ),
        ),
        (
            "mfg_orders_foreign",
            "Deutsche Bundesbank SDMX (Destatis)",
            lambda: fetch_bundesbank_csv(
                "BBDE1",
                "M.DE.Y.AEB5.A2P300000.F.C.I21.A",
                START_MONTH,
            ),
        ),
        (
            "industrial_production",
            "Eurostat",
            lambda: fetch_eurostat_json(
                "sts_inpr_m",
                {
                    "geo": "DE",
                    "s_adj": "SCA",
                    "nace_r2": "B-D",
                    "unit": "I21",
                    "sinceTimePeriod": START_MONTH,
                },
            ),
        ),
        (
            "building_permits",
            "Eurostat",
            lambda: fetch_eurostat_json(
                "sts_cobp_m",
                {
                    "geo": "DE",
                    "s_adj": "SCA",
                    "indic_bt": "BPRM_DW",
                    "unit": "I21",
                    "sinceTimePeriod": START_MONTH,
                },
            ),
        ),
        # --- Pillar 4: Labor Market & Sahm Rule ---
        (
            "unemployment_ilo",
            "Eurostat (ILO Harmonised)",
            lambda: fetch_eurostat_json(
                "une_rt_m",
                {
                    "geo": "DE",
                    "s_adj": "SA",
                    "age": "TOTAL",
                    "sex": "T",
                    "unit": "PC_ACT",
                    "sinceTimePeriod": START_MONTH,
                },
            ),
        ),
        (
            "unemployment_ba",
            "Deutsche Bundesbank SDMX (BA)",
            lambda: fetch_bundesbank_csv(
                "BBDL1",
                "M.DE.Y.UNE.UBA000.A0000.A01.D00.0.R00.A",
                START_MONTH,
            ),
        ),
        (
            "employment_expectations",
            "Eurostat (DG ECFIN)",
            lambda: fetch_eurostat_json(
                "ei_bsee_m_r2",
                {"geo": "DE", "s_adj": "SA", "indic": "BS-EEI-I", "sinceTimePeriod": START_MONTH},
            ),
        ),
        (
            "labour_hoarding",
            "Eurostat (DG ECFIN)",
            lambda: fetch_eurostat_json(
                "ei_bslh_m_r2",
                {"geo": "DE", "s_adj": "SA", "indic": "BS-LHI-I", "sinceTimePeriod": START_MONTH},
            ),
        ),
        (
            "kurzarbeit",
            "Deutsche Bundesbank SDMX (BA)",
            lambda: fetch_bundesbank_csv(
                "BBDL1",
                "M.DE.Y.LMP.LKA100.A0000.A02.D00.0.ABA.A",
                START_MONTH,
            ),
        ),
        (
            "vacancies",
            "Deutsche Bundesbank SDMX (BA)",
            lambda: fetch_bundesbank_csv(
                "BBDL1",
                "M.DE.Y.VAC.VBA000.A0000.A00.D00.0.ABA.A",
                START_MONTH,
            ),
        ),
        # --- Pillar 5: Composite & High-Frequency Nowcast ---
        (
            "oecd_cli",
            "OECD SDMX",
            lambda: fetch_oecd_csv(
                "OECD.SDD.STES,DSD_STES@DF_CLI",
                "DEU.M.LI...AA...H",
                START_MONTH,
            ),
        ),
        (
            "wai",
            "Deutsche Bundesbank SDMX",
            lambda: fetch_bundesbank_csv(
                "BBDE1",
                "W.DE.Y.WAI.A2N400000.A.N.R00.A",
                "2020-W01",
            ),
        ),
    ]

    for sid, source_name, fn in jobs:
        try:
            data, url = fn()
            if not data:
                raise RuntimeError("Empty dataset returned")
            series_map[sid] = data
            meta_map[sid] = {"source": source_name, "url": url, "status": "live"}
            print(f"[OK] {sid:24s} {len(data):4d} obs  ({min(data)} .. {max(data)})")
        except Exception as exc:
            msg = f"Failed to fetch {sid} ({source_name}): {exc}"
            warnings.append(msg)
            print(f"[WARN] {msg}")
            if sid in cached_raw and cached_raw[sid]:
                series_map[sid] = cached_raw[sid]
                meta_map[sid] = {"source": source_name, "url": "", "status": "cached_fallback"}
            else:
                series_map[sid] = {}
                meta_map[sid] = {"source": source_name, "url": "", "status": "unavailable"}

    # Optional open workbook: ifo Business Climate + Expectations + Traffic Light
    try:
        ifo_bundle, ifo_url = fetch_ifo_business_climate()
        for sid, data in ifo_bundle.items():
            series_map[sid] = data
            meta_map[sid] = {"source": "ifo Institute", "url": ifo_url, "status": "live"}
            if data:
                print(f"[OK] {sid:24s} {len(data):4d} obs  ({min(data)} .. {max(data)})")
    except Exception as exc:
        msg = f"Failed to fetch ifo Business Climate workbook: {exc}"
        warnings.append(msg)
        print(f"[WARN] {msg}")
        for sid in ("ifo_climate", "ifo_situation", "ifo_expectations", "ifo_traffic_light"):
            series_map[sid] = cached_raw.get(sid, {})
            meta_map[sid] = {
                "source": "ifo Institute",
                "url": "https://www.ifo.de/en/ifo-time-series",
                "status": "cached_fallback" if series_map[sid] else "unavailable",
            }

    return series_map, meta_map, warnings
