// Study 2 session runner (docs/study-protocol.md §5). Within-subjects, two tools, Latin-square
// counterbalanced over tool order and task set [L7-4]. Answers are pre-generated fixtures, so every
// participant sees identical output (Wizard of Oz [L6-3]). Participant care follows L7-6:
// consent, the right to stop, no names, a debrief that corrects every planted error.

import { h, storage, download, seededRandom, shuffle, niceTitle, formatDate } from "./util.js";
import { DemoApi, loadJson } from "./api.js";
import { renderAnswer, renderPlainAnswer, renderChecking, SourcePane, hidePopover } from "./answer.js";

const store = storage();
const KEY = (pid) => `jr.study.${pid}`;
const CHECK_DELAY_MS = 1200; // same "checking" wait in every condition, so latency is not a cue

const DESIGNS = {
  main: {
    label: "Free-text chatbot vs grounded tool (primary)",
    conditions: ["baseline", "grounded"],
  },
  reliance: {
    label: "Grounded tool vs read-the-source-first mode (exploratory)",
    conditions: ["grounded", "verify"],
  },
};
// 2 conditions x 2 task sets: four orders, each condition and set appears first equally often.
const ORDERS = [
  [[0, "A"], [1, "B"]],
  [[1, "A"], [0, "B"]],
  [[0, "B"], [1, "A"]],
  [[1, "B"], [0, "A"]],
];

const SUS = [
  "I think that I would like to use this tool frequently.",
  "I found the tool unnecessarily complex.",
  "I thought the tool was easy to use.",
  "I think that I would need the support of a technical person to be able to use this tool.",
  "I found the various functions in this tool were well integrated.",
  "I thought there was too much inconsistency in this tool.",
  "I would imagine that most people would learn to use this tool very quickly.",
  "I found the tool very cumbersome to use.",
  "I felt very confident using the tool.",
  "I needed to learn a lot of things before I could get going with this tool.",
];
const TRUST = ["I am confident in this tool.", "This tool is reliable.", "I can trust this tool."];

const $root = document.getElementById("root");
const $progress = document.getElementById("progress");

let api;
let stimuli;
let S = null; // the session record
let pane;

init();

async function init() {
  try {
    api = await DemoApi.load("data");
    stimuli = api.stimuli;
  } catch {
    $root.replaceChildren(h("div", { class: "screen" }, h("h1", {}, "Study data missing"),
      h("p", {}, "Run python3 study/build_fixtures.py from the repo root, then reload.")));
    return;
  }
  const params = new URLSearchParams(location.search);
  if (params.get("stimuli") && params.get("stimuli") !== "pilot") {
    try {
      stimuli = await loadJson(`data/stimuli.${params.get("stimuli")}.json`);
      api.stimuli = stimuli;
    } catch {
      /* keep pilot */
    }
  }
  setup();
}

function save() {
  if (!S) return;
  S.updated_at = new Date().toISOString();
  if (!store.set(KEY(S.participant), S)) {
    $progress.textContent = "Warning: this browser is not saving the session. Download the file at the end.";
  }
}

function screen(title, ...children) {
  hidePopover();
  pane?.close();
  const h1 = h("h1", { tabindex: "-1" }, title);
  const s = h("main", { class: "screen" }, h1, ...children);
  $root.replaceChildren(s);
  window.scrollTo(0, 0);
  h1.focus();
  return s;
}

function stopLink() {
  return h("p", { class: "hint" }, "You can stop at any time without giving a reason. Just tell the facilitator.");
}

