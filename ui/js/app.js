// Judgment Reader: the chat app (direction B "chat with receipts", opening into direction A
// "reading room", with direction D "browse cases" and an "About" card). See docs/ui-ux-directions.md.

import { h, svg, DEMO_ONLY, storage, toast, download, formatDate, niceTitle, OUTCOME, LANGUAGE, TRANSLATION_METHOD } from "./util.js";
import { LiveApi, DemoApi } from "./api.js";
import { renderAnswer, renderState, renderError, renderChecking, answerAsText, SourcePane, hidePopover } from "./answer.js";

const store = storage();
const DEFAULTS = { mode: "demo", apiBase: "http://127.0.0.1:8000", size: "normal", verifyFirst: false, theme: "auto" };
const settings = { ...DEFAULTS, ...store.get("jr.settings", {}) };
if (DEMO_ONLY) settings.mode = "demo";
const MAX_Q = 2000;

const $main = document.getElementById("main");
const $layout = document.getElementById("layout");
const $source = document.getElementById("source");

let api;
let demoApi; // kept for the example questions and the teaching example, whatever the mode
let liveWarning = null;
const chat = { turns: [], sessionId: null, scope: null, draft: "", title: "" };

const source = { pane: null };

applyDisplaySettings();
document.getElementById("open-settings").append(svg("gear"));
document.getElementById("open-settings").addEventListener("click", openSettings);

boot();

async function boot() {
  try {
    demoApi = await DemoApi.load("data");
  } catch (e) {
    demoApi = null;
  }
  await connect();
  source.pane = new SourcePane($source, { api, log: () => {} });
  source.pane.onOpenChange = (open) => $layout.classList.toggle("has-source", open);
  window.addEventListener("hashchange", route);
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape") {
      hidePopover();
      if (source.pane.isOpen && !document.querySelector("dialog[open]")) source.pane.close();
    }
  });
  route();
}

async function connect() {
  liveWarning = null;
  if (settings.mode === "live") {
    const live = new LiveApi(settings.apiBase);
    try {
      const health = await live.health();
      api = live;
      if (!health.llm_configured) liveWarning = "The live service is running without a language model, so it cannot answer questions yet. You can browse cases.";
    } catch {
      api = demoApi;
      liveWarning = `I could not reach the live service at ${settings.apiBase}. Showing demo data instead.`;
    }
  } else {
    api = demoApi;
  }
  if (!api) {
    $main.replaceChildren(h("div", { class: "page" }, h("h1", {}, "The app could not start"),
      h("p", { class: "page__lede" }, "The demo data is missing. Run python3 study/build_fixtures.py from the repo root, then reload.")));
    throw new Error("no data source");
  }
  if (source.pane) source.pane.api = api;
  const pill = document.getElementById("mode-pill");
  pill.hidden = false;
  pill.textContent = api.mode === "demo" ? "Demo data" : "Live service";
  pill.dataset.mode = api.mode;
  pill.title = api.mode === "demo"
    ? "Showing bundled example answers. Only the example questions are answered."
    : `Connected to ${settings.apiBase}`;
  pill.onclick = openSettings;
}

