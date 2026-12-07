/* ==========================================================================
   Germany Macroeconomic & Recession Forecasting Dashboard
   Interactive ECharts + Vanilla JS Controller
   ========================================================================== */

(function () {
  "use strict";

  const state = {
    data: null,
    horizonYears: 50,
    shadeRecessions: true,
    sahmMode: "both",       // "both" | "ilo" | "ba"
    bundMode: "spread",     // "spread" | "yields"
    pillarFilter: "all",
    stressOnly: false,
    theme: localStorage.getItem("de-macro-theme") || "light",
    charts: {},
  };

  // Palette helpers that adapt to light / dark editorial themes
  function palette() {
    const dark = state.theme === "dark";
    return {
      text: dark ? "#EEF2F6" : "#141920",
      muted: dark ? "#8D9CAD" : "#6E7681",
      grid: dark ? "rgba(255,255,255,0.07)" : "rgba(20,25,32,0.07)",
      axis: dark ? "#334050" : "#D6D0C4",
      tooltipBg: dark ? "#1C2430" : "#FFFFFF",
      tooltipBorder: dark ? "#344254" : "#D6D0C4",
      blue: dark ? "#6FA8C9" : "#1B4965",
      teal: dark ? "#5BB5B0" : "#2B6E7D",
      slate: dark ? "#9AA8B8" : "#5B6773",
      red: dark ? "#E56358" : "#B83227",
      amber: dark ? "#E2A336" : "#B4690E",
      green: dark ? "#49B67F" : "#1E6B47",
      recShade: dark ? "rgba(229, 99, 88, 0.16)" : "rgba(184, 50, 39, 0.105)",
      areaBlue: dark ? "rgba(111, 168, 201, 0.18)" : "rgba(27, 73, 101, 0.11)",
      areaRed: dark ? "rgba(229, 99, 88, 0.20)" : "rgba(184, 50, 39, 0.14)",
    };
  }

  // Convert YYYY-MM, YYYY-Qn, or YYYY-MM-DD into YYYY-MM-DD for ECharts time axis
  function periodToIso(p) {
    if (!p) return null;
    if (/^\d{4}-\d{2}-\d{2}$/.test(p)) return p;
    if (/^\d{4}-\d{2}$/.test(p)) return `${p}-15`;
    const qm = p.match(/^(\d{4})-Q([1-4])$/);
    if (qm) {
      const month = String(Number(qm[2]) * 3).padStart(2, "0");
      return `${qm[1]}-${month}-15`;
    }
    return p;
  }

  function cutoffIsoDate(years) {
    if (!state.data || years >= 50) return "1976-01-01";
    const end = state.data.metadata.history_end || "2026-12";
    const [y, m] = end.split("-").map(Number);
    return `${y - years}-${String(m || 1).padStart(2, "0")}-01`;
  }

  function sliceSeries(pairs, years = state.horizonYears) {
    if (!pairs || !pairs.length) return [];
    const cut = cutoffIsoDate(years);
    const out = [];
    for (const [k, v] of pairs) {
      const iso = periodToIso(k);
      if (iso >= cut) {
        out.push([iso, v]);
      }
    }
    return out;
  }

  function buildRecessionMarkArea(minIso) {
    if (!state.shadeRecessions || !state.data) return undefined;
    const p = palette();
    const areas = [];
    for (const rec of state.data.recessions) {
      const startIso = `${rec.start}-01`;
      const endIso = `${rec.end}-28`;
      if (endIso < minIso) continue;
      const clampedStart = startIso < minIso ? minIso : startIso;
      areas.push([
        {
          xAxis: clampedStart,
          itemStyle: { color: p.recShade },
        },
        { xAxis: endIso },
      ]);
    }
    return {
      silent: true,
      data: areas,
    };
  }

  function formatSigned(val, decimals = 2, suffix = "") {
    if (val === null || val === undefined || Number.isNaN(val)) return "—";
    const sign = val > 0 ? "+" : "";
    return `${sign}${val.toFixed(decimals)}${suffix}`;
  }

  function formatVal(val, unit) {
    if (val === null || val === undefined || Number.isNaN(val)) return "—";
    if (unit === "pp") return `${val >= 0 ? "+" : ""}${val.toFixed(2)} pp`;
    if (unit === "%") return `${val >= 0 ? "+" : ""}${val.toFixed(2)}%`;
    if (unit === "% net") return `${val >= 0 ? "+" : ""}${val.toFixed(1)}%`;
    if (unit === "bal") return `${val >= 0 ? "+" : ""}${val.toFixed(1)}`;
    return val.toFixed(2);
  }

  function statusLabel(status) {
    if (status === "recession") return "Recession Signal";
    if (status === "watch") return "Watch";
    return "Expansion";
  }

  function getOrCreateChart(id) {
    const el = document.getElementById(id);
    if (!el) return null;
    if (!state.charts[id]) {
      state.charts[id] = echarts.init(el, null, { renderer: "canvas" });
    }
    return state.charts[id];
  }

  function baseGridOption() {
    const p = palette();
    return {
      animationDuration: 200,
      grid: { left: 50, right: 22, top: 38, bottom: 30 },
      tooltip: {
        trigger: "axis",
        backgroundColor: p.tooltipBg,
        borderColor: p.tooltipBorder,
        borderWidth: 1,
        textStyle: {
          color: p.text,
          fontFamily: "JetBrains Mono, monospace",
          fontSize: 12,
        },
        axisPointer: {
          type: "line",
          lineStyle: { color: p.muted, width: 1, type: "dashed" },
        },
      },
      legend: {
        top: 2,
        left: 0,
        itemWidth: 14,
        itemHeight: 8,
        textStyle: { color: p.muted, fontSize: 11.5, fontFamily: "Inter, sans-serif" },
      },
      xAxis: {
        type: "time",
        axisLine: { lineStyle: { color: p.axis } },
        axisLabel: { color: p.muted, fontSize: 11, fontFamily: "JetBrains Mono, monospace" },
        splitLine: { show: false },
      },
      yAxis: {
        type: "value",
        scale: true,
        axisLine: { show: false },
        axisTick: { show: false },
        axisLabel: { color: p.muted, fontSize: 11, fontFamily: "JetBrains Mono, monospace" },
        splitLine: { lineStyle: { color: p.grid } },
      },
    };
  }

  function latestPair(pairs) {
    if (!pairs || !pairs.length) return [null, null];
    return pairs[pairs.length - 1];
  }

  // -------------------------------------------------------------------------
  // Populate Header, Executive KPI Strip, Diagnostics & Recession Ledger
  // -------------------------------------------------------------------------

  function renderHeaderAndKpis() {
    const d = state.data;
    const meta = d.metadata;
    const fc = d.forecast;
    const diff = d.diffusion;

    document.getElementById("meta-updated").textContent = meta.generated_at_utc.replace("T", " ").replace("Z", " UTC");
    document.getElementById("meta-horizon").textContent = `${meta.history_start.slice(0, 4)}–${meta.history_end.slice(0, 4)} (${meta.horizon_years}y)`;

    // KPI 1: 6-Month Recession Probability
    const prob = fc.latest_probability_pct;
    const probStatus = prob >= 50 ? "recession" : prob >= 30 ? "watch" : "expansion";
    const probBadgeText = prob >= 50 ? "Elevated Risk" : prob >= 30 ? "Watch" : "Contained";
    document.getElementById("kpi-prob-val").textContent = `${prob.toFixed(1)}%`;
    const pb = document.getElementById("kpi-prob-badge");
    pb.textContent = probBadgeText;
    pb.className = `badge badge-${probStatus}`;
    document.getElementById("kpi-prob-sub").textContent = `50y base rate ${fc.base_rate_pct}% · OOS AUC ${fc.diagnostics.oos_expanding_auc}`;
    document.getElementById("kpi-prob-date").textContent = fc.latest_month;

    // KPI 2: Core Basket Diffusion Stress Index
    const stress = diff.stress_index_pct;
    const stressStatus = stress >= 55 ? "recession" : stress >= 30 ? "watch" : "expansion";
    document.getElementById("kpi-stress-val").textContent = `${stress.toFixed(1)}%`;
    const sb = document.getElementById("kpi-stress-badge");
    sb.textContent = diff.regime.split(" / ")[0];
    sb.className = `badge badge-${stressStatus}`;
    document.getElementById("kpi-stress-sub").textContent = `${diff.counts.recession} Rec · ${diff.counts.watch} Watch · ${diff.counts.expansion} Exp`;
    document.getElementById("kpi-stress-counts").textContent = `${diff.total_indicators} series`;

    // KPI 3: Germany Sahm Rule (ILO + BA)
    const [sahmIloDt, sahmIloVal] = latestPair(d.series.sahm_ilo);
    const [sahmBaDt, sahmBaVal] = latestPair(d.series.sahm_ba);
    const sahmStatus = sahmIloVal >= 0.5 ? "recession" : sahmIloVal >= 0.3 ? "watch" : "expansion";
    document.getElementById("kpi-sahm-val").textContent = formatSigned(sahmIloVal, 2, " pp");
    const sahmBadge = document.getElementById("kpi-sahm-badge");
    sahmBadge.textContent = sahmIloVal >= 0.5 ? "Triggered" : sahmIloVal >= 0.3 ? "Watch (≥0.30)" : "Below Trigger";
    sahmBadge.className = `badge badge-${sahmStatus}`;
    document.getElementById("kpi-sahm-sub").textContent = `BA Registered: ${formatSigned(sahmBaVal, 2, " pp")} (${sahmBaDt})`;
    document.getElementById("kpi-sahm-date").textContent = `ILO ${sahmIloDt}`;

    // KPI 4: Bund 10Y-2Y Yield Spread
    const [spDt, spVal] = latestPair(d.series.yield_spread_10y_2y);
    const [, y10Val] = latestPair(d.series.bund_10y);
    const [, y2Val] = latestPair(d.series.bund_2y);
    const spStatus = spVal <= 0 ? "recession" : spVal <= 0.25 ? "watch" : "expansion";
    document.getElementById("kpi-spread-val").textContent = formatSigned(spVal, 2, " pp");
    const spBadge = document.getElementById("kpi-spread-badge");
    spBadge.textContent = spVal <= 0 ? "Inverted" : spVal <= 0.25 ? "Flat Curve" : "Normal Slope";
    spBadge.className = `badge badge-${spStatus}`;
    document.getElementById("kpi-spread-sub").textContent = `10Y ${y10Val.toFixed(2)}% · 2Y ${y2Val.toFixed(2)}%`;
    document.getElementById("kpi-spread-date").textContent = spDt;

    // Forecast panel header & diagnostics
    document.getElementById("stat-forecast-prob").textContent = `${prob.toFixed(1)}%`;
    document.getElementById("stat-forecast-month").textContent = `As of ${fc.latest_month}`;
    document.getElementById("footer-forecast-auc").textContent =
      `In-sample AUC: ${fc.diagnostics.in_sample_auc} · OOS AUC: ${fc.diagnostics.oos_expanding_auc}`;
    document.getElementById("footer-intercept").textContent = `Base log-odds: ${formatSigned(fc.intercept_log_odds, 2)}`;

    // Diagnostics boxes
    document.getElementById("diag-auc-in").textContent = fc.diagnostics.in_sample_auc ?? "—";
    document.getElementById("diag-auc-oos").textContent = fc.diagnostics.oos_expanding_auc ?? "—";
    document.getElementById("diag-brier").textContent = `${fc.diagnostics.in_sample_brier} / ${fc.diagnostics.oos_expanding_brier}`;
    document.getElementById("diag-sample").textContent = `${fc.training_months} mos (${fc.training_range[0]?.slice(0, 4)}–${fc.training_range[1]?.slice(0, 4)})`;
    document.getElementById("footer-recession-count").textContent = `${d.recessions.length} dated technical recessions since 1976`;

    // Warnings / feed status summary
    const warnEl = document.getElementById("feed-warnings-box");
    if (meta.warnings && meta.warnings.length > 0) {
      warnEl.textContent = `Pipeline notices (${meta.warnings.length}): ${meta.warnings.join(" | ")}`;
    } else {
      const liveCount = Object.values(meta.sources || {}).filter((s) => s.status === "live").length;
      warnEl.textContent = `All ${liveCount} upstream statistical feeds returned HTTP 200 live data with 0 warnings.`;
    }
  }

  function renderRecessionLedger() {
    const tbody = document.getElementById("recession-ledger-tbody");
    tbody.innerHTML = state.data.recessions
      .slice()
      .reverse()
      .map(
        (r) => `
        <tr>
          <td class="mono">${r.start_quarter} – ${r.end_quarter}</td>
          <td>${r.label}</td>
          <td class="num mono">${r.quarters}</td>
          <td class="num mono delta-neg">${r.trough_qoq.toFixed(2)}%</td>
          <td class="num mono delta-neg">${r.cum_gdp_pct.toFixed(2)}%</td>
        </tr>`
      )
      .join("");
  }

  // -------------------------------------------------------------------------
  // Scorecard Table
  // -------------------------------------------------------------------------

  function renderScorecard() {
    const tbody = document.getElementById("scorecard-tbody");
    const rows = state.data.scorecard.filter((item) => {
      if (state.pillarFilter !== "all" && item.pillar !== state.pillarFilter) return false;
      if (state.stressOnly && item.status === "expansion") return false;
      return true;
    });

    if (!rows.length) {
      tbody.innerHTML = `<tr><td colspan="8" style="text-align:center; padding: 24px; color: var(--ink-muted);">No indicators match the active filter.</td></tr>`;
      return;
    }

    tbody.innerHTML = rows
      .map((item) => {
        const prevClass =
          item.prev_delta === null ? "delta-neu"
            : (item.direction === "below" ? item.prev_delta >= 0 : item.prev_delta <= 0)
            ? "delta-pos"
            : "delta-neg";
        const yoyClass =
          item.yoy_delta === null ? "delta-neu"
            : (item.direction === "below" ? item.yoy_delta >= 0 : item.yoy_delta <= 0)
            ? "delta-pos"
            : "delta-neg";

        return `
          <tr>
            <td>
              <div class="indicator-name">${item.name}</div>
              <div class="indicator-sub">${item.source_label} · ${item.history_start.slice(0, 4)}–${item.latest_period}</div>
            </td>
            <td class="mono" style="font-size:11.5px; color:var(--ink-secondary);">${item.lead}</td>
            <td class="num mono" style="font-weight:600;">${formatVal(item.latest_value, item.unit)}</td>
            <td class="num mono ${prevClass}">${formatSigned(item.prev_delta, 2)}</td>
            <td class="num mono ${yoyClass}">${formatSigned(item.yoy_delta, 2)}</td>
            <td class="num mono">
              <div class="pct-cell">
                <span>${item.percentile.toFixed(0)}%</span>
                <div class="pct-track"><div class="pct-fill" style="width:${item.percentile}%;"></div></div>
              </div>
            </td>
            <td class="mono" style="font-size:11.5px; color:var(--ink-muted);">${item.threshold_text}</td>
            <td><span class="badge badge-${item.status}">${statusLabel(item.status)}</span></td>
          </tr>`;
      })
      .join("");
  }

  // -------------------------------------------------------------------------
  // Chart Renderers
  // -------------------------------------------------------------------------

  function renderForecastCharts() {
    const p = palette();
    const d = state.data;

    // 1. 50-Year 6-Month Recession Probability Chart
    const chartProb = getOrCreateChart("chart-forecast");
    const probPts = sliceSeries(d.series.recession_prob_6m);
    const minIso = probPts.length ? probPts[0][0] : "1976-01-01";
    const base = baseGridOption();

    chartProb.setOption(
      {
        ...base,
        grid: { left: 48, right: 24, top: 24, bottom: 56 },
        legend: { show: false },
        dataZoom: [
          { type: "inside" },
          {
            type: "slider",
            height: 20,
            bottom: 8,
            borderColor: p.axis,
            backgroundColor: "transparent",
            fillerColor: p.areaBlue,
            handleStyle: { color: p.blue, borderColor: p.blue },
            textStyle: { color: p.muted, fontFamily: "JetBrains Mono, monospace", fontSize: 10 },
          },
        ],
        yAxis: {
          ...base.yAxis,
          min: 0,
          max: 100,
          axisLabel: { ...base.yAxis.axisLabel, formatter: "{value}%" },
        },
        tooltip: {
          ...base.tooltip,
          formatter: (params) => {
            const pt = params[0];
            if (!pt) return "";
            const dtStr = pt.value[0].slice(0, 7);
            const val = Number(pt.value[1]).toFixed(1);
            return `<div><strong>${dtStr}</strong></div><div>6m Recession Prob: <strong>${val}%</strong></div>`;
          },
        },
        series: [
          {
            name: "6m Recession Probability",
            type: "line",
            showSymbol: false,
            smooth: 0.15,
            data: probPts,
            lineStyle: { color: p.blue, width: 2 },
            areaStyle: { color: p.areaBlue },
            markArea: buildRecessionMarkArea(minIso),
            markLine: {
              symbol: "none",
              silent: true,
              label: {
                fontFamily: "JetBrains Mono, monospace",
                fontSize: 10,
                position: "insideStartTop",
                backgroundColor: p.tooltipBg,
                padding: [1, 4],
                borderRadius: 2,
              },
              data: [
                { yAxis: 30, lineStyle: { color: p.amber, type: "dashed", width: 1.2 }, label: { formatter: "30% Watch", color: p.amber } },
                { yAxis: 50, lineStyle: { color: p.red, type: "dashed", width: 1.2 }, label: { formatter: "50% Elevated", color: p.red } },
              ],
            },
          },
        ],
      },
      true
    );

    // 2. Latest Factor Drivers (Diverging Horizontal Bar Chart)
    const chartDrivers = getOrCreateChart("chart-drivers");
    const shortDriverNames = {
      yield_spread_10y_2y: "Bund 10Y–2Y Spread",
      oecd_cli: "OECD CLI Level",
      oecd_cli_6m_chg: "OECD CLI 6m Momentum",
      esi: "Economic Sentiment (ESI)",
      mfg_orders_yoy: "Mfg. New Orders YoY",
      real_m1_yoy: "Eurozone Real M1 YoY",
      sahm_ilo: "Germany Sahm Rule (ILO)",
    };
    const drivers = d.forecast.latest_drivers.slice().reverse();
    chartDrivers.setOption(
      {
        animationDuration: 200,
        grid: { left: 8, right: 24, top: 14, bottom: 28, containLabel: true },
        tooltip: {
          trigger: "axis",
          axisPointer: { type: "shadow" },
          backgroundColor: p.tooltipBg,
          borderColor: p.tooltipBorder,
          textStyle: { color: p.text, fontFamily: "JetBrains Mono, monospace", fontSize: 11.5 },
          formatter: (params) => {
            const idx = params[0].dataIndex;
            const dr = drivers[idx];
            return [
              `<strong>${dr.label}</strong>`,
              `Latest value: ${dr.latest_value} (${dr.latest_obs_month || "—"})`,
              `Historical z-score: ${formatSigned(dr.z_score, 2)}σ`,
              `Log-odds impact: <strong>${formatSigned(dr.log_odds_contribution, 3)}</strong>`,
            ].join("<br/>");
          },
        },
        xAxis: {
          type: "value",
          axisLabel: { color: p.muted, fontSize: 10.5, fontFamily: "JetBrains Mono, monospace" },
          splitLine: { lineStyle: { color: p.grid } },
          axisLine: { lineStyle: { color: p.axis } },
        },
        yAxis: {
          type: "category",
          data: drivers.map((dr) => shortDriverNames[dr.id] || dr.label),
          axisLabel: { color: p.text, fontSize: 11.5, fontFamily: "Inter, sans-serif" },
          axisTick: { show: false },
          axisLine: { lineStyle: { color: p.axis } },
        },
        series: [
          {
            type: "bar",
            barMaxWidth: 18,
            data: drivers.map((dr) => ({
              value: dr.log_odds_contribution,
              itemStyle: {
                color: dr.log_odds_contribution >= 0 ? p.red : p.green,
                borderRadius: dr.log_odds_contribution >= 0 ? [0, 3, 3, 0] : [3, 0, 0, 3],
              },
            })),
          },
        ],
      },
      true
    );
  }

  function renderLaborCharts() {
    const p = palette();
    const d = state.data;

    // 1. Germany Sahm Rule (ILO & BA toggle)
    const iloPts = sliceSeries(d.series.sahm_ilo);
    const baPts = sliceSeries(d.series.sahm_ba);
    const [iloDt, iloV] = latestPair(d.series.sahm_ilo);
    const [baDt, baV] = latestPair(d.series.sahm_ba);
    document.getElementById("stat-sahm").textContent =
      state.sahmMode === "ba" ? formatSigned(baV, 2, " pp") : formatSigned(iloV, 2, " pp");
    document.getElementById("stat-sahm-date").textContent =
      state.sahmMode === "ba" ? `BA ${baDt}` : `ILO ${iloDt} · BA ${formatSigned(baV, 2, " pp")}`;

    const minIso = iloPts.length ? iloPts[0][0] : "1991-01-01";
    const base = baseGridOption();
    const sahmSeries = [];

    const sahmMarkLine = {
      symbol: "none",
      silent: true,
      label: {
        fontFamily: "JetBrains Mono, monospace",
        fontSize: 10,
        position: "insideStartTop",
        backgroundColor: p.tooltipBg,
        padding: [1, 4],
        borderRadius: 2,
      },
      data: [
        { yAxis: 0.3, lineStyle: { color: p.amber, type: "dashed", width: 1.2 }, label: { formatter: "+0.30 pp DE Watch", color: p.amber } },
        { yAxis: 0.5, lineStyle: { color: p.red, type: "dashed", width: 1.4 }, label: { formatter: "+0.50 pp Sahm Trigger", color: p.red } },
      ],
    };

    if (state.sahmMode === "both" || state.sahmMode === "ilo") {
      sahmSeries.push({
        name: "Sahm Rule — Eurostat ILO (pp)",
        type: "line",
        showSymbol: false,
        data: iloPts,
        lineStyle: { color: p.blue, width: 2.2 },
        areaStyle: state.sahmMode === "ilo" ? { color: p.areaBlue } : undefined,
        markArea: buildRecessionMarkArea(minIso),
        markLine: sahmMarkLine,
      });
    }
    if (state.sahmMode === "both" || state.sahmMode === "ba") {
      sahmSeries.push({
        name: "Sahm Rule — BA Registered (pp, ~1m faster)",
        type: "line",
        showSymbol: false,
        data: baPts,
        lineStyle: { color: p.teal, width: 1.9 },
        areaStyle: state.sahmMode === "ba" ? { color: p.areaBlue } : undefined,
        markArea: state.sahmMode === "ba" ? buildRecessionMarkArea(minIso) : undefined,
        markLine: state.sahmMode === "ba" ? sahmMarkLine : undefined,
      });
    }

    getOrCreateChart("chart-sahm").setOption(
      {
        ...base,
        yAxis: {
          ...base.yAxis,
          axisLabel: { ...base.yAxis.axisLabel, formatter: (v) => `${v >= 0 ? "+" : ""}${v.toFixed(1)}` },
        },
        series: sahmSeries,
      },
      true
    );

    // 2. Unemployment Rates + Kurzarbeit (dual axis)
    const uIlo = sliceSeries(d.series.unemployment_ilo);
    const uBa = sliceSeries(d.series.unemployment_ba);
    const kurz = sliceSeries(d.series.kurzarbeit).map(([dt, v]) => [dt, Number((v / 1000).toFixed(1))]);
    const [uBaDt, uBaV] = latestPair(d.series.unemployment_ba);
    const [, uIloV] = latestPair(d.series.unemployment_ilo);
    document.getElementById("stat-unemp").textContent = `BA ${uBaV.toFixed(1)}% · ILO ${uIloV.toFixed(1)}%`;
    document.getElementById("stat-unemp-date").textContent = uBaDt;

    const minLaborIso = uIlo.length ? uIlo[0][0] : "1991-01-01";
    getOrCreateChart("chart-labor-hard").setOption(
      {
        ...base,
        grid: { left: 46, right: 54, top: 38, bottom: 28 },
        yAxis: [
          {
            ...base.yAxis,
            axisLabel: { ...base.yAxis.axisLabel, formatter: "{value}%" },
          },
          {
            ...base.yAxis,
            axisLabel: { ...base.yAxis.axisLabel, formatter: "{value}k" },
            splitLine: { show: false },
          },
        ],
        series: [
          {
            name: "BA Registered (%)",
            type: "line",
            showSymbol: false,
            data: uBa,
            lineStyle: { color: p.blue, width: 2 },
            markArea: buildRecessionMarkArea(minLaborIso),
          },
          {
            name: "ILO Harmonised (%)",
            type: "line",
            showSymbol: false,
            data: uIlo,
            lineStyle: { color: p.teal, width: 2 },
          },
          {
            name: "Kurzarbeit (k, rhs)",
            type: "bar",
            yAxisIndex: 1,
            data: kurz,
            itemStyle: { color: p.amber, opacity: 0.45 },
          },
        ],
      },
      true
    );

    // 3. Employment Expectations (EEI) & Labour Hoarding (LHI)
    const eeiPts = sliceSeries(d.series.employment_expectations);
    const lhiPts = sliceSeries(d.series.labour_hoarding);
    const [eeiDt, eeiV] = latestPair(d.series.employment_expectations);
    const [, lhiV] = latestPair(d.series.labour_hoarding);
    document.getElementById("stat-eei").textContent = `EEI ${eeiV.toFixed(1)} · LHI ${lhiV.toFixed(1)}%`;
    document.getElementById("stat-eei-date").textContent = eeiDt;

    const minEeiIso = eeiPts.length ? eeiPts[0][0] : "1980-01-01";
    getOrCreateChart("chart-labor-soft").setOption(
      {
        ...base,
        grid: { left: 46, right: 48, top: 38, bottom: 28 },
        yAxis: [
          { ...base.yAxis },
          {
            ...base.yAxis,
            axisLabel: { ...base.yAxis.axisLabel, formatter: "{value}%" },
            splitLine: { show: false },
          },
        ],
        series: [
          {
            name: "Employment Expectations (EEI)",
            type: "line",
            showSymbol: false,
            data: eeiPts,
            lineStyle: { color: p.blue, width: 2 },
            markArea: buildRecessionMarkArea(minEeiIso),
            markLine: {
              symbol: "none",
              silent: true,
              data: [{ yAxis: 100, lineStyle: { color: p.muted, type: "dashed", width: 1 }, label: { show: false } }],
            },
          },
          {
            name: "Labour Hoarding (%, rhs)",
            type: "line",
            yAxisIndex: 1,
            showSymbol: false,
            data: lhiPts,
            lineStyle: { color: p.red, width: 1.8 },
          },
        ],
      },
      true
    );
  }

  function renderFinancialCharts() {
    const p = palette();
    const d = state.data;
    const base = baseGridOption();

    // 1. Bund Yield Curve
    const spPts = sliceSeries(d.series.yield_spread_10y_2y);
    const y10Pts = sliceSeries(d.series.bund_10y);
    const y2Pts = sliceSeries(d.series.bund_2y);
    const [spDt, spV] = latestPair(d.series.yield_spread_10y_2y);
    document.getElementById("stat-spread").textContent = formatSigned(spV, 2, " pp");
    document.getElementById("stat-spread-date").textContent = spDt;

    const minIso = spPts.length ? spPts[0][0] : "1976-01-01";
    const bundChart = getOrCreateChart("chart-yield-curve");
    if (state.bundMode === "spread") {
      const invPts = spPts.map(([iso, v]) => [iso, v < 0 ? v : 0]);
      bundChart.setOption(
        {
          ...base,
          yAxis: {
            ...base.yAxis,
            axisLabel: { ...base.yAxis.axisLabel, formatter: "{value} pp" },
          },
          series: [
            {
              name: "Bund 10Y − 2Y Spread (pp)",
              type: "line",
              showSymbol: false,
              data: spPts,
              lineStyle: { color: p.blue, width: 2 },
              areaStyle: { color: p.areaBlue, origin: 0 },
              markArea: buildRecessionMarkArea(minIso),
              markLine: {
                symbol: "none",
                silent: true,
                data: [
                  {
                    yAxis: 0,
                    lineStyle: { color: p.red, type: "dashed", width: 1.3 },
                    label: {
                      formatter: "0.00 Inversion",
                      color: p.red,
                      fontSize: 10,
                      fontFamily: "JetBrains Mono, monospace",
                      position: "insideStartTop",
                      backgroundColor: p.tooltipBg,
                      padding: [1, 4],
                      borderRadius: 2,
                    },
                  },
                ],
              },
            },
            {
              name: "Inversion Zone (< 0 pp)",
              type: "line",
              showSymbol: false,
              silent: true,
              tooltip: { show: false },
              data: invPts,
              lineStyle: { width: 0 },
              areaStyle: { color: p.areaRed, origin: 0 },
            },
          ],
        },
        true
      );
    } else {
      bundChart.setOption(
        {
          ...base,
          yAxis: {
            ...base.yAxis,
            axisLabel: { ...base.yAxis.axisLabel, formatter: "{value}%" },
          },
          series: [
            {
              name: "German 10Y Bund (%)",
              type: "line",
              showSymbol: false,
              data: y10Pts,
              lineStyle: { color: p.blue, width: 2 },
              markArea: buildRecessionMarkArea(minIso),
            },
            {
              name: "German 2Y Schatz (%)",
              type: "line",
              showSymbol: false,
              data: y2Pts,
              lineStyle: { color: p.amber, width: 1.8 },
            },
          ],
        },
        true
      );
    }

    // 2. Real M1 YoY vs Nominal M1 & HICP
    const realM1Pts = sliceSeries(d.series.real_m1_yoy);
    const nomM1Pts = sliceSeries(d.series.m1_nominal_yoy);
    const [rmDt, rmV] = latestPair(d.series.real_m1_yoy);
    document.getElementById("stat-realm1").textContent = formatSigned(rmV, 2, "%");
    document.getElementById("stat-realm1-date").textContent = rmDt;

    const minM1Iso = realM1Pts.length ? realM1Pts[0][0] : "1997-01-01";
    getOrCreateChart("chart-real-m1").setOption(
      {
        ...base,
        yAxis: { ...base.yAxis, axisLabel: { ...base.yAxis.axisLabel, formatter: "{value}%" } },
        series: [
          {
            name: "Real M1 YoY (%)",
            type: "line",
            showSymbol: false,
            data: realM1Pts,
            lineStyle: { color: p.blue, width: 2.2 },
            areaStyle: { color: p.areaBlue },
            markArea: buildRecessionMarkArea(minM1Iso),
            markLine: {
              symbol: "none",
              silent: true,
              data: [{ yAxis: 0, lineStyle: { color: p.red, type: "dashed", width: 1.2 }, label: { show: false } }],
            },
          },
          {
            name: "Nominal M1 YoY (%)",
            type: "line",
            showSymbol: false,
            data: nomM1Pts.filter(([iso]) => iso >= minM1Iso),
            lineStyle: { color: p.slate, width: 1.4, type: "dashed" },
          },
        ],
      },
      true
    );

    // 3. ECB Bank Lending Survey (BLS)
    const blsPts = sliceSeries(d.series.bls_monthly_anchor);
    const [blsDt, blsV] = latestPair(d.series.bls_credit_standards);
    document.getElementById("stat-bls").textContent = formatSigned(blsV, 1, "%");
    document.getElementById("stat-bls-date").textContent = blsDt;

    const minBlsIso = blsPts.length ? blsPts[0][0] : "2003-01-01";
    getOrCreateChart("chart-bls").setOption(
      {
        ...base,
        yAxis: { ...base.yAxis, axisLabel: { ...base.yAxis.axisLabel, formatter: "{value}%" } },
        series: [
          {
            name: "Net Tightening (% banks)",
            type: "bar",
            data: blsPts.map(([iso, v]) => ({
              value: [iso, v],
              itemStyle: { color: v >= 15 ? p.red : v > 0 ? p.amber : p.green },
            })),
            markArea: buildRecessionMarkArea(minBlsIso),
            markLine: {
              symbol: "none",
              silent: true,
              data: [{ yAxis: 0, lineStyle: { color: p.axis, width: 1 }, label: { show: false } }],
            },
          },
        ],
      },
      true
    );
  }

  function renderSentimentCharts() {
    const p = palette();
    const d = state.data;
    const base = baseGridOption();

    // 1. ESI & ifo Business Climate / Expectations
    const esiPts = sliceSeries(d.series.esi);
    const ifoExpPts = sliceSeries(d.series.ifo_expectations);
    const ifoCliPts = sliceSeries(d.series.ifo_climate);
    const [esiDt, esiV] = latestPair(d.series.esi);
    const [, ifoEV] = latestPair(d.series.ifo_expectations);
    document.getElementById("stat-esi").textContent = `ESI ${esiV.toFixed(1)} · ifo ${ifoEV.toFixed(1)}`;
    document.getElementById("stat-esi-date").textContent = esiDt;

    const minEsiIso = esiPts.length ? esiPts[0][0] : "1980-01-01";
    getOrCreateChart("chart-sentiment-biz").setOption(
      {
        ...base,
        series: [
          {
            name: "Eurostat ESI (avg=100)",
            type: "line",
            showSymbol: false,
            data: esiPts,
            lineStyle: { color: p.blue, width: 2 },
            markArea: buildRecessionMarkArea(minEsiIso),
            markLine: {
              symbol: "none",
              silent: true,
              data: [{ yAxis: 100, lineStyle: { color: p.muted, type: "dashed", width: 1 }, label: { show: false } }],
            },
          },
          {
            name: "ifo Expectations (2015=100)",
            type: "line",
            showSymbol: false,
            data: ifoExpPts,
            lineStyle: { color: p.red, width: 1.8 },
          },
          {
            name: "ifo Business Climate",
            type: "line",
            showSymbol: false,
            data: ifoCliPts,
            lineStyle: { color: p.teal, width: 1.5, type: "dashed" },
          },
        ],
      },
      true
    );

    // 2. Industrial & Consumer Confidence Balances
    const indPts = sliceSeries(d.series.industrial_confidence);
    const conPts = sliceSeries(d.series.consumer_confidence);
    const [cDt, cV] = latestPair(d.series.consumer_confidence);
    const [, iV] = latestPair(d.series.industrial_confidence);
    document.getElementById("stat-cons").textContent = `Ind ${formatSigned(iV, 1)} · Cons ${formatSigned(cV, 1)}`;
    document.getElementById("stat-cons-date").textContent = cDt;

    const minIndIso = indPts.length ? indPts[0][0] : "1980-01-01";
    getOrCreateChart("chart-sentiment-bal").setOption(
      {
        ...base,
        series: [
          {
            name: "Industrial Confidence",
            type: "line",
            showSymbol: false,
            data: indPts,
            lineStyle: { color: p.blue, width: 2 },
            markArea: buildRecessionMarkArea(minIndIso),
            markLine: {
              symbol: "none",
              silent: true,
              data: [{ yAxis: 0, lineStyle: { color: p.muted, type: "dashed", width: 1 }, label: { show: false } }],
            },
          },
          {
            name: "Consumer Confidence",
            type: "line",
            showSymbol: false,
            data: conPts,
            lineStyle: { color: p.amber, width: 1.9 },
          },
        ],
      },
      true
    );
  }

  function renderRealEconomyCharts() {
    const p = palette();
    const d = state.data;
    const base = baseGridOption();

    // 1. Manufacturing New Orders (Total & Foreign YoY %)
    const totPts = sliceSeries(d.series.mfg_orders_yoy);
    const forPts = sliceSeries(d.series.mfg_orders_foreign_yoy);
    const [oDt, oV] = latestPair(d.series.mfg_orders_yoy);
    document.getElementById("stat-orders").textContent = formatSigned(oV, 2, "%");
    document.getElementById("stat-orders-date").textContent = oDt;

    const minOrdIso = totPts.length ? totPts[0][0] : "1992-01-01";
    getOrCreateChart("chart-orders").setOption(
      {
        ...base,
        yAxis: { ...base.yAxis, axisLabel: { ...base.yAxis.axisLabel, formatter: "{value}%" } },
        series: [
          {
            name: "Total Orders YoY (%)",
            type: "line",
            showSymbol: false,
            data: totPts,
            lineStyle: { color: p.blue, width: 2 },
            markArea: buildRecessionMarkArea(minOrdIso),
            markLine: {
              symbol: "none",
              silent: true,
              data: [{ yAxis: 0, lineStyle: { color: p.red, type: "dashed", width: 1.1 }, label: { show: false } }],
            },
          },
          {
            name: "Foreign Orders YoY (%)",
            type: "line",
            showSymbol: false,
            data: forPts,
            lineStyle: { color: p.teal, width: 1.5, type: "dashed" },
          },
        ],
      },
      true
    );

    // 2. Industrial Production & Building Permits (YoY %)
    const ipPts = sliceSeries(d.series.industrial_prod_yoy);
    const bpPts = sliceSeries(d.series.building_permits_yoy);
    const [ipDt, ipV] = latestPair(d.series.industrial_prod_yoy);
    const [, bpV] = latestPair(d.series.building_permits_yoy);
    document.getElementById("stat-indprod").textContent = `IP ${formatSigned(ipV, 1, "%")} · Permits ${formatSigned(bpV, 1, "%")}`;
    document.getElementById("stat-indprod-date").textContent = ipDt;

    const minIpIso = ipPts.length ? ipPts[0][0] : "1992-01-01";
    getOrCreateChart("chart-indprod").setOption(
      {
        ...base,
        yAxis: { ...base.yAxis, axisLabel: { ...base.yAxis.axisLabel, formatter: "{value}%" } },
        series: [
          {
            name: "Industrial Production YoY (%)",
            type: "line",
            showSymbol: false,
            data: ipPts,
            lineStyle: { color: p.blue, width: 2 },
            markArea: buildRecessionMarkArea(minIpIso),
            markLine: {
              symbol: "none",
              silent: true,
              data: [{ yAxis: 0, lineStyle: { color: p.red, type: "dashed", width: 1.1 }, label: { show: false } }],
            },
          },
          {
            name: "Building Permits YoY (%)",
            type: "line",
            showSymbol: false,
            data: bpPts,
            lineStyle: { color: p.amber, width: 1.7 },
          },
        ],
      },
      true
    );
  }

  function renderCompositeAndGdpCharts() {
    const p = palette();
    const d = state.data;
    const base = baseGridOption();

    // 1. OECD CLI (50 Years)
    const cliPts = sliceSeries(d.series.oecd_cli);
    const [cliDt, cliV] = latestPair(d.series.oecd_cli);
    document.getElementById("stat-cli").textContent = cliV.toFixed(2);
    document.getElementById("stat-cli-date").textContent = cliDt;

    const minCliIso = cliPts.length ? cliPts[0][0] : "1976-01-01";
    getOrCreateChart("chart-cli").setOption(
      {
        ...base,
        series: [
          {
            name: "OECD CLI (Trend = 100)",
            type: "line",
            showSymbol: false,
            data: cliPts,
            lineStyle: { color: p.blue, width: 2 },
            areaStyle: { color: p.areaBlue },
            markArea: buildRecessionMarkArea(minCliIso),
            markLine: {
              symbol: "none",
              silent: true,
              data: [
                {
                  yAxis: 100,
                  lineStyle: { color: p.red, type: "dashed", width: 1.2 },
                  label: {
                    formatter: "100.0 Trend",
                    color: p.red,
                    fontSize: 10,
                    fontFamily: "JetBrains Mono, monospace",
                    position: "insideStartTop",
                    backgroundColor: p.tooltipBg,
                    padding: [1, 4],
                    borderRadius: 2,
                  },
                },
              ],
            },
          },
        ],
      },
      true
    );

    // 2. Bundesbank WAI (Weekly, 2020–present)
    const waiPts = sliceSeries(d.series.wai_iso, Math.min(state.horizonYears, 10));
    const waiNegPts = waiPts.map(([iso, v]) => [iso, v < 0 ? v : 0]);
    const [waiWeek, waiV] = latestPair(d.series.wai);
    document.getElementById("stat-wai").textContent = formatSigned(waiV, 2);
    document.getElementById("stat-wai-date").textContent = waiWeek;

    const minWaiIso = waiPts.length ? waiPts[0][0] : "2020-01-01";
    getOrCreateChart("chart-wai").setOption(
      {
        ...base,
        series: [
          {
            name: "Weekly Activity Index (WAI)",
            type: "line",
            showSymbol: false,
            data: waiPts,
            lineStyle: { color: p.teal, width: 2 },
            areaStyle: { color: p.areaBlue, origin: 0 },
            markArea: buildRecessionMarkArea(minWaiIso),
            markLine: {
              symbol: "none",
              silent: true,
              data: [{ yAxis: 0, lineStyle: { color: p.muted, type: "dashed", width: 1 }, label: { show: false } }],
            },
          },
          {
            name: "Contraction (< 0)",
            type: "line",
            showSymbol: false,
            silent: true,
            tooltip: { show: false },
            data: waiNegPts,
            lineStyle: { width: 0 },
            areaStyle: { color: p.areaRed, origin: 0 },
          },
        ],
      },
      true
    );

    // 3. 50-Year Quarterly Real GDP QoQ %
    const gdpPts = sliceSeries(d.series.gdp_qoq_monthly_anchor);
    const [gdpQ, gdpV] = latestPair(d.series.gdp_qoq);
    document.getElementById("stat-gdp").textContent = formatSigned(gdpV, 2, "% QoQ");
    document.getElementById("stat-gdp-date").textContent = gdpQ;

    const minGdpIso = gdpPts.length ? gdpPts[0][0] : "1976-01-01";
    getOrCreateChart("chart-gdp").setOption(
      {
        ...base,
        yAxis: { ...base.yAxis, axisLabel: { ...base.yAxis.axisLabel, formatter: "{value}%" } },
        series: [
          {
            name: "Real GDP QoQ (%)",
            type: "bar",
            barMaxWidth: 10,
            data: gdpPts.map(([iso, v]) => ({
              value: [iso, v],
              itemStyle: { color: v < 0 ? p.red : p.blue },
            })),
            markArea: buildRecessionMarkArea(minGdpIso),
            markLine: {
              symbol: "none",
              silent: true,
              data: [{ yAxis: 0, lineStyle: { color: p.axis, width: 1 }, label: { show: false } }],
            },
          },
        ],
      },
      true
    );
  }

  function renderAllCharts() {
    const sections = [
      ["forecast", renderForecastCharts],
      ["labor", renderLaborCharts],
      ["financial", renderFinancialCharts],
      ["sentiment", renderSentimentCharts],
      ["real", renderRealEconomyCharts],
      ["composite", renderCompositeAndGdpCharts],
    ];
    for (const [name, fn] of sections) {
      try {
        fn();
      } catch (err) {
        console.error(`Chart render error in section '${name}':`, err);
      }
    }
  }

  // -------------------------------------------------------------------------
  // Theme & Event Binding
  // -------------------------------------------------------------------------

  function applyTheme(theme) {
    state.theme = theme;
    document.documentElement.setAttribute("data-theme", theme);
    localStorage.setItem("de-macro-theme", theme);
    const btn = document.getElementById("btn-theme-toggle");
    if (btn) btn.textContent = theme === "dark" ? "Light Mode" : "Dark Mode";
    if (state.data) renderAllCharts();
  }

  function bindEvents() {
    document.getElementById("btn-theme-toggle").addEventListener("click", () => {
      applyTheme(state.theme === "dark" ? "light" : "dark");
    });

    // Global time horizon selector
    document.getElementById("horizon-group").addEventListener("click", (e) => {
      const btn = e.target.closest("button[data-years]");
      if (!btn) return;
      state.horizonYears = Number(btn.dataset.years);
      document.querySelectorAll("#horizon-group .seg-btn").forEach((b) => b.classList.toggle("active", b === btn));
      renderAllCharts();
    });

    // Recession shading toggle
    document.getElementById("chk-recessions").addEventListener("change", (e) => {
      state.shadeRecessions = e.target.checked;
      renderAllCharts();
    });

    // Sahm Rule mode toggle
    document.getElementById("sahm-mode-group").addEventListener("click", (e) => {
      const btn = e.target.closest("button[data-mode]");
      if (!btn) return;
      state.sahmMode = btn.dataset.mode;
      document.querySelectorAll("#sahm-mode-group .seg-btn").forEach((b) => b.classList.toggle("active", b === btn));
      renderLaborCharts();
    });

    // Bund yield curve toggle
    document.getElementById("bund-mode-group").addEventListener("click", (e) => {
      const btn = e.target.closest("button[data-mode]");
      if (!btn) return;
      state.bundMode = btn.dataset.mode;
      document.querySelectorAll("#bund-mode-group .seg-btn").forEach((b) => b.classList.toggle("active", b === btn));
      renderFinancialCharts();
    });

    // Scorecard filters
    document.getElementById("pillar-filters").addEventListener("click", (e) => {
      const btn = e.target.closest("button[data-pillar]");
      if (!btn) return;
      state.pillarFilter = btn.dataset.pillar;
      document.querySelectorAll("#pillar-filters .filter-btn").forEach((b) => b.classList.toggle("active", b === btn));
      renderScorecard();
    });

    document.getElementById("chk-stress-only").addEventListener("change", (e) => {
      state.stressOnly = e.target.checked;
      renderScorecard();
    });

    // Smooth resize handling
    let resizeTimer;
    window.addEventListener("resize", () => {
      clearTimeout(resizeTimer);
      resizeTimer = setTimeout(() => {
        Object.values(state.charts).forEach((ch) => ch && ch.resize());
      }, 120);
    });

    // Scroll spy for sticky navigation links
    const navLinks = Array.from(document.querySelectorAll(".nav-link"));
    const sections = navLinks.map((a) => document.querySelector(a.getAttribute("href"))).filter(Boolean);
    const observer = new IntersectionObserver(
      (entries) => {
        for (const entry of entries) {
          if (entry.isIntersecting) {
            const id = `#${entry.target.id}`;
            navLinks.forEach((a) => a.classList.toggle("active", a.getAttribute("href") === id));
          }
        }
      },
      { rootMargin: "-25% 0px -65% 0px" }
    );
    sections.forEach((sec) => observer.observe(sec));
  }

  // -------------------------------------------------------------------------
  // Bootstrap
  // -------------------------------------------------------------------------

  async function init() {
    applyTheme(state.theme);
    bindEvents();
    try {
      const resp = await fetch("./data/dashboard_data.json", { cache: "no-store" });
      if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
      state.data = await resp.json();

      document.getElementById("loading-state").hidden = true;
      document.getElementById("dashboard-root").hidden = false;

      renderHeaderAndKpis();
      renderScorecard();
      renderRecessionLedger();
      renderAllCharts();
    } catch (err) {
      document.getElementById("loading-state").textContent =
        `Failed to load dashboard_data.json (${err.message}). Run python3 pipeline/run_pipeline.py first.`;
    }
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", init);
  } else {
    init();
  }
})();
