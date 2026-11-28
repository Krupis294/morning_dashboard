// Birthday list editor: add and remove rows.
// Indices only need to be unique; the server sorts them and ignores gaps.
(() => {
  const editor = document.querySelector(".bday-editor");
  if (!editor) return;

  // A page restored from the back-forward cache holds a stale list; saving it would undo newer changes.
  window.addEventListener("pageshow", (e) => { if (e.persisted) location.reload(); });
  const rows = editor.querySelector(".bday-rows");

  function fromTemplate(key) {
    const tpl = document.createElement("template");
    tpl.innerHTML = document.getElementById("tpl-bday").innerHTML.replaceAll("__B__", String(key)).trim();
    return tpl.content.firstElementChild;
  }

  const nextKey = () => Math.max(-1, ...[...rows.children].map((el) => Number(el.dataset.bday) || 0)) + 1;

  editor.addEventListener("click", (e) => {
    const button = e.target.closest("button[data-add], button[data-remove]");
    if (!button) return;
    if (button.dataset.add === "bday") {
      const row = fromTemplate(nextKey());
      rows.append(row);
      row.querySelector("input").focus();
    } else if (button.dataset.remove === "bday") {
      button.closest(".bday-row").remove();
    }
  });
})();