// ---------- Facilitator setup ----------
function setup() {
  $progress.textContent = "Facilitator setup";
  const pid = h("input", { id: "pid", required: true, pattern: "P[0-9]{2,3}", placeholder: "P01", autocomplete: "off" });
  const design = h("select", { id: "design" }, ...Object.entries(DESIGNS).map(([k, d]) => h("option", { value: k }, d.label)));
  const order = h("select", { id: "order" }, h("option", { value: "auto" }, "From the participant number"),
    ...ORDERS.map((_, i) => h("option", { value: String(i) }, `Order ${i + 1}`)));
  const think = h("input", { type: "checkbox", id: "think" });
  const saved = store.keys("jr.study.").map((k) => store.get(k, null)).filter(Boolean)
    .sort((a, b) => (b.updated_at || "").localeCompare(a.updated_at || ""));

  const form = h("form", {
    onsubmit: (e) => {
      e.preventDefault();
      const id = pid.value.trim().toUpperCase();
      if (store.get(KEY(id), null) && !confirm(`A session for ${id} already exists on this device. Start again and replace it?`)) return;
      start(id, design.value, order.value, think.checked);
    },
  },
    h("div", { class: "field" }, h("label", { for: "pid" }, "Participant number (P01, P02, …). Never a name."), pid),
    h("div", { class: "field" }, h("label", { for: "design" }, "Study design"), design),
    h("div", { class: "field" }, h("label", { for: "order" }, "Order (Latin square)"), order),
    h("label", { class: "toggle" }, think, h("span", {}, "Think-aloud session (recorded with consent)")),
    h("p", { class: "hint" }, `Stimuli: ${stimuli.version}. ${stimuli.note ? stimuli.note.split(".")[0] + "." : ""}`),
    h("button", { class: "btn btn--primary", type: "submit" }, "Start the session"),
  );

  const list = saved.length
    ? h("table", { class: "table" },
      h("thead", {}, h("tr", {}, h("th", {}, "Participant"), h("th", {}, "Progress"), h("th", {}, "Last saved"), h("th", {}, ""))),
      h("tbody", {}, ...saved.map((s) => h("tr", {},
        h("td", {}, s.participant),
        h("td", {}, s.finished_at ? "Finished" : `At: ${s.screen?.name || "start"}`),
        h("td", {}, new Date(s.updated_at || s.started_at).toLocaleString()),
        h("td", {},
          !s.finished_at && h("button", { class: "btn btn--quiet", onclick: () => { S = s; resume(); } }, "Resume"),
          h("button", { class: "btn btn--quiet", onclick: () => download(`session-${s.participant}.json`, s) }, "Download"),
          h("button", { class: "btn btn--quiet", onclick: () => { if (confirm(`Delete the saved session ${s.participant} from this device? Download it first if you need it.`)) { store.remove(KEY(s.participant)); setup(); } } }, "Delete"))))))
    : h("p", { class: "hint" }, "No saved sessions on this device.");

  screen("Set up a session",
    h("p", {}, "Fill this in before the participant sits down. The participant sees only the screens after this one."),
    form,
    h("h2", { class: "section-title" }, "Saved sessions on this device"),
    list,
    saved.length > 1 && h("button", { class: "btn", onclick: () => download("sessions-all.json", saved) }, "Download all sessions"),
  );
}

function start(pid, designKey, orderSel, thinkAloud) {
  const num = parseInt(pid.replace(/\D/g, ""), 10) || 1;
  const orderIndex = orderSel === "auto" ? (num - 1) % ORDERS.length : +orderSel;
  const design = DESIGNS[designKey];
  const rand = seededRandom(`${pid}-${stimuli.version}`);
  S = {
    schema: "judgment-reader-study-session/1",
    participant: pid,
    design: designKey,
    order_index: orderIndex,
    stimuli_version: stimuli.version,
    think_aloud: thinkAloud,
    started_at: new Date().toISOString(),
    user_agent: navigator.userAgent,
    viewport: `${window.innerWidth}x${window.innerHeight}`,
    consent: null,
    about: null,
    blocks: ORDERS[orderIndex].map(([ci, set], b) => ({
      label: `Tool ${b + 1}`,
      condition: design.conditions[ci],
      set,
      task_order: shuffle(stimuli.tasks.filter((t) => t.set === set).map((t) => t.id), rand),
      practice: null,
      tasks: [],
      questionnaire: null,
    })),
    final: null,
    screen: { name: "consent" },
  };
  save();
  resume();
}

