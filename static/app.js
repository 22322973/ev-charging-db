const menu = document.querySelector(".menu-button");
const sidebar = document.querySelector(".sidebar");
const overlay = document.querySelector(".sidebar-overlay");
if (menu && sidebar && overlay) {
  const closeMenu = () => {
    sidebar.removeAttribute("data-open");
    overlay.hidden = true;
    menu.setAttribute("aria-expanded", "false");
    menu.focus();
  };
  menu.addEventListener("click", () => {
    sidebar.setAttribute("data-open", "");
    overlay.hidden = false;
    menu.setAttribute("aria-expanded", "true");
    sidebar.querySelector("a")?.focus();
  });
  overlay.addEventListener("click", closeMenu);
  document.addEventListener("keydown", event => {
    if (event.key === "Escape" && !overlay.hidden) closeMenu();
  });
  window.matchMedia("(min-width: 881px)").addEventListener("change", event => {
    if (event.matches && !overlay.hidden) {
      sidebar.removeAttribute("data-open");
      overlay.hidden = true;
      menu.setAttribute("aria-expanded", "false");
    }
  });
}

const confirmation = document.getElementById("confirm-dialog");
let pendingForm = null;
let pendingButton = null;
document.addEventListener("submit", event => {
  const form = event.target;
  if (!form.dataset.confirm || form.dataset.confirmed) return;
  event.preventDefault();
  pendingForm = form;
  pendingButton = event.submitter;
  document.getElementById("confirm-message").textContent = form.dataset.confirm;
  confirmation.showModal();
});
confirmation?.querySelector("[data-confirm-cancel]").addEventListener("click", () => confirmation.close());
confirmation?.querySelector("[data-confirm-proceed]").addEventListener("click", () => {
  const form = pendingForm;
  const button = pendingButton;
  if (!form) return;
  confirmation.close();
  form.dataset.confirmed = "true";
  form.requestSubmit(button || undefined);
  delete form.dataset.confirmed;
});
confirmation?.addEventListener("close", () => {
  pendingButton?.focus();
  pendingButton = null;
  pendingForm = null;
});
