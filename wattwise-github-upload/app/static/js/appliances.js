/* Appliance Management Modals */

function openEditApplianceModal(app) {
  document.getElementById("editApplianceForm").action = `/appliances/${app.id}/edit`;
  document.getElementById("editAppName").value = app.name;
  document.getElementById("editAppCategory").value = app.category;
  document.getElementById("editAppRoom").value = app.room;
  document.getElementById("editAppWattage").value = app.wattage;
  document.getElementById("editAppQty").value = app.quantity;
  document.getElementById("editAppHours").value = app.default_hours_per_day;
  document.getElementById("editAppStandby").value = app.standby_watts;
  document.getElementById("editAppEff").value = app.efficiency_rating;
  document.getElementById("editAppActive").checked = Boolean(app.is_active);
  openModal("editApplianceModal");
}

function openDeleteApplianceModal(id, name) {
  document.getElementById("deleteApplianceForm").action = `/appliances/${id}/delete`;
  document.getElementById("deleteAppName").textContent = name;
  openModal("deleteApplianceModal");
}