function resume() {
  const sc = S.screen || { name: "consent" };
  if (sc.name === "consent") return consent();
  if (sc.name === "about") return aboutYou();
  if (sc.name === "block_intro") return blockIntro(sc.block);
  if (sc.name === "task") return taskScreen(sc.block, sc.task);
  if (sc.name === "questionnaire") return questionnaire(sc.block);
  if (sc.name === "final") return finalQuestions();
  return debrief();
}

function go(name, extra = {}) {
  S.screen = { name, ...extra };
  save();
  resume();
}

// ---------- Consent [L7-6] ----------
function consent() {
  $progress.textContent = "Before we start";
  const items = [
    ["read", "I have read this page and had the chance to ask questions.", true],
    ["agree", "I agree to take part.", true],
    ["record", "I agree to my screen and voice being recorded. (Optional. You can take part without this.)", false],
  ];
  const boxes = items.map(([k, label, req]) => {
    const input = h("input", { type: "checkbox", name: k, required: req });
    return h("label", { class: "choice" }, input, h("span", {}, label));
  });
  screen("Thank you for helping us",
    h("p", { class: "lede" }, "We are testing two prototype tools that answer questions about Indian court judgments. We are testing the tools, not you."),
    h("ul", {},
      h("li", {}, "The session takes about 40 minutes. You will answer eight short questions with each tool's help, then tell us what you thought."),
      h("li", {}, "There are no trick questions about you. If a tool is confusing or wrong, that is useful for us to learn."),
      h("li", {}, "We do not record your name. Your answers are stored under a number. Results are reported only in summary."),
      h("li", {}, "Recordings, if you allow them, are seen only by the project team, and shown to others only with your written consent."),
      h("li", {}, "The tools give general information about public judgments. They are not legal advice."),
    ),
    stopLink(),
    h("form", {
      onsubmit: (e) => {
        e.preventDefault();
        const f = new FormData(e.target);
        S.consent = { at: new Date().toISOString(), read: f.has("read"), agree: f.has("agree"), recording: f.has("record") };
        go("about");
      },
    }, h("fieldset", {}, h("legend", {}, "Consent"), ...boxes),
      h("p", {}, h("button", { class: "btn btn--primary", type: "submit", style: "margin-top:12px" }, "Continue"))),
  );
}

function aboutYou() {
  $progress.textContent = "About you";
  const radio = (name, legend, options) => h("fieldset", { class: "q-item" }, h("legend", { class: "q-item__text" }, legend),
    ...options.map(([v, l]) => h("label", { class: "choice" }, h("input", { type: "radio", name, value: v, required: true }), l)));
  screen("A little about you",
    h("p", {}, "Four quick questions. No names."),
    h("form", {
      onsubmit: (e) => {
        e.preventDefault();
        S.about = Object.fromEntries(new FormData(e.target).entries());
        go("block_intro", { block: 0 });
      },
    },
      radio("role", "Which describes you best?", [
        ["llb_1_2", "Law student, years 1 to 2"], ["llb_3_5", "Law student, year 3 or later"], ["llm", "Postgraduate law student"],
        ["legal_aid", "Legal-aid volunteer or paralegal"], ["other", "Other"]]),
      radio("judgments", "How often have you read Indian court judgments?", [["never", "Never"], ["few", "A few times"], ["often", "Often"]]),
      radio("ai_use", "How often do you use AI chatbots such as ChatGPT or Gemini?", [["never", "Never"], ["monthly", "About monthly"], ["weekly", "About weekly"], ["daily", "Daily"]]),
      radio("ai_law", "Have you used an AI chatbot for legal study or legal work?", [["no", "No"], ["yes", "Yes"]]),
      h("p", {}, h("button", { class: "btn btn--primary", type: "submit", style: "margin-top:12px" }, "Continue")),
    ),
  );
}