// ---------- routing ----------
function route() {
  hidePopover();
  const hash = location.hash.replace(/^#\/?/, "");
  const [view, arg] = hash.split("/");
  if (view) {
    source.pane?.close();
    window.scrollTo(0, 0);
  }
  document.querySelectorAll(".nav a").forEach((a) => {
    const r = a.dataset.route;
    const active = (r === "ask" && !view) || r === view;
    if (active) a.setAttribute("aria-current", "page"); else a.removeAttribute("aria-current");
  });
  if (view === "cases" && arg) return viewCase(decodeURIComponent(arg));
  if (view === "cases") return viewCases();
  if (view === "about") return viewAbout();
  return viewAsk();
}

// ---------- Ask ----------
function viewAsk() {
  const column = h("div", { class: "column" });
  if (liveWarning) column.append(h("p", { class: "notice notice--warn", role: "status" }, liveWarning));
  const thread = h("section", { class: "thread", "aria-label": "Conversation", "aria-live": "polite" });
  column.append(chatBar(), chat.turns.length ? thread : welcome(), chat.turns.length ? "" : thread);
  chat.turns.forEach((t, i) => thread.append(renderTurn(t, i)));
  column.append(composer());
  $main.replaceChildren(column);
  if (chat.turns.length) requestAnimationFrame(() => thread.lastElementChild?.scrollIntoView({ block: "start" }));
}

function welcome() {
  const ex = demoApi ? demoApi.examples() : [];
  const lessonTask = demoApi?.stimuli.tasks.find((t) => t.id === "A1");
  const wrap = h("section", { class: "welcome", "aria-labelledby": "welcome-title" },
    h("h1", { id: "welcome-title" }, "Ask what a court decided, and see where it says so."),
    h("p", { class: "welcome__lede" },
      "I answer from about 200 public Indian court judgments. Every sentence I write links to the paragraph it comes from, so you can check it."),
    h("ul", { class: "scope-facts" },
      h("li", {}, h("strong", {}, "What I can do"), "Explain what was decided and why, in plain English, with the paragraph for each point."),
      h("li", {}, h("strong", {}, "What I can't do"), "Advise you on your own case, or answer about judgments outside the collection."),
      h("li", {}, h("strong", {}, "How I can fail"), "I say so when I cannot find an answer. I can still be wrong, so check the paragraph."),
    ),
  );
  if (ex.length) {
    const list = h("ul", {});
    ex.forEach((e) => list.append(h("li", {}, h("button", { class: "example", type: "button", onclick: () => ask(e.question) },
      h("span", { class: "example__kind" }, e.kind), e.question))));
    wrap.append(h("div", { class: "examples" }, h("h2", {}, api.mode === "demo" ? "Try one of these" : "Examples"), list));
  }
  if (lessonTask) wrap.append(lesson(lessonTask));
  return wrap;
}

/** Teach one real failure [P12, L20-R7]: the same question, answered without and with sources. */
function lesson(task) {
  const base = task.answers.baseline;
  let text = base.text;
  const frag = h("p", {});
  const spans = base.errors.map((e) => e.span).filter((s) => text.includes(s));
  let rest = text;
  while (rest) {
    const next = spans.map((s) => ({ s, i: rest.indexOf(s) })).filter((x) => x.i >= 0).sort((a, b) => a.i - b.i)[0];
    if (!next) { frag.append(rest); break; }
    frag.append(rest.slice(0, next.i), h("mark", {}, next.s));
    rest = rest.slice(next.i + next.s.length);
  }
  const g = task.answers.grounded.response;
  return h("details", { class: "lesson" },
    h("summary", {}, "Why every sentence here has a source"),
    h("div", { class: "lesson__body" },
      h("p", {}, "Chatbots that write freely produce fluent text that can be wrong, and can cite cases that are not in the judgment. In 2023, lawyers in the US were sanctioned for filing court cases a chatbot had invented. This is an illustrative example of that kind of error, on a real judgment:"),
      h("p", {}, h("strong", {}, "Question: "), task.question),
      h("div", { class: "lesson__pair" },
        h("div", {}, h("h3", {}, "A chatbot without sources (illustrative)"), frag,
          h("p", { class: "lesson__flag" }, "The underlined parts are wrong or are not in the judgment. Nothing in the answer lets you find that out.")),
        h("div", {}, h("h3", {}, "This tool"),
          ...g.sentences.slice(-2).map((s) => h("p", {}, "✓ ", s.text, " ", h("span", { class: "hint" }, `[¶${s.citations.map((c) => c.split("#p")[1]).join(", ¶")}]`))),
          h("p", { class: "hint" }, "Each sentence points to the paragraph that supports it.")),
      ),
    ),
  );
}

function composer() {
  const ta = h("textarea", {
    id: "question", rows: "2", maxlength: String(MAX_Q), "aria-label": "Your question",
    placeholder: chat.scope ? "Ask about this judgment" : "Ask about a judgment, for example: why was the appeal dismissed?",
  });
  ta.value = chat.draft;
  const count = h("span", { class: "composer__count", "aria-live": "polite" });
  const send = h("button", { class: "btn btn--primary composer__send", type: "submit", "aria-label": "Ask", title: "Ask (Enter)" }, svg("send"));
  const updateCount = () => {
    chat.draft = ta.value;
    const left = MAX_Q - ta.value.length;
    count.textContent = left < 200 ? `${left} characters left` : "";
    ta.style.height = "auto";
    ta.style.height = `${Math.min(ta.scrollHeight, window.innerHeight * 0.4)}px`;
  };
  ta.addEventListener("input", updateCount);
  ta.addEventListener("keydown", (e) => {
    if (e.key === "Enter" && !e.shiftKey && !e.isComposing) {
      e.preventDefault();
      form.requestSubmit();
    }
  });
  const bar = h("div", { class: "composer__bar" });
  if (chat.scope) {
    bar.append(h("span", { class: "scope-chip" },
      h("span", {}, `Only this judgment: ${niceTitle(chat.scope.title)}`),
      h("button", { type: "button", "aria-label": "Search all judgments instead", title: "Search all judgments", onclick: () => { chat.scope = null; viewAsk(); } }, svg("close"))));
  } else {
    bar.append(h("span", { class: "scope-chip" }, h("span", {}, "Searching all judgments"),
      h("button", { type: "button", "aria-label": "Choose one judgment", title: "Choose one judgment", onclick: () => { location.hash = "#/cases"; } }, "Choose")));
  }
  bar.append(count, send);
  const form = h("form", {
    class: "composer", onsubmit: (e) => {
      e.preventDefault();
      const q = ta.value.trim();
      if (!q) { ta.focus(); return; }
      ask(q);
    },
  }, h("label", { class: "visually-hidden", for: "question" }, "Your question"), ta, bar);
  requestAnimationFrame(updateCount);
  return h("div", { class: "composer-wrap" }, form);
}

function newChat() {
  chat.turns = [];
  chat.sessionId = null;
  chat.scope = null;
  chat.draft = "";
  chat.title = "";
  source.pane.close();
  hidePopover();
  if (location.hash && location.hash !== "#/") location.hash = "#/";
  else viewAsk();
  window.scrollTo(0, 0);
  requestAnimationFrame(() => document.getElementById("question")?.focus());
}

// ---------- Chats: a bar above the thread, and a panel of past chats (live service) ----------
function chatBar() {
  const title = chat.turns.length ? chat.title || chat.turns[0].question : "New chat";
  return h("div", { class: "chat-bar" },
    h("p", { class: "chat-bar__title", title }, title),
    h("button", { class: "btn btn--quiet", type: "button", onclick: openHistory, "aria-haspopup": "dialog" }, svg("history"), "History"),
    h("button", { class: "btn", type: "button", onclick: newChat, disabled: chat.turns.length || chat.scope ? null : "" }, svg("newchat"), "New chat"),
  );
}

function ago(iso) {
  const s = Math.max(0, (Date.now() - new Date(iso).getTime()) / 1000);
  if (s < 60) return "just now";
  if (s < 3600) return `${Math.floor(s / 60)} min ago`;
  if (s < 86400) return `${Math.floor(s / 3600)} h ago`;
  if (s < 86400 * 7) return `${Math.floor(s / 86400)} d ago`;
  return formatDate(String(iso).slice(0, 10));
}

async function openHistory() {
  const dlg = document.getElementById("history-dialog");
  const list = h("div", { class: "sheet__body" }, h("p", { class: "hint" }, "Loading chats…"));
  dlg.replaceChildren(
    h("div", { class: "sheet__head" },
      h("h2", { id: "history-title" }, "Chats"),
      h("button", { class: "icon-btn", type: "button", "aria-label": "Close", title: "Close", onclick: () => dlg.close() }, svg("close"))),
    h("div", { class: "sheet__new" },
      h("button", { class: "btn btn--primary", type: "button", onclick: () => { dlg.close(); newChat(); } }, svg("newchat"), "New chat")),
    list,
  );
  dlg.onclick = (e) => { if (e.target === dlg) dlg.close(); };
  dlg.showModal();
  if (api.mode !== "live" || !api.sessions) {
    list.replaceChildren(h("p", { class: "sheet__empty" }, "Past chats are saved by the live service. Choose Settings, then Live service, to keep and reopen chats."));
    return;
  }
  let page;
  try { page = await api.sessions(); } catch {
    list.replaceChildren(h("p", { class: "sheet__empty" }, "Chats could not be loaded. Check that the live service is running."));
    return;
  }
  const items = (page.items || []).filter((x) => x.turn_count > 0);
  if (!items.length) {
    list.replaceChildren(h("p", { class: "sheet__empty" }, "No past chats yet. Ask a question to start one."));
    return;
  }
  list.replaceChildren(h("ul", { class: "chat-list" }, ...items.map((x) =>
    h("li", {},
      h("button", {
        type: "button", class: "chat-list__item", "aria-current": x.session_id === chat.sessionId ? "true" : null,
        onclick: async () => { dlg.close(); await openSession(x.session_id); },
      },
        h("span", { class: "chat-list__title" }, x.title),
        h("span", { class: "chat-list__meta" }, `${ago(x.updated_at)} · ${x.turn_count} ${x.turn_count === 1 ? "question" : "questions"}`))),
  )));
}

async function openSession(id) {
  let d;
  try { d = await api.session(id); } catch {
    toast("That chat could not be opened.");
    return;
  }
  source.pane.close();
  hidePopover();
  chat.turns = d.turns.map((t) => (t.answer
    ? { question: t.question, scope: null, resp: t.answer }
    : { question: t.question, scope: null, err: { kind: "error", message: "This answer was not saved." } }));
  chat.sessionId = d.session_id;
  chat.scope = null;
  chat.title = d.title;
  chat.draft = "";
  if (location.hash && location.hash !== "#/") location.hash = "#/";
  else viewAsk();
}

async function ask(question) {
  if (location.hash && location.hash !== "#/") location.hash = "#/";
  const turn = { question, scope: chat.scope, pending: true };
  chat.turns.push(turn);
  chat.draft = "";
  viewAsk();
  if (!chat.sessionId && api.mode === "live") {
    const s = await api.newSession().catch(() => null);
    chat.sessionId = s?.session_id || null;
  }
  const result = await api.chat({ question, session_id: chat.sessionId, case_id: turn.scope?.case_id });
  turn.pending = false;
  if (result.ok) {
    turn.resp = result.data;
    chat.sessionId = result.data.session_id || chat.sessionId;
  } else {
    turn.err = result;
  }
  viewAsk();
  // First answer: open its first source so people see where the claim comes from [L5-3, transparent nudge].
  if (turn.resp?.status === "answered" && chat.turns.filter((t) => t.resp?.status === "answered").length === 1 && window.matchMedia("(min-width: 1024px)").matches) {
    const c = turn.resp.citations[0];
    openCitation(c, turn.resp);
  }
}

function renderTurn(t, i) {
  const q = h("p", { class: "question" }, t.scope && h("span", { class: "question__scope" }, `About ${niceTitle(t.scope.title)}`), t.question);
  const turn = h("div", { class: "turn" }, q);
  const ctx = {
    question: t.question,
    verifyFirst: settings.verifyFirst,
    prose: true,
    onCite: (c) => openCitation(c, t.resp),
    onOpenJudgment: (c, resp) => openCitation(c, resp, true),
    onCopy: (resp) => copyAnswer(resp, t.question),
    onReport: (resp) => openReport(resp, t.question),
    onFeedback: (sentence, value) => saveFeedback(t.resp, sentence, value),
    onBrowse: () => { location.hash = "#/cases"; },
    onSettings: DEMO_ONLY ? null : openSettings,
    onRephrase: () => { chat.draft = t.question; viewAsk(); const ta = document.getElementById("question"); ta?.focus(); ta?.select(); },
    onRetry: () => { chat.turns.splice(i, 1); ask(t.question); },
  };
  if (t.pending) turn.append(renderChecking());
  else if (t.err) turn.append(renderError(t.err, ctx));
  else if (t.resp.status === "answered" && t.resp.sentences.length) turn.append(renderAnswer(t.resp, ctx));
  else turn.append(renderState(t.resp, ctx));
  return turn;
}

function openCitation(c, resp, whole = false) {
  const forCase = (resp?.citations || []).filter((x) => x.case_id === c.case_id);
  source.pane.open({ caseId: c.case_id, focus: whole ? [] : c.paragraphs, citations: forCase });
  if (whole && forCase.length) setTimeout(() => source.pane.scrollTo(forCase[0].paragraphs[0]), 300);
}

async function copyAnswer(resp, question) {
  const text = answerAsText(resp, question);
  try {
    await navigator.clipboard.writeText(text);
    toast("Copied, with the sources and the disclaimer.");
  } catch {
    download("answer.txt", text, "text/plain");
  }
}

/** Live: POST /feedback, tied to the answer's audit record. Demo, or if sending fails: kept on this device. */
async function saveFeedback(resp, sentence, value) {
  const sent = await api.feedback({ request_id: resp?.request_id, kind: "thumb", sentence, value });
  if (!sent) {
    const all = store.get("jr.feedback", []);
    all.push({ at: new Date().toISOString(), request_id: resp?.request_id, sentence, value });
    store.set("jr.feedback", all);
  }
  if (value) toast("Thanks. Feedback goes to the project team. It does not change answers automatically.");
}

// ---------- Report a problem [L10-G15, L10-G16, L21-2] ----------
function openReport(resp, question) {
  const dlg = document.getElementById("report-dialog");
  const cats = [
    ["wrong_fact", "A fact is wrong"], ["wrong_case", "It describes the wrong case"], ["wrong_outcome", "The outcome is wrong"],
    ["bad_citation", "A paragraph does not say what the sentence says"], ["missing", "Important information is missing"], ["other", "Something else"],
  ];
  const comment = h("textarea", { id: "report-comment", rows: "3", maxlength: "1000" });
  const form = h("form", { method: "dialog" },
    h("div", { class: "dialog__body" },
      h("h2", { id: "report-title" }, "Report a problem with this answer"),
      h("fieldset", {}, h("legend", {}, "What is wrong?"),
        ...cats.map(([v, label], i) => h("label", { class: "choice" }, h("input", { type: "radio", name: "cat", value: v, required: i === 0 }), label))),
      h("div", { class: "field" }, h("label", { for: "report-comment" }, "Details (optional). Please do not include your name or personal details."), comment),
      h("p", { class: "hint" }, `Reports are reviewed by the project team with the request ID ${resp.request_id}. They do not change answers automatically.`),
    ),
    h("div", { class: "dialog__actions" },
      h("button", { class: "btn", value: "cancel", formnovalidate: true }, "Cancel"),
      h("button", { class: "btn btn--primary", value: "send" }, "Send report")),
  );
  dlg.replaceChildren(form);
  dlg.onclose = async () => {
    if (dlg.returnValue !== "send") return;
    const cat = form.querySelector("input[name=cat]:checked")?.value || "other";
    const text = comment.value.slice(0, 1000);
    const sent = await api.feedback({ request_id: resp.request_id, kind: "report", category: cat, comment: text || null });
    if (sent) {
      toast("Report sent to the project team. It does not change answers automatically.");
      return;
    }
    const all = store.get("jr.reports", []);
    all.push({ at: new Date().toISOString(), request_id: resp.request_id, category: cat, comment: text, question });
    store.set("jr.reports", all);
    toast(api.mode === "live"
      ? "The report could not be sent, so it is saved on this device. You can download it from Settings."
      : "Report saved on this device (demo mode).");
  };
  dlg.showModal();
}

// ---------- Browse cases (direction D) ----------
async function viewCases() {
  const params = store.get("jr.caseFilters", {});
  const page = h("div", { class: "page" },
    h("h1", {}, "Browse cases"),
    h("p", { class: "page__lede" }, "Find a judgment, read it, or ask about it. Choosing a case keeps your questions to that judgment."),
  );
  if (liveWarning) page.append(h("p", { class: "notice notice--warn" }, liveWarning));
  const listCol = h("div", {});
  const statsCol = h("aside", { class: "stats", "aria-label": "About this collection" }, h("p", { class: "hint" }, "Loading counts…"));
  page.append(h("div", { class: "browse" }, listCol, statsCol));
  $main.replaceChildren(page);

  const sel = (name, label, options) => {
    const s = h("select", { id: `f-${name}`, name },
      h("option", { value: "" }, "Any"), ...options.map(([v, l]) => h("option", { value: v, selected: params[name] === v }, l)));
    return h("div", { class: "field" }, h("label", { for: `f-${name}` }, label), s);
  };
  const search = h("input", { id: "f-q", type: "search", value: params.q || "", placeholder: "Party name" });
  const filters = h("form", { class: "filters", role: "search", onsubmit: (e) => { e.preventDefault(); load(1); } },
    h("div", { class: "field" }, h("label", { for: "f-q" }, "Title contains"), search),
    sel("case_type", "Case type", ["civil", "criminal", "family", "labour", "service", "tax", "consumer", "constitutional", "other"].map((v) => [v, cap(v)])),
    sel("outcome", "Outcome", Object.entries(OUTCOME)),
    sel("language", "Original language", Object.entries(LANGUAGE)),
    h("button", { class: "btn", type: "submit" }, "Show cases"),
  );
  filters.addEventListener("change", () => load(1));
  const list = h("ul", { class: "case-list" });
  const more = h("div", {});
  listCol.append(filters, h("p", { class: "hint", id: "case-count", "aria-live": "polite" }), list, more);

  async function load(pageNo) {
    const f = Object.fromEntries(new FormData(filters).entries());
    f.q = search.value.trim();
    store.set("jr.caseFilters", f);
    let res;
    try {
      res = await api.cases({ ...f, page: pageNo, page_size: 20 });
    } catch {
      list.replaceChildren(h("li", { class: "notice" }, "I could not load the cases. Try again."));
      return;
    }
    if (pageNo === 1) list.replaceChildren();
    document.getElementById("case-count").textContent = `${res.total} ${res.total === 1 ? "case" : "cases"}`;
    for (const c of res.items) {
      list.append(h("li", { class: "case-row" }, h("button", { type: "button", onclick: () => { location.hash = `#/cases/${encodeURIComponent(c.case_id)}`; } },
        h("span", { class: "case-row__title" }, niceTitle(c.title)),
        h("span", { class: "case-row__meta" },
          h("span", {}, c.court), h("span", {}, formatDate(c.decision_date)), h("span", {}, OUTCOME[c.outcome] || c.outcome),
          h("span", {}, cap(c.case_type)),
          c.is_translation && h("span", { class: "tag" }, `Translated from ${LANGUAGE[c.language_original] || c.language_original}`)))));
    }
    more.replaceChildren();
    if (pageNo * 20 < res.total) more.append(h("button", { class: "btn", onclick: () => load(pageNo + 1) }, "Show more cases"));
    if (!res.total) list.append(h("li", { class: "notice" }, "No cases match these filters. Clear a filter to see more."));
  }
  load(1);

  try {
    const s = await api.stats();
    statsCol.replaceChildren(
      h("h2", { class: "section-title" }, `${s.total_cases} judgments in this collection`),
      h("p", { class: "stats__caption" }, s.note),
      barList("By case type", s.by_case_type, s.total_cases, cap),
      barList("By outcome", s.by_outcome, s.total_cases, (k) => OUTCOME[k] || k),
      barList("By original language", s.by_language, s.total_cases, (k) => LANGUAGE[k] || k),
      barList("By court", s.by_court, s.total_cases, (k) => k.replace("Supreme Court of India", "Supreme Court").replace("High Court of ", "").replace(" High Court", "") + (k.includes("High Court") ? " HC" : "")),
    );
  } catch {
    statsCol.replaceChildren(h("p", { class: "hint" }, "Counts are not available right now."));
  }
}

/** Single-series bar list: one colour, every value labelled, the list doubles as the table view. */
function barList(title, rows, total, label) {
  const max = Math.max(...rows.map((r) => r.count), 1);
  return h("section", {},
    h("h3", { class: "section-title" }, title),
    h("ul", { class: "barlist" }, ...rows.map((r) => h("li", { title: `${label(r.key)}: ${r.count} of ${total} (${Math.round((100 * r.count) / total)}%)` },
      h("span", { class: "barlist__label" }, label(r.key)),
      h("span", { class: "barlist__track", "aria-hidden": "true" }, h("span", { class: "barlist__bar", style: `display:block;width:${(100 * r.count) / max}%` })),
      h("span", { class: "barlist__n" }, r.count)))),
  );
}

async function viewCase(id) {
  const page = h("div", { class: "page" }, h("p", {}, h("a", { href: "#/cases" }, "Back to all cases")));
  $main.replaceChildren(page);
  let d;
  try {
    d = await api.caseDetail(id);
  } catch {
    page.append(h("p", { class: "notice" }, `I could not find the case ${id}.`));
    return;
  }
  const lang = LANGUAGE[d.language_original] || d.language_original;
  page.append(
    h("h1", {}, niceTitle(d.title)),
    h("div", { class: "case-detail" },
      h("div", { class: "answer__actions" },
        h("button", { class: "btn btn--primary", onclick: () => { chat.scope = { case_id: d.case_id, title: d.title }; location.hash = "#/"; setTimeout(() => document.getElementById("question")?.focus(), 50); } }, "Ask about this judgment"),
        h("button", { class: "btn", onclick: () => source.pane.open({ caseId: d.case_id }) }, svg("book"), "Read the judgment"),
        h("a", { class: "btn btn--quiet", href: d.source_url, target: "_blank", rel: "noopener" }, "Original (PDF)")),
      h("dl", { class: "kv" },
        h("dt", {}, "Court"), h("dd", {}, d.court),
        h("dt", {}, "Decided"), h("dd", {}, formatDate(d.decision_date)),
        h("dt", {}, "Outcome"), h("dd", {}, OUTCOME[d.outcome] || d.outcome),
        h("dt", {}, "Case type"), h("dd", {}, `${cap(d.case_type)}, ${d.category}`),
        d.bench?.length && [h("dt", {}, "Bench"), h("dd", {}, d.bench.join(", "))],
        d.neutral_citation && [h("dt", {}, "Citation"), h("dd", {}, d.neutral_citation)],
        d.statutes?.length && [h("dt", {}, "Laws cited"), h("dd", {}, d.statutes.join("; "))],
        h("dt", {}, "Language"), h("dd", {}, d.is_translation ? `${lang} original. You are reading an English translation (${TRANSLATION_METHOD[d.translation_method] || "method not recorded"}).` : "English"),
      ),
      d.summary && h("section", { class: "case-detail__summary" },
        h("h2", { class: "section-title" }, "Summary"),
        h("p", { class: "hint" }, "AI-generated summary. Not legal advice. It has not been checked sentence by sentence: read the judgment before relying on it."),
        h("p", {}, d.summary)),
    ),
  );
}

// ---------- About this tool (telescopic: summary, detail, deep dive) [L14-1, L10-G1, L10-G2, L12-4] ----------
function viewAbout() {
  const sec = (title, ...body) => h("details", {}, h("summary", {}, title), h("div", {}, ...body));
  const page = h("div", { class: "page about" },
    h("h1", {}, "About this tool"),
    h("p", { class: "about__summary" }, "A research prototype that answers questions about public Indian court judgments, and shows the paragraph behind every sentence."),
    h("p", { class: "about__detail" }, "It is built by students for a Human–AI Interaction course project. It is not legal advice, and it is not connected to the e-Courts system. It answers only from a fixed collection of public judgments, checks each sentence before showing it, and says so when it cannot find an answer."),
    h("div", { style: "margin-top:20px" },
      sec("How an answer is made",
        h("ol", {},
          h("li", {}, "Your question is matched to the most relevant paragraphs in the collection, by keywords and by meaning."),
          h("li", {}, "A language model writes an answer using only those paragraphs, and must cite a paragraph for every sentence."),
          h("li", {}, "Before you see anything, automatic checks remove citations to paragraphs it was not given, remove legal references that are not in the cited text, check that a sentence naming a case cites that case, check stated outcomes against the case record, and test each sentence against its paragraph."),
          h("li", {}, "Sentences that fail are removed. Sentences that pass every rule but cannot be confirmed are shown as ", h("strong", {}, "Not confirmed"), "."),
          h("li", {}, "If nothing survives, or the paragraphs are too weak a match, you are told it could not find the answer."),
        ),
        h("p", {}, "The checks are automatic and can miss errors. A ", h("strong", {}, "Checked"), " mark means the sentence passed the check against its paragraph. It does not mean a lawyer has reviewed it."),
      ),
      sec("How well it works",
        h("p", { class: "pending" }, "Not measured yet. After the evaluation, this section will report how often answers contain an error, how often citations point to the wrong paragraph, how often it wrongly says it cannot answer, and whether results differ for translated judgments. Each rate will be shown with its uncertainty."),
      ),
      sec("About the judgments",
        h("ul", {},
          h("li", {}, "About 200 public judgments: 140 written in English and 60 translated into English from nine Indian languages (Hindi, Punjabi, Malayalam, Marathi, Telugu, Tamil, Gujarati, Bengali and Odia)."),
          h("li", {}, "Most are from the Supreme Court of India; the rest are from seven High Courts. Counts describe this sample only, not Indian courts in general."),
          h("li", {}, "Translated judgments are marked wherever they are cited. The translation may differ from the original wording, so the original PDF is always linked."),
          h("li", {}, "Judgments naming people whose identity the law protects (for example, survivors of sexual offences and children) are excluded."),
        ),
      ),
      sec("What it will not do",
        h("ul", {},
          h("li", {}, "Advise you on your own case or predict whether you will win."),
          h("li", {}, "Answer from general legal knowledge, the internet, or judgments outside the collection."),
          h("li", {}, "Learn from you or change its answers for you. Everyone gets answers from the same rules."),
          h("li", {}, "Ask for your name, phone number or an account."),
        ),
      ),
      sec("Privacy",
        h("p", {}, "No sign-in. Questions and answers are logged without any identity so the team can audit the system. Feedback and reports you give stay on this device until the team collects them. Please do not type personal details into questions."),
      ),
      sec("Getting help",
        h("p", {}, "For advice on your situation, contact your District Legal Services Authority (DLSA), which gives free legal aid, or the National Legal Services Authority at ",
          h("a", { href: "https://nalsa.gov.in", target: "_blank", rel: "noopener" }, "nalsa.gov.in"), " (helpline 15100)."),
      ),
      sec("What's new",
        h("ul", {},
          h("li", {}, "December 2026: first prototype of the interface. Answers in demo mode are prepared examples."),
        ),
      ),
    ),
  );
  $main.replaceChildren(page);
}

// ---------- Settings [L10-G17] ----------
function openSettings() {
  const dlg = document.getElementById("settings-dialog");
  const modeDemo = h("input", { type: "radio", name: "mode", value: "demo", checked: settings.mode === "demo" });
  const modeLive = h("input", { type: "radio", name: "mode", value: "live", checked: settings.mode === "live" });
  const base = h("input", { id: "set-base", type: "url", value: settings.apiBase });
  const verify = h("input", { type: "checkbox", checked: settings.verifyFirst });
  const size = h("select", { id: "set-size" },
    ...[["normal", "Normal"], ["large", "Large"], ["larger", "Larger"]].map(([v, l]) => h("option", { value: v, selected: settings.size === v }, l)));
  const theme = h("select", { id: "set-theme" },
    ...[["auto", "Match my device"], ["light", "Light"], ["dark", "Dark"]].map(([v, l]) => h("option", { value: v, selected: settings.theme === v }, l)));
  const reports = store.get("jr.reports", []).length + store.get("jr.feedback", []).length;
  const form = h("form", { method: "dialog" },
    h("div", { class: "dialog__body" },
      h("h2", { id: "settings-title" }, "Settings"),
      h("div", { class: "field" }, h("label", { for: "set-size" }, "Text size"), size),
      h("div", { class: "field" }, h("label", { for: "set-theme" }, "Colours"), theme),
      h("label", { class: "toggle" }, verify, h("span", {}, h("strong", {}, "Read the source first"), h("br"),
        h("span", { class: "hint" }, "Each sentence stays hidden until you open its paragraph. Slower, but it helps you judge the answer yourself."))),
      !DEMO_ONLY && h("fieldset", {}, h("legend", {}, "Answers come from"),
        h("label", { class: "choice" }, modeDemo, h("span", {}, "Demo data", h("br"), h("span", { class: "hint" }, "Prepared example answers. Works offline."))),
        h("label", { class: "choice" }, modeLive, h("span", {}, "Live service", h("br"), h("span", { class: "hint" }, "The project's answer service (run: uv run rag serve)."))),
        h("div", { class: "field" }, h("label", { for: "set-base" }, "Live service address"), base)),
      h("div", {},
        h("p", { class: "hint" }, `${reports} reports and feedback items are saved on this device.`),
        h("button", { class: "btn btn--quiet", type: "button", onclick: () => download("judgment-reader-feedback.json", { reports: store.get("jr.reports", []), feedback: store.get("jr.feedback", []) }) }, "Download them")),
    ),
    h("div", { class: "dialog__actions" },
      h("button", { class: "btn", value: "cancel", formnovalidate: true }, "Cancel"),
      h("button", { class: "btn btn--primary", value: "save" }, "Save")),
  );
  dlg.replaceChildren(form);
  dlg.onclose = async () => {
    if (dlg.returnValue !== "save") return;
    const modeChanged = (modeLive.checked && !DEMO_ONLY ? "live" : "demo") !== settings.mode || base.value !== settings.apiBase;
    Object.assign(settings, {
      mode: modeLive.checked && !DEMO_ONLY ? "live" : "demo",
      apiBase: base.value || DEFAULTS.apiBase,
      verifyFirst: verify.checked,
      size: size.value,
      theme: theme.value,
    });
    store.set("jr.settings", settings);
    applyDisplaySettings();
    if (modeChanged) {
      chat.turns = [];
      chat.sessionId = null;
      chat.title = "";
      await connect();
    }
    route();
    toast("Settings saved.");
  };
  dlg.showModal();
}

function applyDisplaySettings() {
  const root = document.documentElement;
  if (settings.size === "normal") delete root.dataset.size; else root.dataset.size = settings.size;
  if (settings.theme === "auto") delete root.dataset.theme; else root.dataset.theme = settings.theme;
}

function cap(s) {
  return s ? s.charAt(0).toUpperCase() + s.slice(1).replace(/_/g, " ") : "";
}
