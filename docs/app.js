const fmtUsd = (n) => "$" + Math.round(n).toLocaleString("en-US");
const stageLabel = (s) => s.replace(/_/g, " ").replace(/\b\w/g, (c) => c.toUpperCase());

function renderKpis(k) {
  const cards = [
    { label: "Ending MRR", value: fmtUsd(k.mrr), sub: `+${k.mrr_mom_growth_pct}% MoM`, warn: false },
    { label: "Annualized ARR", value: fmtUsd(k.arr), sub: `Latest: ${k.latest_month}`, warn: false },
    { label: "Avg NRR", value: `${k.avg_nrr_pct}%`, sub: k.avg_nrr_pct >= 100 ? "Net expansion" : "Net contraction", warn: k.avg_nrr_pct < 100 },
    { label: "Active Paid", value: k.active_customers.toLocaleString(), sub: `ARPU ${fmtUsd(k.arpu)}`, warn: false },
    { label: "Signup → Paid", value: `${k.paid_conversion_pct}%`, sub: `${k.total_signups.toLocaleString()} signups`, warn: false },
    { label: "Latest Churn", value: `${k.latest_logo_churn_pct}%`, sub: `${k.anomalies_detected} anomalies flagged`, warn: k.anomalies_detected > 0 },
  ];
  document.getElementById("kpi-grid").innerHTML = cards
    .map(
      (c) => `
    <div class="kpi-card">
      <div class="kpi-label">${c.label}</div>
      <div class="kpi-value">${c.value}</div>
      <div class="kpi-sub ${c.warn ? "warn" : ""}">${c.sub}</div>
    </div>`
    )
    .join("");
}

function renderAnomalies(anomalies) {
  const el = document.getElementById("anomaly-banner");
  if (!anomalies.length) return;
  const spikes = anomalies.filter((a) => a.direction === "spike");
  if (!spikes.length) return;
  el.hidden = false;
  el.innerHTML = spikes
    .map(
      (a) =>
        `<strong>Churn Anomaly Detected (${a.month}):</strong> Logo churn reached <strong>${a.logo_churn_pct}%</strong> vs baseline <strong>${a.baseline_mean_pct}%</strong> (z = +${a.z_score}).`
    )
    .join(" · ");
}

function renderCharts(months) {
  const labels = months.map((m) => m.month.slice(2));
  const commonOptions = {
    responsive: true,
    maintainAspectRatio: false,
    plugins: { legend: { labels: { color: "#98a9cb", font: { size: 11 } } } },
    scales: {
      x: { ticks: { color: "#98a9cb" }, grid: { color: "rgba(36,54,91,0.45)" } },
      y: { ticks: { color: "#98a9cb", callback: (v) => "$" + (v / 1000).toFixed(0) + "k" }, grid: { color: "rgba(36,54,91,0.45)" } },
    },
  };

  new Chart(document.getElementById("mrrChart"), {
    type: "line",
    data: {
      labels,
      datasets: [
        {
          label: "Ending MRR",
          data: months.map((m) => m.ending_mrr),
          borderColor: "#38bdf8",
          backgroundColor: "rgba(56,189,248,0.16)",
          fill: true,
          tension: 0.32,
          borderWidth: 2.5,
        },
      ],
    },
    options: commonOptions,
  });

  new Chart(document.getElementById("waterfallChart"), {
    type: "bar",
    data: {
      labels,
      datasets: [
        { label: "New MRR", data: months.map((m) => m.new_mrr), backgroundColor: "#34d399" },
        { label: "Expansion MRR", data: months.map((m) => m.expansion_mrr), backgroundColor: "#38bdf8" },
        { label: "Churned MRR", data: months.map((m) => -m.churned_mrr), backgroundColor: "#fb7185" },
      ],
    },
    options: {
      ...commonOptions,
      scales: {
        x: { stacked: true, ticks: { color: "#98a9cb" }, grid: { display: false } },
        y: { stacked: true, ticks: { color: "#98a9cb", callback: (v) => "$" + (v / 1000).toFixed(0) + "k" }, grid: { color: "rgba(36,54,91,0.45)" } },
      },
    },
  });
}

function renderFunnel(stages) {
  document.getElementById("funnel-bars").innerHTML = stages
    .map(
      (s) => `
    <div class="funnel-row">
      <div class="funnel-meta">
        <span>${s.stage_order}. ${stageLabel(s.stage)}</span>
        <span>${s.users.toLocaleString()} users · step ${s.step_conv_pct}%</span>
      </div>
      <div class="bar-track">
        <div class="bar-fill" style="width:${Math.max(8, s.overall_conv_pct)}%">${s.overall_conv_pct}%</div>
      </div>
    </div>`
    )
    .join("");
}

function renderSegments(segments, dimension) {
  const rows = segments[dimension] || [];
  document.getElementById("segment-body").innerHTML = rows
    .map(
      (r) => `
    <tr>
      <td><strong>${r.group_name}</strong></td>
      <td class="mono">${r.paid_customers}</td>
      <td class="mono" style="color:${r.churn_rate_pct > 25 ? "#fb7185" : "#34d399"}">${r.churn_rate_pct.toFixed(1)}%</td>
      <td class="mono">${fmtUsd(r.avg_ltv_observed)}</td>
      <td class="mono">${fmtUsd(r.total_revenue)}</td>
    </tr>`
    )
    .join("");
}

function renderCohorts(cells) {
  const cohorts = [...new Set(cells.map((c) => c.cohort_month))].sort();
  const maxOffset = Math.max(...cells.map((c) => c.month_offset));
  const lookup = new Map(cells.map((c) => [`${c.cohort_month}|${c.month_offset}`, c]));
  const sizes = new Map(cells.filter((c) => c.month_offset === 0).map((c) => [c.cohort_month, c.cohort_size]));

  const head = `<thead><tr><th>Cohort (Size)</th>${Array.from({ length: maxOffset + 1 }, (_, i) => `<th>M${i}</th>`).join("")}</tr></thead>`;
  const bodyRows = cohorts
    .map((cm) => {
      const tds = Array.from({ length: maxOffset + 1 }, (_, offset) => {
        const cell = lookup.get(`${cm}|${offset}`);
        if (!cell) return `<td></td>`;
        const alpha = Math.max(0.14, Math.min(0.92, cell.retention_pct / 100));
        return `<td class="cohort-cell" style="background: rgba(52, 211, 153, ${alpha.toFixed(2)}); color: ${alpha > 0.55 ? "#06151c" : "#eef3ff"}">${cell.retention_pct.toFixed(0)}%</td>`;
      }).join("");
      return `<tr><td>${cm} (${sizes.get(cm) || 0})</td>${tds}</tr>`;
    })
    .join("");
  document.getElementById("cohort-table").innerHTML = head + `<tbody>${bodyRows}</tbody>`;
}

async function init() {
  const res = await fetch("data/dashboard.json");
  const data = await res.json();
  renderKpis(data.kpis);
  renderAnomalies(data.anomalies);
  renderCharts(data.mrr_waterfall);
  renderFunnel(data.funnel);
  renderCohorts(data.cohorts);

  const select = document.getElementById("dimension-select");
  renderSegments(data.segments, select.value);
  select.addEventListener("change", () => renderSegments(data.segments, select.value));
}

init();