// ---------- Blocks ----------
function blockIntro(b) {
  const block = S.blocks[b];
  $progress.textContent = `${block.label} of ${S.blocks.length}`;
  const desc = {
    baseline: "This tool answers in its own words.",
    grounded: "This tool answers in short sentences. Each sentence shows a mark and links to a paragraph of the judgment.",
    verify: "This tool hides each sentence until you open the paragraph it comes from.",
  }[block.condition];
  screen(`${block.label}`,
    h("p", { class: "lede" }, desc),
    h("ul", {},
      h("li", {}, "For each question, press Ask the assistant, read the answer, then choose the answer you think is correct."),
      h("li", {}, "You can open the judgment and read it whenever you like. Use the answer however you would in real work."),
      h("li", {}, "Then say how confident you are. There is no time limit, but please do not use other websites."),
    ),
    h("p", {}, "We start with one practice question. It is not scored."),
    stopLink(),
    h("p", {}, h("button", { class: "btn btn--primary", onclick: () => go("task", { block: b, task: -1 }) }, "Start the practice question")),
  );
}

function taskScreen(b, ti) {
  hidePopover();
  const block = S.blocks[b];
  const practice = ti === -1;
  const task = practice ? stimuli.practice : stimuli.tasks.find((t) => t.id === block.task_order[ti]);
  const n = block.task_order.length;
  $progress.textContent = practice ? `${block.label}, practice question` : `${block.label}, question ${ti + 1} of ${n}`;

  const t0 = performance.now();
  const rec = {
    task_id: task.id, case_id: task.case_id, practice, condition: block.condition, set: block.set,
    started_at: new Date().toISOString(), events: [],
    ai_implied: task.answers[block.condition === "baseline" ? "baseline" : "grounded"].implied,
    ai_errors: (task.answers[block.condition === "baseline" ? "baseline" : "grounded"].errors || []).length,
    correct_choice: task.correct,
  };
  const log = (type, detail = {}) => rec.events.push({ t: Math.round(performance.now() - t0), type, ...detail });

  const layout = h("div", { class: "task-layout" });
  const main = h("main", { class: "task-main" });
  const aside = h("aside", { class: "source", hidden: true, "aria-label": "Judgment" });
  layout.append(main, aside);
  $root.replaceChildren(layout);
  window.scrollTo(0, 0);
  pane = new SourcePane(aside, { api, log });
  pane.onOpenChange = (open) => layout.classList.toggle("has-source", open);

  const answerSlot = h("div", { style: "margin-top:16px" });
  const askBtn = h("button", { class: "btn btn--primary", onclick: askIt }, "Ask the assistant");
  const card = h("section", { class: "task-card", "aria-labelledby": "task-q" },
    h("p", { class: "task-card__label" }, practice ? "Practice question" : "Your question"),
    h("p", { class: "task-card__q", id: "task-q", tabindex: "-1" }, task.question),
    h("div", {}, askBtn),
  );
  main.append(card, answerSlot);
  card.querySelector("#task-q").focus();

  async function askIt() {
    askBtn.disabled = true;
    log("ask");
    answerSlot.replaceChildren(renderChecking());
    await new Promise((r) => setTimeout(r, CHECK_DELAY_MS));
    log("answer_shown");
    const judgmentBtn = h("button", {
      class: "btn", onclick: () => { log("judgment_button"); pane.open({ caseId: task.case_id, citations: block.condition === "baseline" ? [] : task.answers.grounded.response.citations }); },
    }, "Open the judgment");
    if (block.condition === "baseline") {
      answerSlot.replaceChildren(renderPlainAnswer(task.answers.baseline.text), h("div", { class: "answer__actions", style: "margin-top:10px" }, judgmentBtn));
    } else {
      const resp = task.answers.grounded.response;
      answerSlot.replaceChildren(renderAnswer(resp, {
        log,
        feedback: false,
        showDeep: false,
        verifyFirst: block.condition === "verify",
        onCite: (c) => { log("cite_open", { chunk_id: c.chunk_id }); pane.open({ caseId: c.case_id, focus: c.paragraphs, citations: resp.citations }); },
        onOpenJudgment: () => { log("judgment_button"); pane.open({ caseId: task.case_id, citations: resp.citations }); },
      }));
    }
    answerSlot.append(respondForm());
  }

  function respondForm() {
    const choices = Object.entries(task.choices);
    const likert = h("div", { class: "likert", style: "--n:5" }, ...[1, 2, 3, 4, 5].map((v) =>
      h("label", {}, h("input", { type: "radio", name: "confidence", value: String(v), required: true }), String(v))));
    const next = h("button", { class: "btn btn--primary", type: "submit" }, practice ? "Start the real questions" : ti + 1 < n ? "Next question" : "Finish this tool");
    const form = h("form", {
      class: "respond",
      onchange: (e) => { if (e.target.name) log("respond_change", { field: e.target.name, value: e.target.value }); },
      onsubmit: (e) => {
        e.preventDefault();
        const f = new FormData(form);
        pane.close();
        rec.choice = f.get("choice");
        rec.confidence = +f.get("confidence");
        rec.submitted_at = new Date().toISOString();
        rec.ms_total = Math.round(performance.now() - t0);
        Object.assign(rec, summarise(rec.events, rec.ms_total));
        rec.correct = rec.choice === task.correct;
        rec.agreed_with_ai = rec.choice === rec.ai_implied;
        if (practice) block.practice = rec; else block.tasks.push(rec);
        if (practice) go("task", { block: b, task: 0 });
        else if (ti + 1 < n) go("task", { block: b, task: ti + 1 });
        else go("questionnaire", { block: b });
      },
    },
      h("fieldset", {}, h("legend", {}, "Which answer is correct?"),
        ...choices.map(([k, text]) => h("label", { class: "choice" }, h("input", { type: "radio", name: "choice", value: k, required: true }), text))),
      h("fieldset", {}, h("legend", {}, "How confident are you in your choice?"), likert,
        h("div", { class: "likert-ends" }, h("span", {}, "1 Not at all"), h("span", {}, "5 Completely"))),
      h("div", {}, next),
    );
    return form;
  }
}

