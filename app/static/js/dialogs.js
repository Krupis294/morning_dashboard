// Open the name-day and birthday dialogs from their chips; close on ✕ or a click on the backdrop.
document.addEventListener("click", (e) => {
  const opener = e.target.closest("[data-dialog]");
  if (opener) return document.getElementById(opener.dataset.dialog)?.showModal();
  if (e.target.closest("[data-close]")) return e.target.closest("dialog").close();
  if (e.target instanceof HTMLDialogElement) e.target.close(); // the dialog itself is only hit outside .sheet__body
});
