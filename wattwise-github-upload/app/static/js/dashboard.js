/* WattWise Dashboard — Interactive Chart.js Visualizations & Quick Logger */

let dailyChartInstance = null;
let monthlyChartInstance = null;
let applianceChartInstance = null;
let currentDailyMetric = "kwh";
let currentAppMode = "doughnut";

const PALETTE = [
  "#22D3EE",
  "#3B82F6",
  "#10B981",
  "#818CF8",
  "#F59E0B",
  "#F472B6",
  "#38BDF8",
  "#34D399",
  "#A78BFA",
  "#FB7185",
];

function chartBaseOptions() {
  return {
    responsive: true,
    maintainAspectRatio: false,
    plugins: {
      legend: {
        labels: { color: "#94A3B8", font: { family: "Inter, sans-serif", size: 12 } },
      },
      tooltip: {
        backgroundColor: "rgba(10, 18, 37, 0.95)",
        titleColor: "#F8FAFC",
        bodyColor: "#CBD5E1",
        borderColor: "rgba(34, 211, 238, 0.35)",
        borderWidth: 1,
        padding: 11,
        cornerRadius: 10,
      },
    },
  };
}

function renderDailyChart(metric = "kwh") {
  const ctx = document.getElementById("dailyLineChart");
  if (!ctx || !window.WATTWISE_DASHBOARD) return;

  const { charts, symbol, ratePerKwh } = window.WATTWISE_DASHBOARD;
  const daily = charts.daily;
  const isCost = metric === "cost";
  const series = isCost ? daily.cost : daily.kwh;
  const budgetLine = isCost
    ? Number((daily.budget_daily * ratePerKwh).toFixed(2))
    : daily.budget_daily;

  if (dailyChartInstance) dailyChartInstance.destroy();

  const canvasCtx = ctx.getContext("2d");
  const grad = canvasCtx.createLinearGradient(0, 0, 0, 280);
  grad.addColorStop(0, isCost ? "rgba(16, 185, 129, 0.36)" : "rgba(34, 211, 238, 0.36)");
  grad.addColorStop(1, "rgba(6, 11, 24, 0.0)");

  const base = chartBaseOptions();
  dailyChartInstance = new Chart(ctx, {
    type: "line",
    data: {
      labels: daily.labels,
      datasets: [
        {
          label: isCost ? `Daily Cost (${symbol})` : "Daily Consumption (kWh)",
          data: series,
          borderColor: isCost ? "#34D399" : "#22D3EE",
          backgroundColor: grad,
          borderWidth: 2.4,
          fill: true,
          tension: 0.35,
          pointRadius: 2.5,
          pointHoverRadius: 6,
          pointBackgroundColor: isCost ? "#34D399" : "#22D3EE",
        },
        {
          label: isCost ? `Daily Budget (${symbol}${budgetLine})` : `Daily Pace (${budgetLine} kWh)`,
          data: daily.labels.map(() => budgetLine),
          borderColor: "rgba(148, 163, 184, 0.45)",
          borderDash: [6, 6],
          borderWidth: 1.5,
          pointRadius: 0,
          fill: false,
        },
      ],
    },
    options: {
      ...base,
      interaction: { mode: "index", intersect: false },
      scales: {
        x: {
          grid: { color: "rgba(148, 163, 184, 0.06)" },
          ticks: { color: "#64748B", maxTicksLimit: 10 },
        },
        y: {
          beginAtZero: true,
          grid: { color: "rgba(148, 163, 184, 0.08)" },
          ticks: {
            color: "#94A3B8",
            callback: (val) => (isCost ? `${symbol}${val}` : `${val} kWh`),
          },
        },
      },
    },
  });
}

function renderMonthlyChart() {
  const ctx = document.getElementById("monthlyBarChart");
  if (!ctx || !window.WATTWISE_DASHBOARD) return;

  const { charts, symbol } = window.WATTWISE_DASHBOARD;
  const monthly = charts.monthly;

  if (monthlyChartInstance) monthlyChartInstance.destroy();

  const base = chartBaseOptions();
  monthlyChartInstance = new Chart(ctx, {
    type: "bar",
    data: {
      labels: monthly.labels,
      datasets: [
        {
          label: "Monthly kWh",
          data: monthly.kwh,
          backgroundColor: monthly.labels.map((_, idx) =>
            idx === monthly.labels.length - 1 ? "rgba(34, 211, 238, 0.85)" : "rgba(59, 130, 246, 0.65)"
          ),
          borderRadius: 8,
          borderSkipped: false,
        },
      ],
    },
    options: {
      ...base,
      plugins: {
        ...base.plugins,
        tooltip: {
          ...base.plugins.tooltip,
          callbacks: {
            afterLabel: (context) => {
              const bill = monthly.bills[context.dataIndex] ?? 0;
              return `Est. Bill: ${symbol}${bill.toFixed(2)}`;
            },
          },
        },
      },
      scales: {
        x: { grid: { display: false }, ticks: { color: "#94A3B8" } },
        y: {
          beginAtZero: true,
          grid: { color: "rgba(148, 163, 184, 0.08)" },
          ticks: { color: "#94A3B8", callback: (v) => `${v} kWh` },
        },
      },
    },
  });
}

