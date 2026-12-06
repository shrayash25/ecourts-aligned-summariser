// Small DOM and formatting helpers shared by the app, the study runner and the annotation tool.

export function h(tag, attrs = {}, ...children) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs || {})) {
    if (v === undefined || v === null || v === false) continue;
    if (k === "class") el.className = v;
    else if (k === "dataset") Object.assign(el.dataset, v);
    else if (k.startsWith("on") && typeof v === "function") el.addEventListener(k.slice(2), v);
    else if (k === "html") el.innerHTML = v;
    else if (v === true) el.setAttribute(k, "");
    else el.setAttribute(k, v);
  }
  for (const c of children.flat(Infinity)) {
    if (c === undefined || c === null || c === false) continue;
    el.append(c instanceof Node ? c : document.createTextNode(String(c)));
  }
  return el;
}

// Icons: Lucide (lucide-static 0.469.0, ISC licence), inlined so the UI works offline.
const ICONS = {
  book: '<path d="M12 7v14"/><path d="M3 18a1 1 0 0 1-1-1V4a1 1 0 0 1 1-1h5a4 4 0 0 1 4 4 4 4 0 0 1 4-4h5a1 1 0 0 1 1 1v13a1 1 0 0 1-1 1h-6a3 3 0 0 0-3 3 3 3 0 0 0-3-3z"/>',
  chat: '<path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z"/>',
  check: '<circle cx="12" cy="12" r="10"/><path d="m9 12 2 2 4-4"/>',
  close: '<path d="M18 6 6 18"/><path d="m6 6 12 12"/>',
  copy: '<rect width="14" height="14" x="8" y="8" rx="2" ry="2"/><path d="M4 16c-1.1 0-2-.9-2-2V4c0-1.1.9-2 2-2h10c1.1 0 2 .9 2 2"/>',
  down: '<path d="M17 14V2"/><path d="M9 18.12 10 14H4.17a2 2 0 0 1-1.92-2.56l2.33-8A2 2 0 0 1 6.5 2H20a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2h-2.76a2 2 0 0 0-1.79 1.11L12 22a3.13 3.13 0 0 1-3-3.88Z"/>',
  flag: '<path d="M4 15s1-1 4-1 5 2 8 2 4-1 4-1V3s-1 1-4 1-5-2-8-2-4 1-4 1z"/><line x1="4" x2="4" y1="22" y2="15"/>',
  gear: '<path d="M12.22 2h-.44a2 2 0 0 0-2 2v.18a2 2 0 0 1-1 1.73l-.43.25a2 2 0 0 1-2 0l-.15-.08a2 2 0 0 0-2.73.73l-.22.38a2 2 0 0 0 .73 2.73l.15.1a2 2 0 0 1 1 1.72v.51a2 2 0 0 1-1 1.74l-.15.09a2 2 0 0 0-.73 2.73l.22.38a2 2 0 0 0 2.73.73l.15-.08a2 2 0 0 1 2 0l.43.25a2 2 0 0 1 1 1.73V20a2 2 0 0 0 2 2h.44a2 2 0 0 0 2-2v-.18a2 2 0 0 1 1-1.73l.43-.25a2 2 0 0 1 2 0l.15.08a2 2 0 0 0 2.73-.73l.22-.39a2 2 0 0 0-.73-2.73l-.15-.08a2 2 0 0 1-1-1.74v-.5a2 2 0 0 1 1-1.74l.15-.09a2 2 0 0 0 .73-2.73l-.22-.38a2 2 0 0 0-2.73-.73l-.15.08a2 2 0 0 1-2 0l-.43-.25a2 2 0 0 1-1-1.73V4a2 2 0 0 0-2-2z"/><circle cx="12" cy="12" r="3"/>',
  history: '<path d="M3 12a9 9 0 1 0 9-9 9.75 9.75 0 0 0-6.74 2.74L3 8"/><path d="M3 3v5h5"/><path d="M12 7v5l4 2"/>',
  info: '<circle cx="12" cy="12" r="10"/><path d="M12 16v-4"/><path d="M12 8h.01"/>',
  library: '<path d="m16 6 4 14"/><path d="M12 6v14"/><path d="M8 8v12"/><path d="M4 4v16"/>',
  moon: '<path d="M12 3a6 6 0 0 0 9 9 9 9 0 1 1-9-9Z"/>',
  newchat: '<path d="M12 3H5a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h14a2 2 0 0 0 2-2v-7"/><path d="M18.375 2.625a1 1 0 0 1 3 3l-9.013 9.014a2 2 0 0 1-.853.505l-2.873.84a.5.5 0 0 1-.62-.62l.84-2.873a2 2 0 0 1 .506-.852z"/>',
  next: '<path d="m9 18 6-6-6-6"/>',
  open: '<circle cx="12" cy="12" r="10"/><line x1="12" x2="12" y1="8" y2="12"/><line x1="12" x2="12.01" y1="16" y2="16"/>',
  plus: '<path d="M5 12h14"/><path d="M12 5v14"/>',
  prev: '<path d="m15 18-6-6 6-6"/>',
  scale: '<path d="m16 16 3-8 3 8c-.87.65-1.92 1-3 1s-2.13-.35-3-1Z"/><path d="m2 16 3-8 3 8c-.87.65-1.92 1-3 1s-2.13-.35-3-1Z"/><path d="M7 21h10"/><path d="M12 3v18"/><path d="M3 7h2c2 0 5-1 7-2 2 1 5 2 7 2h2"/>',
  search: '<circle cx="11" cy="11" r="8"/><path d="m21 21-4.3-4.3"/>',
  send: '<path d="m5 12 7-7 7 7"/><path d="M12 19V5"/>',
  sun: '<circle cx="12" cy="12" r="4"/><path d="M12 2v2"/><path d="M12 20v2"/><path d="m4.93 4.93 1.41 1.41"/><path d="m17.66 17.66 1.41 1.41"/><path d="M2 12h2"/><path d="M20 12h2"/><path d="m6.34 17.66-1.41 1.41"/><path d="m19.07 4.93-1.41 1.41"/>',
  up: '<path d="M7 10v12"/><path d="M15 5.88 14 10h5.83a2 2 0 0 1 1.92 2.56l-2.33 8A2 2 0 0 1 17.5 22H4a2 2 0 0 1-2-2v-8a2 2 0 0 1 2-2h2.76a2 2 0 0 0 1.79-1.11L12 2a3.13 3.13 0 0 1 3 3.88Z"/>',
};

