/* Landing Page Interactive Estimator & Telemetry Micro-Animations */

document.addEventListener("DOMContentLoaded", () => {
  const wattsEl = document.getElementById("simWatts");
  const hoursEl = document.getElementById("simHours");
  const rateEl = document.getElementById("simRate");

  function updateSimulator() {
    if (!wattsEl || !hoursEl || !rateEl) return;
    const w = parseFloat(wattsEl.value) || 0;
    const h = parseFloat(hoursEl.value) || 0;
    const r = parseFloat(rateEl.value) || 0;

    const dailyKwh = (w * h) / 1000;
    const monthKwh = dailyKwh * 30;
    const monthCost = monthKwh * r;

    document.getElementById("simWattsVal").textContent = `${w.toFixed(0)} W`;
    document.getElementById("simHoursVal").textContent = `${h.toFixed(1)} hrs`;
    document.getElementById("simRateVal").textContent = `$${r.toFixed(3)}`;
    document.getElementById("simDailyKwh").textContent = `${dailyKwh.toFixed(2)} kWh`;
    document.getElementById("simMonthKwh").textContent = `${monthKwh.toFixed(1)} kWh`;
    document.getElementById("simMonthCost").textContent = `$${monthCost.toFixed(2)}`;
  }

  if (wattsEl && hoursEl && rateEl) {
    [wattsEl, hoursEl, rateEl].forEach((el) => el.addEventListener("input", updateSimulator));
    updateSimulator();
  }

  // Subtle live kW telemetry pulse on landing hero
  const liveKwEl = document.getElementById("heroLiveKw");
  if (liveKwEl) {
    setInterval(() => {
      const base = 2.38 + (Math.random() * 0.24 - 0.12);
      liveKwEl.textContent = `${base.toFixed(2)} kW LOAD`;
    }, 2400);
  }
});