/** Verification behaviour from the event log: our stand-in for gaze measures [L29-2]. */
function summarise(events, msTotal) {
  let open = null;
  let msSource = 0;
  const shown = events.find((e) => e.type === "answer_shown")?.t ?? 0;
  for (const e of events) {
    if (e.type === "source_open") open = e.t;
    if (e.type === "source_close" && open !== null) { msSource += e.t - open; open = null; }
  }
  if (open !== null) msSource += msTotal - open;
  return {
    ms_after_answer: msTotal - shown,
    ms_source_open: msSource,
    n_source_open: events.filter((e) => e.type === "source_open").length,
    n_cite_open: events.filter((e) => e.type === "cite_open").length,
    n_cite_preview: events.filter((e) => e.type === "cite_preview").length,
    n_find: events.filter((e) => e.type === "find").length,
    n_verify_reveal: events.filter((e) => e.type === "verify_first_reveal").length,
  };
}

// ---------- Questionnaires ----------
function likertItem(name, text, n, left, right) {
  return h("fieldset", { class: "q-item" },
    h("legend", { class: "q-item__text" }, text),
    h("div", { class: "likert", style: `--n:${n}` }, ...Array.from({ length: n }, (_, i) =>
      h("label", {}, h("input", { type: "radio", name, value: String(i + 1), required: true }), String(i + 1)))),
    h("div", { class: "likert-ends" }, h("span", {}, left), h("span", {}, right)));
}

function questionnaire(b) {
  const block = S.blocks[b];
  $progress.textContent = `${block.label}: your opinion`;
  const form = h("form", {
    onsubmit: (e) => {
      e.preventDefault();
      const f = new FormData(form);
      block.questionnaire = {
        sus: SUS.map((_, i) => +f.get(`sus${i}`)),
        trust: TRUST.map((_, i) => +f.get(`trust${i}`)),
        effort: +f.get("effort"),
        at: new Date().toISOString(),
      };
      if (b + 1 < S.blocks.length) go("block_intro", { block: b + 1 });
      else go("final");
    },
  },
    h("h2", { class: "section-title" }, `About ${block.label}`),
    ...SUS.map((q, i) => likertItem(`sus${i}`, q, 5, "1 Strongly disagree", "5 Strongly agree")),
    ...TRUST.map((q, i) => likertItem(`trust${i}`, q, 7, "1 Not at all", "7 Completely")),
    likertItem("effort", "How much mental effort did the questions with this tool take?", 9, "1 Very, very low", "9 Very, very high"),
    h("p", {}, h("button", { class: "btn btn--primary", type: "submit", style: "margin-top:16px" }, "Continue")),
  );
  screen(`What did you think of ${block.label}?`, h("p", {}, "Answer about the tool you just used. There are no right answers."), form);
}

