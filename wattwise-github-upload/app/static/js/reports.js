/* Monthly Reports Chart.js Visualizations */

document.addEventListener("DOMContentLoaded", () => {
  if (!window.WATTWISE_REPORT) return;
  const { categories, daily } = window.WATTWISE_REPORT;
  const palette = ["#22D3EE", "#3B82F6", "#10B981", "#818CF8", "#F59E0B", "#F472B6", "#38BDF8", "#34D399"];

  const catCtx = document.getElementById("reportCategoryChart");
  if (catCtx) {
    const hasCats = categories && categories.length > 0;
    new Chart(catCtx, {
      type: "doughnut",
      data: {
        labels: hasCats ? categories.map((c) => c.category) : ["No Data"],
        datasets: [
          {
            data: hasCats ? categories.map((c) => c.kwh) : [0.01],
            backgroundColor: hasCats ? categories.map((_, i) => palette[i % palette.length]) : ["rgba(148,163,184,0.2)"],
            borderColor: "#0B1325",
            borderWidth: 2,
          },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        cutout: "62%",
        plugins: {
          legend: {
            position: "right",
            labels: { color: "#94A3B8", boxWidth: 12, font: { size: 12 } },
          },
        },
      },
    });
  }

  const dailyCtx = document.getElementById("reportDailyChart");
  if (dailyCtx) {
    new Chart(dailyCtx, {
      type: "bar",
      data: {
        labels: daily.labels,
        datasets: [
          {
            label: "Daily kWh",
            data: daily.kwh,
            backgroundColor: "rgba(34, 211, 238, 0.72)",
            borderRadius: 6,
          },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        plugins: {
          legend: { display: false },
        },
        scales: {
          x: { grid: { display: false }, ticks: { color: "#94A3B8", maxTicksLimit: 12 } },
          y: {
            beginAtZero: true,
            grid: { color: "rgba(148, 163, 184, 0.08)" },
            ticks: { color: "#94A3B8", callback: (v) => `${v} kWh` },
          },
        },
      },
    });
  }
});
