/* Usage Records Live kWh Calculator & Edit Modal */

function onUsageApplianceChange() {
  const select = document.getElementById("usageAppliance");
  const hoursEl = document.getElementById("usageHours");
  const qtyEl = document.getElementById("usageQty");
  if (!select || !hoursEl || !qtyEl) return;

  const opt = select.options[select.selectedIndex];
  if (opt) {
    hoursEl.value = parseFloat(opt.dataset.hours || "1").toFixed(1);
    qtyEl.value = parseInt(opt.dataset.qty || "1", 10);
  }
  updateUsageCalculator();
}

function updateUsageCalculator() {
  const select = document.getElementById("usageAppliance");
  const hoursEl = document.getElementById("usageHours");
  const qtyEl = document.getElementById("usageQty");
  if (!select || !hoursEl || !qtyEl || !window.WATTWISE_USAGE) return;

  const opt = select.options[select.selectedIndex];
  const watts = parseFloat(opt?.dataset.watts || "0");
  const hours = Math.max(0, parseFloat(hoursEl.value || "0"));
  const qty = Math.max(1, parseInt(qtyEl.value || "1", 10));

  const kwh = (watts * hours * qty) / 1000;
  const cost = kwh * window.WATTWISE_USAGE.rate;

  document.getElementById("calcKwhOut").textContent = `${kwh.toFixed(3)} kWh`;
  document.getElementById("calcFormulaOut").textContent = `${watts}W × ${hours}h × ${qty} / 1000`;
  document.getElementById("calcCostOut").textContent = `${window.WATTWISE_USAGE.symbol}${cost.toFixed(2)}`;
}

function openEditUsageModal(rec) {
  document.getElementById("editUsageForm").action = `/usage/${rec.id}/edit`;
  document.getElementById("editUsageTitle").textContent = rec.appliance_name;
  document.getElementById("editUsageDate").value = rec.usage_date;
  document.getElementById("editUsageHours").value = rec.hours_used;
  document.getElementById("editUsageQty").value = rec.quantity_used;
  document.getElementById("editUsageNotes").value = rec.notes || "";
  openModal("editUsageModal");
}

document.addEventListener("DOMContentLoaded", () => {
  onUsageApplianceChange();
});
