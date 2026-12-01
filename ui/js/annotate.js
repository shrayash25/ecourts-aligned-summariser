// Study 1: claim-level validation by law students (docs/study-protocol.md §4).
// Each answer (from any system: free-text baseline, RAG without guardrails, guarded RAG) is split
// into claims. The annotator labels every claim against the judgment. The system that produced an
// answer is never shown, and the order is shuffled per annotator. Labels follow PRD R34.

import { h, storage, download, seededRandom, shuffle, splitSentences, niceTitle, formatDate } from "./util.js";
import { DemoApi, loadJson } from "./api.js";
import { SourcePane } from "./answer.js";

const store = storage();
const KEY = (id) => `jr.annot.${id}`;
const LABELS = [
  ["correct", "Correct", "The judgment says this."],
  ["fabricated_citation", "Citation not in the judgment", "A case, statute or section is cited that the judgment does not contain."],
  ["wrong_case", "Wrong case", "True of some case, but not of this judgment."],
  ["wrong_outcome", "Wrong outcome", "The result (allowed, dismissed, amount, order) is misstated."],
  ["unsupported", "Not supported", "The judgment does not say this, though it does not contradict it either."],
  ["misstated_reasoning", "Reasons misstated", "The court's reasons are misrepresented or contradicted."],
  ["cannot_judge", "Cannot judge", "Use sparingly, and say why in the note."],
];

const $root = document.getElementById("root");
const $progress = document.getElementById("progress");
let api;
let stimuli;
let A = null;
let pane;

init();

async function init() {
  try {
    api = await DemoApi.load("data");
    stimuli = api.stimuli;
    const name = new URLSearchParams(location.search).get("stimuli");
    if (name && name !== "pilot") {
      stimuli = await loadJson(`data/stimuli.${name}.json`);
      api.stimuli = stimuli;
    }
  } catch {
    $root.replaceChildren(h("div", { class: "screen" }, h("h1", {}, "Validation data missing"),
      h("p", {}, "Run python3 study/build_fixtures.py from the repo root, then reload.")));
    return;
  }
  setup();
}

/** Every (task, system) pair becomes one item. Claims are fixed at build time so all annotators label the same units. */
function buildItems() {
  const items = [];
  for (const t of stimuli.tasks) {
    for (const [system, ans] of Object.entries(t.answers)) {
      let claims;
      if (ans.response) {
        if (ans.response.status !== "answered") claims = [{ text: `[No answer: ${ans.response.message || ans.response.status}]`, abstained: true }];
        else claims = ans.response.sentences.map((s) => {
          const paras = s.citations.map((id) => id.split("#p")[1]).filter(Boolean);
          return { text: s.text, cites: paras };
        });
      } else {
        claims = splitSentences(ans.text).map((text) => ({ text }));
      }
      items.push({ key: `${t.id}:${system}`, task_id: t.id, system, case_id: t.case_id, claims });
    }
  }
  return items;
}

function save() {
  A.updated_at = new Date().toISOString();
  store.set(KEY(A.annotator), A);
}

function setup() {
  $progress.textContent = "Setup";
  const id = h("input", { id: "aid", required: true, pattern: "A[0-9]{1,3}", placeholder: "A1", autocomplete: "off" });
  const saved = store.keys("jr.annot.").map((k) => store.get(k, null)).filter(Boolean);
  $root.replaceChildren(h("main", { class: "screen" },
    h("h1", {}, "Check answers against the judgment"),
    h("p", { class: "lede" }, "You will see answers to questions about real judgments. Some are right and some contain errors. Label every claim against the judgment text."),
    h("ul", {},
      h("li", {}, "Judge each claim only against the judgment shown on the right, not against what you know of the law."),
      h("li", {}, "You will not be told which system wrote an answer. Please do not guess or discuss it with other annotators."),
      h("li", {}, "Work alone. Take breaks. Your labels are saved on this device after each answer."),
    ),
    h("h2", { class: "section-title" }, "Labels"),
    h("table", { class: "table" }, h("tbody", {}, ...LABELS.map(([, l, d]) => h("tr", {}, h("th", {}, l), h("td", {}, d))))),
    h("p", {}, "After the claims, say whether the answer leaves out something important that the question asked for."),
    h("form", {
      onsubmit: (e) => {
        e.preventDefault();
        const aid = id.value.trim().toUpperCase();
        A = store.get(KEY(aid), null);
        if (!A || A.stimuli_version !== stimuli.version) {
          const rand = seededRandom(`${aid}-${stimuli.version}`);
          const items = buildItems();
          A = {
            schema: "judgment-reader-annotation/1",
            annotator: aid,
            stimuli_version: stimuli.version,
            started_at: new Date().toISOString(),
            order: shuffle(items.map((i) => i.key), rand),
            items: Object.fromEntries(items.map((i) => [i.key, { ...i, labels: null }])),
          };
          save();
        }
        next();
      },
    },
      h("div", { class: "field" }, h("label", { for: "aid" }, "Annotator code (A1, A2, …). Never a name."), id),
      h("p", {}, h("button", { class: "btn btn--primary", type: "submit", style: "margin-top:12px" }, "Start or continue"))),
    saved.length > 0 && h("div", {},
      h("h2", { class: "section-title" }, "Saved on this device"),
      h("ul", {}, ...saved.map((s) => {
        const done = Object.values(s.items).filter((i) => i.labels).length;
        return h("li", {}, `${s.annotator}: ${done} of ${s.order.length} answers labelled `,
          h("button", { class: "btn btn--quiet", onclick: () => download(`annotations-${s.annotator}.json`, s) }, "Download"));
      }))),
  ));
}