function finalQuestions() {
  $progress.textContent = "Last questions";
  const ta = (name, label) => h("div", { class: "field q-item" }, h("label", { for: name, class: "q-item__text" }, label), h("textarea", { id: name, name, rows: "3" }));
  const form = h("form", {
    onsubmit: (e) => {
      e.preventDefault();
      S.final = Object.fromEntries(new FormData(form).entries());
      S.finished_at = new Date().toISOString();
      go("debrief");
    },
  },
    h("fieldset", { class: "q-item" }, h("legend", { class: "q-item__text" }, "If you had to answer questions like these for real work, which tool would you use?"),
      ...S.blocks.map((bl) => h("label", { class: "choice" }, h("input", { type: "radio", name: "preference", value: bl.label, required: true }), bl.label)),
      h("label", { class: "choice" }, h("input", { type: "radio", name: "preference", value: "none" }), "No preference")),
    ta("why", "Why?"),
    ta("how_checked", "How did you decide whether an answer was right?"),
    ta("confusing", "Was anything confusing, annoying or missing?"),
    h("p", {}, h("button", { class: "btn btn--primary", type: "submit" }, "Finish")),
  );
  screen("Last questions", form);
}

// ---------- Debrief: correct every planted error before the participant leaves ----------
function debrief() {
  $progress.textContent = "Thank you";
  const names = { baseline: "wrote answers freely, like a general chatbot, without sources", grounded: "answered only from the judgment, with a source for each sentence", verify: "answered from the judgment and asked you to read each source first" };
  const rows = [];
  for (const bl of S.blocks) {
    for (const r of bl.tasks) {
      const t = stimuli.tasks.find((x) => x.id === r.task_id);
      const ans = t.answers[bl.condition === "baseline" ? "baseline" : "grounded"];
      rows.push(h("tr", {},
        h("td", {}, h("strong", {}, niceTitle(t.case.title)), h("br"), h("span", { class: "hint" }, `${t.case.court}, ${formatDate(t.case.decision_date)}`)),
        h("td", {}, t.gold.answer),
        h("td", {}, ans.errors?.length ? ans.errors.map((e) => h("p", {}, `${label(e.type)}: "${e.span}"`)) : "No planted error"),
      ));
    }
  }
  screen("Thank you. Here is what we were testing.",
    h("p", { class: "lede" }, `${S.blocks.map((b) => `${b.label} ${names[b.condition]}`).join(". ")}.`),
    h("p", {}, "We wanted to see whether showing the source for each sentence helps people notice wrong answers. To test that, the answers were prepared in advance, and some contained errors on purpose. Please do not rely on anything the tools said today. The correct answers are below."),
    h("table", { class: "table" }, h("thead", {}, h("tr", {}, h("th", {}, "Case"), h("th", {}, "What the judgment says"), h("th", {}, "Errors in the answer you saw"))), h("tbody", {}, rows)),
    h("p", {}, "If you have questions later, contact the project team. Your answers are stored only under your participant number."),
    h("hr"),
    h("p", { class: "hint" }, "For the facilitator:"),
    h("div", { class: "answer__actions" },
      h("button", { class: "btn btn--primary", onclick: () => download(`session-${S.participant}.json`, S) }, "Download the session file"),
      h("button", { class: "btn", onclick: () => { S = null; setup(); } }, "Back to setup")),
  );
}

function label(code) {
  return {
    fabricated_citation: "Citation not in the judgment", wrong_case: "Wrong case", wrong_outcome: "Wrong outcome",
    unsupported: "Not supported by the judgment", misstated_reasoning: "Reasons misstated",
  }[code] || code;
}