export function svg(name) {
  const span = document.createElement("span");
  span.innerHTML = `<svg class="icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false">${ICONS[name] || ""}</svg>`;
  return span.firstChild;
}

// On a public host (for example Vercel) the app runs on demo data only: no live service,
// no requests to a local API, no language-model calls. Live mode needs localhost.
export const DEMO_ONLY = !["localhost", "127.0.0.1", "[::1]", ""].includes(location.hostname);

export const OUTCOME = {
  allowed: "Allowed", dismissed: "Dismissed", partly_allowed: "Partly allowed", remanded: "Remanded",
  convicted: "Convicted", acquitted: "Acquitted", disposed: "Disposed of", other: "Other",
};

export const LANGUAGE = {
  en: "English", hi: "Hindi", pa: "Punjabi", ml: "Malayalam", mr: "Marathi", te: "Telugu", ta: "Tamil",
  gu: "Gujarati", bn: "Bengali", or: "Odia", kn: "Kannada", as: "Assamese", ur: "Urdu",
};

export const TRANSLATION_METHOD = {
  human: "human translation", machine: "machine translation", machine_post_edited: "machine translation, checked by a person",
};

export function formatDate(iso) {
  if (!iso) return "";
  const d = new Date(`${iso}T00:00:00`);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toLocaleDateString("en-IN", { day: "numeric", month: "short", year: "numeric" });
}