function next() {
  const idx = A.order.findIndex((k) => !A.items[k].labels);
  if (idx === -1) return finished();
  item(idx);
}

function item(idx) {
  const it = A.items[A.order[idx]];
  const task = stimuli.tasks.find((t) => t.id === it.task_id);
  $progress.textContent = `Answer ${idx + 1} of ${A.order.length}`;
  const t0 = performance.now();

  const layout = h("div", { class: "task-layout has-source" });
  const main = h("main", { class: "task-main" });
  const aside = h("aside", { class: "source source--pinned", "aria-label": "Judgment" });
  layout.append(main, aside);
  $root.replaceChildren(layout);
  window.scrollTo(0, 0);
  pane = new SourcePane(aside, { api });
  pane.close = () => {}; // the judgment stays open while annotating
  aside.hidden = true;
  pane.open({ caseId: it.case_id, label: "Judge every claim against this text" });

  const showGold = h("input", { type: "checkbox" });
  showGold.addEventListener("change", () => pane.open({ caseId: it.case_id, gold: showGold.checked ? task.gold.paragraphs : [], focus: showGold.checked ? task.gold.paragraphs.slice(0, 1) : [], label: "Judge every claim against this text" }));

  const form = h("form", {
    onsubmit: (e) => {
      e.preventDefault();
      const f = new FormData(form);
      it.labels = it.claims.map((_, i) => ({ label: f.get(`l${i}`), note: (f.get(`n${i}`) || "").slice(0, 500) }));
      it.omission = f.get("omission");
      it.omission_note = (f.get("omission_note") || "").slice(0, 500);
      it.ms = Math.round(performance.now() - t0);
      it.done_at = new Date().toISOString();
      save();
      next();
    },
  },
    ...it.claims.map((c, i) => h("div", { class: "claim-label" },
      h("p", { class: "claim-label__text" }, h("strong", {}, `Claim ${i + 1}. `), c.text, c.cites?.length ? h("span", { class: "hint" }, ` (cites ¶${c.cites.join(", ¶")})`) : ""),
      h("div", { class: "field" },
        h("label", { for: `l${i}` }, "Label"),
        h("select", { id: `l${i}`, name: `l${i}`, required: true }, h("option", { value: "" }, "Choose a label"), ...LABELS.map(([v, l]) => h("option", { value: v }, l)))),
      h("div", { class: "field" }, h("label", { for: `n${i}` }, "Note (optional; required for Cannot judge)"), h("input", { id: `n${i}`, name: `n${i}` })),
    )),
    h("fieldset", { class: "q-item" }, h("legend", { class: "q-item__text" }, "Does the answer leave out something important the question asked for?"),
      h("label", { class: "choice" }, h("input", { type: "radio", name: "omission", value: "no", required: true }), "No"),
      h("label", { class: "choice" }, h("input", { type: "radio", name: "omission", value: "yes" }), "Yes"),
      h("div", { class: "field" }, h("label", { for: "omission_note" }, "If yes, what is missing?"), h("input", { id: "omission_note", name: "omission_note" }))),
    h("div", { class: "answer__actions", style: "margin-top:16px" },
      h("button", { class: "btn btn--primary", type: "submit" }, "Save and go to the next answer"),
      h("button", { class: "btn btn--quiet", type: "button", onclick: () => download(`annotations-${A.annotator}.json`, A) }, "Download my labels so far")),
  );
  form.addEventListener("change", (e) => {
    if (e.target.tagName === "SELECT" && e.target.value === "cannot_judge") {
      form.querySelector(`#n${e.target.id.slice(1)}`).required = true;
    }
  });

  main.append(
    h("section", { class: "task-card" },
      h("p", { class: "task-card__label" }, "Question"),
      h("p", { class: "task-card__q" }, task.question),
      h("p", { class: "hint" }, `${niceTitle(task.case.title)}, ${task.case.court}, ${formatDate(task.case.decision_date)}`),
      h("label", { class: "toggle" }, showGold, h("span", {}, "Mark the paragraphs the reference answer relies on"))),
    h("h2", { class: "section-title", style: "margin-top:20px" }, "Answer to check, claim by claim"),
    form,
  );
}

function finished() {
  $progress.textContent = "Done";
  $root.replaceChildren(h("main", { class: "screen" },
    h("h1", {}, "All answers are labelled. Thank you."),
    h("p", {}, "Download your labels and send the file to the study lead. Do not share it with other annotators."),
    h("p", {}, h("button", { class: "btn btn--primary", onclick: () => download(`annotations-${A.annotator}.json`, A) }, "Download my labels")),
  ));
}
