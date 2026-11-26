// City search with a dropdown of results, plus the live percentage next to the slider.
(() => {
  const input = document.getElementById("city");
  const list = document.getElementById("city-results");
  const status = document.getElementById("city-status");
  const hidden = (name) => document.querySelector(`input[type=hidden][name="${name}"]`);
  const FIELDS = ["name", "admin1", "country", "latitude", "longitude", "timezone"];
  const FAILED = "Hledání teď nefunguje.";

  let results = [];
  let active = -1;
  let timer = null;
  let controller = null;

  function setStatus(text) {
    status.textContent = text || "";
    status.hidden = !text;
  }

  function close() {
    list.hidden = true;
    list.replaceChildren();
    input.setAttribute("aria-expanded", "false");
    active = -1;
  }

  function select(loc) {
    FIELDS.forEach((f) => { hidden(`city_${f}`).value = loc[f] ?? ""; });
    input.value = loc.name;
    close();
    setStatus("");
  }

  function highlight(index) {
    active = index;
    [...list.children].forEach((li, i) => li.setAttribute("aria-selected", String(i === active)));
  }

  function render() {
    list.replaceChildren();
    if (!results.length) {
      close();
      setStatus("Nic jsem nenašel. Zkus jiný název.");
      return;
    }
    setStatus("");
    results.forEach((loc, i) => {
      const li = document.createElement("li");
      li.id = `city-option-${i}`;
      li.setAttribute("role", "option");
      li.setAttribute("aria-selected", "false");
      li.textContent = loc.name;
      const where = [loc.admin1, loc.country].filter(Boolean).join(", ");
      if (where) {
        const small = document.createElement("small");
        small.textContent = where;
        li.append(small);
      }
      li.addEventListener("mousedown", (e) => { e.preventDefault(); select(loc); });
      list.append(li);
    });
    list.hidden = false;
    input.setAttribute("aria-expanded", "true");
  }

  async function search(query) {
    if (controller) controller.abort();
    controller = new AbortController();
    try {
      const response = await fetch(`/api/mesta?q=${encodeURIComponent(query)}`, { signal: controller.signal });
      const data = await response.json();
      if (!response.ok) {
        close();
        setStatus(data.error || FAILED);
        return;
      }
      results = data;
      render();
    } catch (err) {
      if (err.name !== "AbortError") {
        close();
        setStatus(FAILED);
      }
    }
  }

  input.addEventListener("input", () => {
    FIELDS.forEach((f) => { hidden(`city_${f}`).value = ""; });
    clearTimeout(timer);
    const query = input.value.trim();
    if (query.length < 2) {
      close();
      setStatus("");
      return;
    }
    timer = setTimeout(() => search(query), 250);
  });

  input.addEventListener("keydown", (e) => {
    if (list.hidden) return;
    if (e.key === "ArrowDown") {
      e.preventDefault();
      highlight(Math.min(active + 1, results.length - 1));
    } else if (e.key === "ArrowUp") {
      e.preventDefault();
      highlight(Math.max(active - 1, 0));
    } else if (e.key === "Enter") {
      e.preventDefault();
      select(results[Math.max(active, 0)]);
    } else if (e.key === "Escape") {
      close();
    }
  });

  input.addEventListener("blur", () => setTimeout(close, 100));

  const range = document.getElementById("prob_threshold");
  const output = document.getElementById("prob_value");
  range.addEventListener("input", () => { output.textContent = `${range.value} %`; });
})();

// Departures editor: add and remove stop cards and direction rows.
// Indices only need to be unique; the server sorts them and ignores gaps.
(() => {
  const editor = document.querySelector(".stops-editor");
  if (!editor) return;
  const cards = editor.querySelector(".stop-cards");

  function fromTemplate(id, stopKey, dirKey) {
    const html = document.getElementById(id).innerHTML
      .replaceAll("__S__", String(stopKey))
      .replaceAll("__D__", String(dirKey));
    const tpl = document.createElement("template");
    tpl.innerHTML = html.trim();
    return tpl.content.firstElementChild;
  }

  const nextKey = (elements, attr) =>
    Math.max(-1, ...[...elements].map((el) => Number(el.dataset[attr]) || 0)) + 1;

  editor.addEventListener("click", (e) => {
    const button = e.target.closest("button[data-add], button[data-remove]");
    if (!button) return;
    if (button.dataset.add === "stop") {
      const card = fromTemplate("tpl-stop", nextKey(cards.children, "stop"), 0);
      cards.append(card);
      card.querySelector("input").focus();
    } else if (button.dataset.add === "dir") {
      const card = button.closest(".stop-card");
      const rows = card.querySelector(".dir-rows");
      const row = fromTemplate("tpl-dir", card.dataset.stop, nextKey(rows.children, "dir"));
      rows.append(row);
      row.querySelector("input").focus();
    } else if (button.dataset.remove === "stop") {
      button.closest(".stop-card").remove();
    } else if (button.dataset.remove === "dir") {
      button.closest(".dir-row").remove();
    }
  });
})();