/** "TODAY MERCHANDISE PVT LTD & v. ANIL KUMAR LUTHRA" -> "Today Merchandise Pvt Ltd v. Anil Kumar Luthra" */
export function niceTitle(title) {
  if (!title) return "";
  const letters = title.replace(/\bvs?\./g, "").replace(/[^A-Za-z]/g, "");
  const upper = letters && letters === letters.toUpperCase();
  let t = title.replace(/\s+&\s+v\./, " v.").replace(/\s+/g, " ").trim();
  if (!upper) return t;
  const keep = new Set(["v.", "vs.", "of", "and", "the", "&", "for", "in", "on", "to"]);
  const acronyms = /^(M\/S|M\/S\.|U\.P\.|P\.W\.D|ESI|ESIC|BSNL|NCDRC|ICICI|IAS|I\.A\.S\.|DAV|BCCI|LRS\.?|ORS\.?|ANR\.?|LTD\.?|PVT\.?|SC|HC)$/;
  return t
    .split(" ")
    .map((w, i) => {
      const lw = w.toLowerCase();
      if (i > 0 && keep.has(lw)) return lw;
      if (/^[A-Z]\.?$/.test(w) || /^([A-Z]\.){2,}$/.test(w)) return w;
      if (acronyms.test(w)) {
        if (/^(ORS|ANR|LTD|PVT|LRS)/.test(w)) return w.charAt(0) + w.slice(1).toLowerCase();
        return w;
      }
      return w.charAt(0) + w.slice(1).toLowerCase();
    })
    .join(" ");
}

/** Short party name for a citation chip: first party, up to three words. */
export function shortTitle(title) {
  const t = niceTitle(title).split(/\s+v\.?\s+/i)[0].replace(/^(M\/S\.?|Shri|Smt\.?|Sri\.?|Kumari|The)\s+/i, "");
  const words = t.split(" ").filter((w) => !/^(&|Ors\.?|Anr\.?|And)$/i.test(w));
  return words.slice(0, 2).join(" ");
}

export function storage() {
  // Browser storage can throw (private mode, blocked site data): every access is guarded.
  return {
    get(key, fallback) {
      try {
        const v = window.localStorage.getItem(key);
        return v === null ? fallback : JSON.parse(v);
      } catch {
        return fallback;
      }
    },
    set(key, value) {
      try {
        window.localStorage.setItem(key, JSON.stringify(value));
        return true;
      } catch {
        return false;
      }
    },
    remove(key) {
      try { window.localStorage.removeItem(key); } catch { /* ignore */ }
    },
    keys(prefix) {
      try {
        return Object.keys(window.localStorage).filter((k) => k.startsWith(prefix));
      } catch {
        return [];
      }
    },
  };
}

export function toast(message, ms = 3200) {
  document.querySelectorAll(".toast").forEach((t) => t.remove());
  const t = h("div", { class: "toast", role: "status" }, message);
  document.body.append(t);
  setTimeout(() => t.remove(), ms);
}

export function download(filename, data, type = "application/json") {
  const blob = new Blob([typeof data === "string" ? data : JSON.stringify(data, null, 2)], { type });
  const url = URL.createObjectURL(blob);
  const a = h("a", { href: url, download: filename });
  document.body.append(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

/** Deterministic PRNG so an annotator or participant always gets the same order. */
export function seededRandom(seedText) {
  let s = 0;
  for (const ch of String(seedText)) s = (Math.imul(31, s) + ch.charCodeAt(0)) | 0;
  return () => {
    s = (s + 0x6d2b79f5) | 0;
    let t = Math.imul(s ^ (s >>> 15), 1 | s);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

export function shuffle(list, rand) {
  const a = [...list];
  for (let i = a.length - 1; i > 0; i--) {
    const j = Math.floor(rand() * (i + 1));
    [a[i], a[j]] = [a[j], a[i]];
  }
  return a;
}

/** Split free text into sentences without breaking on legal abbreviations (v., Rs., No., Ltd.). */
export function splitSentences(text) {
  const abbrev = /^["“(]?(?:v|vs|Rs|No|Nos|Ltd|Pvt|Dr|Mr|Mrs|Ms|Smt|Sri|Shri|St|Art|Sec|Ss|Co|Corpn|Ors|Anr|Hon'ble|J|JJ|cl|para|paras|viz|i\.e|e\.g|etc|M\/s|[A-Z]|(?:[A-Z]\.)+[A-Z])\.$/;
  const parts = [];
  let buf = "";
  const tokens = text.split(/(\s+)/);
  for (let i = 0; i < tokens.length; i++) {
    buf += tokens[i];
    const tok = tokens[i];
    const next = tokens[i + 2] || "";
    if (/[.!?]["”)]?$/.test(tok) && !abbrev.test(tok) && /^["“(]?[A-Z0-9]/.test(next)) {
      parts.push(buf.trim());
      buf = "";
    }
  }
  if (buf.trim()) parts.push(buf.trim());
  return parts;
}

export function escapeRegExp(s) {
  return s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
}
