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

export function svg(name) {
  const paths = {
    check: '<circle cx="12" cy="12" r="10" fill="currentColor"/><path d="M7 12.5l3.2 3.2L17 9" fill="none" stroke="var(--paper)" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"/>',
    open: '<circle cx="12" cy="12" r="9" fill="none" stroke="currentColor" stroke-width="2.2"/><path d="M12 7.5v5.5" stroke="currentColor" stroke-width="2.4" stroke-linecap="round"/><circle cx="12" cy="16.5" r="1.4" fill="currentColor"/>',
    up: '<path d="M7 10v10H4V10h3zm2 10h8.2a2 2 0 0 0 2-1.6l1.3-6A2 2 0 0 0 18.5 10H14l.7-3.6A1.8 1.8 0 0 0 13 4.3L9 10v10z" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linejoin="round"/>',
    down: '<path d="M17 14V4h3v10h-3zm-2-10H6.8a2 2 0 0 0-2 1.6l-1.3 6A2 2 0 0 0 5.5 14H10l-.7 3.6a1.8 1.8 0 0 0 1.7 2.1L15 14V4z" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linejoin="round"/>',
    close: '<path d="M6 6l12 12M18 6L6 18" stroke="currentColor" stroke-width="2.2" stroke-linecap="round"/>',
    book: '<path d="M4 5.5A2.5 2.5 0 0 1 6.5 3H20v15H6.5A2.5 2.5 0 0 0 4 20.5v-15zM4 20.5A2.5 2.5 0 0 0 6.5 23H20v-5" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linejoin="round"/>',
    copy: '<rect x="8" y="8" width="12" height="13" rx="2" fill="none" stroke="currentColor" stroke-width="1.8"/><path d="M16 8V5a2 2 0 0 0-2-2H6a2 2 0 0 0-2 2v11a2 2 0 0 0 2 2h2" fill="none" stroke="currentColor" stroke-width="1.8"/>',
    flag: '<path d="M5 21V4m0 0h11l-2 4 2 4H5" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linejoin="round" stroke-linecap="round"/>',
    send: '<path d="M4 12l16-8-6 16-2.5-6.5L4 12z" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linejoin="round"/>',
    gear: '<circle cx="12" cy="12" r="3.2" fill="none" stroke="currentColor" stroke-width="1.8"/><path d="M12 2.5v3M12 18.5v3M2.5 12h3M18.5 12h3M5.3 5.3l2.1 2.1M16.6 16.6l2.1 2.1M5.3 18.7l2.1-2.1M16.6 7.4l2.1-2.1" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"/>',
    prev: '<path d="M15 5l-7 7 7 7" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"/>',
    next: '<path d="M9 5l7 7-7 7" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"/>',
    plus: '<path d="M12 5v14M5 12h14" stroke="currentColor" stroke-width="2.2" stroke-linecap="round"/>',
  };
  const span = document.createElement("span");
  span.innerHTML = `<svg viewBox="0 0 24 24" aria-hidden="true" focusable="false">${paths[name] || ""}</svg>`;
  return span.firstChild;
}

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