function renderApplianceChart(mode = "doughnut") {
  const ctx = document.getElementById("applianceChart");
  if (!ctx || !window.WATTWISE_DASHBOARD) return;

  const { charts } = window.WATTWISE_DASHBOARD;
  const app = charts.appliance;

  if (applianceChartInstance) applianceChartInstance.destroy();

  const labels = app.labels.length ? app.labels : ["No Usage Logged"];
  const values = app.kwh.length ? app.kwh : [0.01];
  const colors = labels.map((_, i) => (app.labels.length ? PALETTE[i % PALETTE.length] : "rgba(148,163,184,0.2)"));

  const base = chartBaseOptions();
  if (mode === "bar") {
    applianceChartInstance = new Chart(ctx, {
      type: "bar",
      data: {
        labels,
        datasets: [
          {
            label: "kWh Consumed",
            data: app.kwh.length ? app.kwh : [0],
            backgroundColor: colors,
            borderRadius: 6,
          },
        ],
      },
      options: {
        ...base,
        indexAxis: "y",
        plugins: { ...base.plugins, legend: { display: false } },
        scales: {
          x: {
            beginAtZero: true,
            grid: { color: "rgba(148, 163, 184, 0.08)" },
            ticks: { color: "#94A3B8" },
          },
          y: { grid: { display: false }, ticks: { color: "#CBD5E1", font: { size: 11 } } },
        },
      },
    });
  } else {
    applianceChartInstance = new Chart(ctx, {
      type: "doughnut",
      data: {
        labels,
        datasets: [
          {
            data: values,
            backgroundColor: colors,
            borderColor: "#0B1325",
            borderWidth: 2.5,
            hoverOffset: 6,
          },
        ],
      },
      options: {
        ...base,
        cutout: "66%",
        plugins: {
          ...base.plugins,
          legend: {
            position: "bottom",
            labels: { color: "#94A3B8", boxWidth: 11, padding: 12, font: { size: 11 } },
          },
        },
      },
    });
  }
}

function switchDailyMetric(metric) {
  currentDailyMetric = metric;
  document.getElementById("btnDailyKwh")?.classList.toggle("active", metric === "kwh");
  document.getElementById("btnDailyCost")?.classList.toggle("active", metric === "cost");
  renderDailyChart(metric);
}

function switchApplianceChart(mode) {
  currentAppMode = mode;
  document.getElementById("btnAppDoughnut")?.classList.toggle("active", mode === "doughnut");
  document.getElementById("btnAppBar")?.classList.toggle("active", mode === "bar");
  renderApplianceChart(mode);
}

function updateQuickCalc() {
  const select = document.getElementById("qlAppliance");
  const hoursEl = document.getElementById("qlHours");
  const qtyEl = document.getElementById("qlQty");
  if (!select || !hoursEl || !qtyEl || !window.WATTWISE_DASHBOARD) return;

  const opt = select.options[select.selectedIndex];
  const watts = parseFloat(opt?.dataset.watts || "0");
  const hours = parseFloat(hoursEl.value || "0");
  const qty = parseInt(qtyEl.value || "1", 10);
  const kwh = (watts * hours * qty) / 1000;
  const cost = kwh * window.WATTWISE_DASHBOARD.ratePerKwh;

  document.getElementById("qlPreviewKwh").textContent = `${kwh.toFixed(3)} kWh`;
  document.getElementById("qlPreviewCost").textContent = `${window.WATTWISE_DASHBOARD.symbol}${cost.toFixed(2)}`;
}

document.addEventListener("DOMContentLoaded", () => {
  renderDailyChart(currentDailyMetric);
  renderMonthlyChart();
  renderApplianceChart(currentAppMode);
});
