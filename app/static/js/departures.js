// Departures: refresh the section every 30 s, count minutes down in between,
// and drive each tram towards its stop as the next departure gets closer.
(() => {
  const REFRESH_MS = 30_000;
  const TICK_MS = 15_000;
  const RELOAD_AFTER_MS = 15 * 60_000;
  const SCALE_MIN = 15;
  const FETCH_TIMEOUT_MS = 10_000;
  const reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  let section = document.getElementById("departures");
  if (!section) return;

  let failures = 0;
  let lastOk = section.querySelector(".departures__updated").dataset.updated;
  let hiddenAt = null;
  let timer = null;
  let inFlight = false;

  const rails = (root) => [...root.querySelectorAll(".rail")];

  // Recompute "X min" from the departure timestamps and move the trams accordingly.
  function tick(root) {
    const now = Date.now() / 1000;
    root.querySelectorAll(".dep-dir").forEach((dir) => {
      let first = null;
      dir.querySelectorAll(".dep").forEach((li) => {
        const minutes = Math.floor((Number(li.dataset.ts) - now) / 60);
        if (minutes < 1) {
          li.hidden = true;
          return;
        }
        li.querySelector(".dep__min").textContent = `${minutes} min`;
        if (first === null) first = minutes;
      });
      const rail = dir.querySelector(".rail");
      dir.querySelector(".dep-dir__empty").hidden = first !== null;
      rail.classList.toggle("tram--idle", first === null);
      const pos = first === null ? 0 : 1 - Math.min(first, SCALE_MIN) / SCALE_MIN;
      rail.style.setProperty("--pos", pos.toFixed(3));
    });
  }

  // Put trams at their previous positions (or the far end), then let them drive to the new ones.
  function drive(root, starts) {
    if (reduceMotion) return;
    const list = rails(root);
    const targets = list.map((r) => r.style.getPropertyValue("--pos"));
    list.forEach((r, i) => {
      r.classList.add("rail--instant");
      r.style.setProperty("--pos", starts[i] ?? "0");
    });
    void root.offsetWidth; // apply the start position before re-enabling the transition
    requestAnimationFrame(() => {
      list.forEach((r, i) => {
        r.classList.remove("rail--instant");
        r.style.setProperty("--pos", targets[i]);
      });
    });
  }

  function markStale() {
    const label = section.querySelector(".departures__updated");
    if (!label) return;
    label.textContent = `neaktuální, naposledy ${lastOk}`;
    label.classList.add("departures__updated--stale");
  }

  async function refresh() {
    if (inFlight) return; // a hung request on a flaky connection must not pile up others
    inFlight = true;
    try {
      const response = await fetch(section.dataset.refresh, {
        cache: "no-store",
        signal: AbortSignal.timeout(FETCH_TIMEOUT_MS),
      });
      if (!response.ok) throw new Error(`HTTP ${response.status}`);
      const html = (await response.text()).trim();
      if (!html) {
        // All stops were removed (maybe on another device): hide the section but keep
        // polling, so it comes back as soon as stops are added again.
        section.hidden = true;
        section.replaceChildren();
        failures = 0;
        return;
      }
      const tpl = document.createElement("template");
      tpl.innerHTML = html;
      const fresh = tpl.content.firstElementChild;
      const starts = rails(section).map((r) => r.style.getPropertyValue("--pos"));
      section.replaceWith(fresh);
      section = fresh;
      failures = 0;
      lastOk = section.querySelector(".departures__updated").dataset.updated;
      tick(section);
      drive(section, starts);
    } catch {
      failures += 1;
      if (failures >= 2) markStale();
    } finally {
      inFlight = false;
    }
  }

  function start() {
    stop();
    timer = setInterval(refresh, REFRESH_MS);
  }

  function stop() {
    clearInterval(timer);
    timer = null;
  }

  document.addEventListener("visibilitychange", () => {
    if (document.hidden) {
      hiddenAt = Date.now();
      stop();
      return;
    }
    if (hiddenAt !== null && Date.now() - hiddenAt > RELOAD_AFTER_MS) {
      window.location.reload(); // weather is stale too after a long break (e.g. overnight)
      return;
    }
    hiddenAt = null;
    refresh();
    start();
  });

  setInterval(() => {
    if (!document.hidden) tick(section);
  }, TICK_MS);

  tick(section);
  drive(section, []);
  start();
})();
