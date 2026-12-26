(() => {
  "use strict";

  const form = document.getElementById("scenario-form");
  const runButton = document.getElementById("run-button");
  const compareButton = document.getElementById("compare-button");
  const resetButton = document.getElementById("reset-button");
  const emptyState = document.getElementById("empty-state");
  const results = document.getElementById("results");
  const resultState = document.getElementById("result-state");
  const metricGrid = document.getElementById("metric-grid");
  const detailMetrics = document.getElementById("detail-metrics");
  const resultMeta = document.getElementById("result-meta");
  const chart = document.getElementById("timeline-chart");
  const chartCaption = document.getElementById("chart-caption");
  const mixTotal = document.getElementById("mix-total");
  const mixFill = document.getElementById("mix-fill");
  const toast = document.getElementById("toast");
  const exportJsonButton = document.getElementById("export-json");
  const exportCsvButton = document.getElementById("export-csv");
  const comparisonResults = document.getElementById("comparison-results");
  let lastResult = null;
  let lastComparison = null;
  let toastTimer = null;

  const integerFields = new Set([
    "horizon_hours", "step_minutes", "ed_bays", "nurses", "physicians",
    "inpatient_beds", "seed"
  ]);
  const metricDefinitions = [
    ["total_arrivals", "Total arrivals", "patients"],
    ["completed_ed_encounters", "Completed ED encounters", "patients"],
    ["admission_requests", "Admission requests", "patients"],
    ["ward_admissions", "Ward admissions", "patients"],
    ["current_waiting", "Waiting at horizon", "patients"],
    ["current_boarding", "Boarding at horizon", "patients"],
    ["current_in_treatment", "In treatment at horizon", "patients"],
    ["current_inpatient", "Inpatients at horizon", "patients"],
    ["average_wait_minutes", "Average wait", "minutes"],
    ["p95_wait_minutes", "95th percentile wait", "minutes"],
    ["max_wait_minutes", "Maximum wait", "minutes"],
    ["peak_ed_occupancy", "Peak ED occupancy", "bays"],
    ["ed_bay_utilization_pct", "ED bay utilisation", "%"],
    ["nurse_utilization_pct", "Nurse utilisation", "%"],
    ["physician_utilization_pct", "Physician utilisation", "%"],
    ["inpatient_bed_utilization_pct", "Ward bed utilisation", "%"]
  ];
  const kpis = [
    ["total_arrivals", "Total arrivals", "patients"],
    ["completed_ed_encounters", "ED encounters completed", "patients"],
    ["average_wait_minutes", "Average wait", "minutes"],
    ["current_boarding", "Boarding at horizon", "patients"],
    ["peak_ed_occupancy", "Peak ED occupancy", "bays"],
    ["ed_bay_utilization_pct", "ED bay utilisation", "%"],
    ["inpatient_bed_utilization_pct", "Ward bed utilisation", "%"],
    ["current_waiting", "Waiting at horizon", "patients"]
  ];

  function showToast(message) {
    toast.textContent = message;
    toast.classList.add("show");
    window.clearTimeout(toastTimer);
    toastTimer = window.setTimeout(() => toast.classList.remove("show"), 3200);
  }

  function setBusy(isBusy) {
    runButton.disabled = isBusy;
    compareButton.disabled = isBusy;
    runButton.querySelector("span:first-child").textContent = isBusy ? "Running engine…" : "Run simulation";
    compareButton.firstChild.textContent = isBusy ? "Running comparison…" : "Run comparison ";
    resultState.textContent = isBusy ? "PROCESSING" : (lastResult ? "RESULT AVAILABLE" : "AWAITING RUN");
  }

  function readConfig() {
    const raw = Object.fromEntries(new FormData(form).entries());
    const replications = Number(raw.replications);
    delete raw.replications;
    const config = {};
    for (const [key, value] of Object.entries(raw)) {
      config[key] = integerFields.has(key) ? Number.parseInt(value, 10) : (
        key === "arrival_profile" ? value : Number(value)
      );
    }
    return { config, replications };
  }

  function format(value, digits = 1) {
    if (value === null || value === undefined || !Number.isFinite(Number(value))) return "—";
    return Number(value).toLocaleString(undefined, { maximumFractionDigits: digits });
  }

  function metricSource(result) {
    return result.mode === "monte_carlo" ? result.monte_carlo.metrics : result.summary;
  }

  function metricValue(result, key) {
    const entry = metricSource(result)?.[key];
    if (entry === undefined || entry === null) return null;
    return typeof entry === "object" ? entry.mean : entry;
  }

  function metricInterval(result, key) {
    if (result.mode !== "monte_carlo") return "";
    const metric = result.monte_carlo.metrics[key];
    if (!metric) return "";
    return "95% CI " + format(metric.confidence_interval_95_lower) + "–" + format(metric.confidence_interval_95_upper);
  }

  function addMetricCard(key, label, unit) {
    const card = document.createElement("div");
    card.className = "metric-card";
    const name = document.createElement("span");
    name.className = "metric-label";
    name.textContent = label;
    const value = document.createElement("strong");
    value.className = "metric-value";
    value.textContent = format(metricValue(lastResult, key));
    const suffix = document.createElement("span");
    suffix.className = "metric-unit";
    suffix.textContent = unit;
    card.append(name, value, suffix);
    const intervalText = metricInterval(lastResult, key);
    if (intervalText) {
      const interval = document.createElement("span");
      interval.className = "metric-interval";
      interval.textContent = intervalText;
      card.append(interval);
    }
    metricGrid.append(card);
  }

  function renderDetails(result) {
    detailMetrics.replaceChildren();
    for (const [key, label, unit] of metricDefinitions) {
      const tr = document.createElement("tr");
      const name = document.createElement("td");
      name.textContent = label;
      const value = document.createElement("td");
      value.textContent = format(metricValue(result, key));
      const unitCell = document.createElement("td");
      unitCell.textContent = unit;
      tr.append(name, value, unitCell);
      detailMetrics.append(tr);
    }
  }

  function svgElement(tag, attributes = {}) {
    const node = document.createElementNS("http://www.w3.org/2000/svg", tag);
    for (const [key, value] of Object.entries(attributes)) node.setAttribute(key, String(value));
    return node;
  }

  function renderTimeline(points) {
    chart.replaceChildren();
    if (!Array.isArray(points) || points.length === 0) {
      const empty = svgElement("text", { x: 380, y: 125, "text-anchor": "middle", class: "chart-axis-label" });
      empty.textContent = "No timeline samples returned";
      chart.append(empty);
      return;
    }
    const width = 760, height = 260, left = 48, right = 18, top = 12, bottom = 34;
    const plotWidth = width - left - right, plotHeight = height - top - bottom;
    const series = [
      ["waiting", "waiting"], ["in_treatment", "treatment"],
      ["boarding", "boarding"], ["inpatient", "inpatient"]
    ];
    const maxValue = Math.max(1, ...points.flatMap(point => series.map(([key]) => Number(point[key]) || 0)));
    const yMaximum = Math.ceil(maxValue / 5) * 5 || 5;
    const xAt = index => left + (points.length <= 1 ? 0 : index / (points.length - 1)) * plotWidth;
    const yAt = value => top + plotHeight - (value / yMaximum) * plotHeight;

    for (let tick = 0; tick <= 4; tick += 1) {
      const value = yMaximum * tick / 4;
      const y = yAt(value);
      chart.append(svgElement("line", { x1: left, x2: width - right, y1: y, y2: y, class: "chart-grid" }));
      const label = svgElement("text", { x: left - 9, y: y + 3, "text-anchor": "end", class: "chart-axis-label" });
      label.textContent = format(value, 0);
      chart.append(label);
    }
    const firstMinute = Number(points[0].minute) || 0;
    const lastMinute = Number(points[points.length - 1].minute) || 0;
    for (let tick = 0; tick <= 4; tick += 1) {
      const x = left + plotWidth * tick / 4;
      const label = svgElement("text", { x, y: height - 9, "text-anchor": "middle", class: "chart-axis-label" });
      label.textContent = format((firstMinute + (lastMinute - firstMinute) * tick / 4) / 60, 0) + "h";
      chart.append(label);
    }
    for (const [key, className] of series) {
      const pathData = points.map((point, index) => (index === 0 ? "M" : "L") + " " + xAt(index).toFixed(2) + " " + yAt(Number(point[key]) || 0).toFixed(2)).join(" ");
      chart.append(svgElement("path", { d: pathData, class: "chart-series " + className }));
    }
  }

  function renderResult(result) {
    lastResult = result;
    emptyState.hidden = true;
    results.hidden = false;
    resultState.textContent = result.mode === "monte_carlo" ? "MONTE CARLO" : "SINGLE RUN";
    metricGrid.replaceChildren();
    for (const [key, label, unit] of kpis) addMetricCard(key, label, unit);
    const scenario = result.scenario;
    resultMeta.textContent = scenario.horizon_hours + " hours · " + scenario.arrival_profile + " demand · seed " + scenario.seed + " · " + scenario.replications + " replication" + (scenario.replications === 1 ? "" : "s");
    chartCaption.textContent = result.mode === "monte_carlo"
      ? "Timeline shown for the first replication; cards show Monte Carlo estimates."
      : "Patient-state counts at each simulation time step.";
    renderTimeline(result.timeline);
    renderDetails(result);
    exportJsonButton.disabled = false;
    exportCsvButton.disabled = false;
    showToast("Simulation completed successfully.");
  }

  function downloadFile(filename, content, type) {
    const url = URL.createObjectURL(new Blob([content], { type }));
    const link = document.createElement("a");
    link.href = url;
    link.download = filename;
    document.body.append(link);
    link.click();
    link.remove();
    window.setTimeout(() => URL.revokeObjectURL(url), 1000);
  }

  function exportTimelineCsv(result) {
    const columns = [
      "minute", "expected_arrivals_per_hour", "waiting", "in_treatment",
      "boarding", "inpatient", "ed_occupied", "nurses_in_use", "physicians_in_use"
    ];
    const rows = [columns.join(",")];
    for (const point of result.timeline) rows.push(columns.map(key => point[key]).join(","));
    downloadFile("hecs-timeline.csv", rows.join("\r\n") + "\r\n", "text/csv;charset=utf-8");
  }

  function renderComparison(data) {
    lastComparison = data;
    const baseline = data.baseline.result;
    const variant = data.variant.result;
    const selected = document.getElementById("compare-parameter").selectedOptions[0].textContent;
    const requested = Number(data.change_percent_requested);
    const actualBase = baseline.scenario[data.parameter];
    const actualVariant = variant.scenario[data.parameter];
    const differencePercent = actualBase === 0 ? null : ((actualVariant - actualBase) / actualBase) * 100;
    const summary = document.getElementById("comparison-summary");
    const actualChangeText = differencePercent === null ? "no percentage baseline" : ((differencePercent >= 0 ? "+" : "") + format(differencePercent, 1) + "% actual change");
    summary.textContent = selected + ": " + format(actualBase, 2) + " → " + format(actualVariant, 2) + " (" + actualChangeText + ").";
    const table = document.getElementById("comparison-table");
    table.replaceChildren();
    const compareRows = [
      ["Total arrivals", "total_arrivals", "patients"],
      ["Average wait", "average_wait_minutes", "minutes"],
      ["Waiting at horizon", "current_waiting", "patients"],
      ["Boarding at horizon", "current_boarding", "patients"],
      ["ED bay utilisation", "ed_bay_utilization_pct", "%"],
      ["Ward bed utilisation", "inpatient_bed_utilization_pct", "%"]
    ];
    for (const [label, key, unit] of compareRows) {
      const a = metricValue(baseline, key);
      const b = metricValue(variant, key);
      const diff = b - a;
      const tr = document.createElement("tr");
      for (const value of [label, format(a), format(b), (diff >= 0 ? "+" : "") + format(diff) + " " + unit]) {
        const td = document.createElement("td");
        td.textContent = value;
        tr.append(td);
      }
      table.append(tr);
    }
    document.getElementById("comparison-footnote").textContent =
      data.note + " Requested adjustment: " + (requested >= 0 ? "+" : "") + format(requested, 1) + "%.";
    comparisonResults.hidden = false;
    showToast("Scenario comparison completed.");
  }

  async function postJson(path, payload) {
    const response = await fetch(path, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload)
    });
    let data;
    try { data = await response.json(); }
    catch { throw new Error("The local service returned an unreadable response."); }
    if (!response.ok) throw new Error(data.error || ("Request failed (" + response.status + ")."));
    return data;
  }

  form.addEventListener("submit", async event => {
    event.preventDefault();
    if (!form.reportValidity()) return;
    const { config, replications } = readConfig();
    setBusy(true);
    try {
      const result = await postJson("/api/run", { config, replications });
      renderResult(result);
    } catch (error) {
      showToast(error.message || "Simulation failed.");
      resultState.textContent = "RUN FAILED";
    } finally {
      setBusy(false);
    }
  });

  compareButton.addEventListener("click", async () => {
    if (!form.reportValidity()) return;
    const { config, replications } = readConfig();
    const parameter = document.getElementById("compare-parameter").value;
    const changePercent = Number(document.getElementById("compare-percent").value);
    if (!Number.isFinite(changePercent) || changePercent < -80 || changePercent > 200) {
      showToast("Change amount must be between -80% and 200%.");
      return;
    }
    setBusy(true);
    try {
      const data = await postJson("/api/compare", {
        config, replications, parameter, change_percent: changePercent
      });
      renderComparison(data);
    } catch (error) {
      showToast(error.message || "Scenario comparison failed.");
    } finally {
      setBusy(false);
    }
  });

  resetButton.addEventListener("click", () => {
    form.reset();
    updateMixMeter();
    showToast("Scenario inputs reset to defaults.");
  });

  function updateMixMeter() {
    const data = new FormData(form);
    const total = ["critical_share", "urgent_share", "standard_share"]
      .map(key => Number(data.get(key)) || 0).reduce((sum, value) => sum + value, 0);
    mixTotal.textContent = (total * 100).toFixed(1) + "%";
    mixTotal.style.color = Math.abs(total - 1) <= 1e-9 ? "var(--cyan)" : "var(--amber)";
    mixFill.style.width = Math.max(0, Math.min(100, total * 100)) + "%";
  }

  form.addEventListener("input", event => {
    if (["critical_share", "urgent_share", "standard_share"].includes(event.target.name)) updateMixMeter();
  });

  exportJsonButton.addEventListener("click", () => {
    if (lastResult) downloadFile("hecs-result.json", JSON.stringify(lastResult, null, 2), "application/json");
  });
  exportCsvButton.addEventListener("click", () => {
    if (lastResult) exportTimelineCsv(lastResult);
  });
  document.getElementById("export-comparison").addEventListener("click", () => {
    if (lastComparison) downloadFile("hecs-scenario-comparison.json", JSON.stringify(lastComparison, null, 2), "application/json");
  });

  fetch("/api/health").then(response => response.json()).then(data => {
    if (data.status !== "ok") throw new Error("Local engine unavailable.");
  }).catch(() => showToast("Could not confirm local service health. Check the terminal running HECS."));

  updateMixMeter();
})();
