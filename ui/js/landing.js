// Landing page: icons, and corpus numbers from the live API (GET /stats), falling back to the
// bundled demo data so the page also works with nothing running.

import { h, svg, LANGUAGE, DEMO_ONLY } from "./util.js";
import { loadJson } from "./api.js";

const SETTINGS_KEY = "jr.settings";
const DEFAULT_API = "http://127.0.0.1:8000";

document.querySelectorAll("[data-icon]").forEach((el) => el.replaceWith(svg(el.dataset.icon)));

function apiBase() {
  try {
    const s = JSON.parse(localStorage.getItem(SETTINGS_KEY) || "{}");
    return (s.apiBase || DEFAULT_API).replace(/\/+$/, "");
  } catch {
    return DEFAULT_API;
  }
}

async function loadStats() {
  if (DEMO_ONLY) return (await loadJson("data/demo.json")).stats;
  try {
    const ctl = new AbortController();
    const timer = setTimeout(() => ctl.abort(), 2500);
    const r = await fetch(`${apiBase()}/stats`, { signal: ctl.signal });
    clearTimeout(timer);
    if (r.ok) return r.json();
  } catch {
    // The API is not running: use the bundled copy.
  }
  const demo = await loadJson("data/demo.json");
  return demo.stats;
}

const titleCase = (s) => s.charAt(0).toUpperCase() + s.slice(1);

function bars(el, rows, label) {
  const top = rows.slice(0, 7);
  const max = Math.max(...top.map((r) => r.count), 1);
  el.replaceChildren(...top.map((r) =>
    h("li", {},
      h("span", { class: "barlist__label", title: label(r.key) }, label(r.key)),
      h("span", { class: "barlist__track", "aria-hidden": "true" },
        h("span", { class: "barlist__bar", style: `display:block;width:${(100 * r.count) / max}%` })),
      h("span", { class: "barlist__n" }, String(r.count)))));
}

async function corpus() {
  let stats;
  try {
    stats = await loadStats();
  } catch {
    return; // keep the static numbers in the HTML
  }
  const set = (k, v) => { const el = document.querySelector(`[data-kpi="${k}"]`); if (el) el.textContent = String(v); };
  const english = stats.by_language.find((r) => r.key === "en")?.count || 0;
  set("total", stats.total_cases);
  set("courts", stats.by_court.length);
  set("languages", stats.by_language.length);
  set("translated", stats.total_cases - english);
  bars(document.getElementById("bars-type"), stats.by_case_type, titleCase);
  bars(document.getElementById("bars-lang"), stats.by_language, (k) => LANGUAGE[k] || k);
  if (stats.note) document.getElementById("corpus-note").textContent = stats.note;
}

corpus();
