/* Shared UI controls for WattWise */

function toggleSidebar(open) {
  const sidebar = document.getElementById("appSidebar");
  const backdrop = document.getElementById("sidebarBackdrop");
  if (!sidebar || !backdrop) return;
  sidebar.classList.toggle("open", open);
  backdrop.classList.toggle("open", open);
}

function openModal(id) {
  const el = document.getElementById(id);
  if (!el) return;
  el.classList.add("open");
  if (typeof updateQuickCalc === "function" && id === "quickLogModal") {
    updateQuickCalc();
  }
}

function closeModal(id) {
  const el = document.getElementById(id);
  if (!el) return;
  el.classList.remove("open");
}

// Close modal on backdrop click or Escape key
document.addEventListener("click", (e) => {
  if (e.target.classList && e.target.classList.contains("modal-overlay")) {
    e.target.classList.remove("open");
  }
});

document.addEventListener("keydown", (e) => {
  if (e.key === "Escape") {
    document.querySelectorAll(".modal-overlay.open").forEach((m) => m.classList.remove("open"));
  }
});

// Auto-dismiss flash toasts after 5 seconds
window.addEventListener("DOMContentLoaded", () => {
  const toasts = document.querySelectorAll("#toastStack .toast");
  toasts.forEach((toast, idx) => {
    setTimeout(() => {
      toast.style.transition = "opacity 0.35s ease, transform 0.35s ease";
      toast.style.opacity = "0";
      toast.style.transform = "translateX(20px)";
      setTimeout(() => toast.remove(), 380);
    }, 4500 + idx * 500);
  });
});
