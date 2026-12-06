// Rendering of answers, answer states and the source pane. Shared by the app and the study.
// Rules (docs/hci-course-context.md, docs/ui-ux-directions.md §5):
//  - one claim per line; status mark first and most salient; icon + words [L3-1, L3-2]
//  - checking is one hover or tap away [L20-R3]; the source opens beside the answer, not in a new tab [P1]
//  - first-person uncertainty only where it is true [L20-R6]; no confidence percentages [L20-R2]
//  - every state (answered, abstained, refused, busy, error) is designed [L12-1]

import { h, svg, DEMO_ONLY, formatDate, niceTitle, shortTitle, OUTCOME, LANGUAGE, TRANSLATION_METHOD, escapeRegExp } from "./util.js";

const LEGAL_AID = () =>
  h("div", { class: "legal-aid" },
    h("h3", {}, "Free legal help"),
    h("ul", {},
      h("li", {}, "Your District Legal Services Authority (DLSA) gives free legal aid. Ask at your district court."),
      h("li", {}, "National Legal Services Authority: ", h("a", { href: "https://nalsa.gov.in", target: "_blank", rel: "noopener" }, "nalsa.gov.in"), ", helpline 15100."),
    ),
  );

/** The answer as normal chat text: sentences flow as paragraphs, each with its paragraph chips.
 *  "Not confirmed" sentences keep a dotted underline, so the check is still visible in the prose. */
function renderProse(resp, cites, single, ctx) {
  const prose = h("div", { class: "prose" });
  const per = 3;
  for (let start = 0; start < resp.sentences.length; start += per) {
    const p = h("p", {});
    resp.sentences.slice(start, start + per).forEach((s, k) => {
      const i = start + k;
      const chips = s.citations.map((id) => cites.get(id)).filter(Boolean).map((c) => citeChip(c, single, i, ctx));
      const span = h("span", {
        class: `prose__s${s.support === "supported" ? "" : " prose__s--unverified"}`,
        title: s.support === "supported" ? null : "Not confirmed against its paragraph. Check the source before relying on it.",
      }, s.text);
      p.append(span, " ", ...chips, " ");
    });
    prose.append(p);
  }
  if (resp.not_covered) {
    prose.append(h("p", { class: "prose__gap" }, svg("info"), h("span", {}, `Not in the judgments I found: ${resp.not_covered}`)));
  }
  return prose;
}

/** Grounded answer card: the "chat with receipts" design (direction B). With ctx.prose, a normal
 *  chat answer comes first and the per-sentence checks follow in a collapsible card. */
export function renderAnswer(resp, ctx = {}) {
  if (ctx.prose && !ctx.verifyFirst) {
    const cites = new Map((resp.citations || []).map((c) => [c.chunk_id, c]));
    const single = new Set((resp.citations || []).map((c) => c.case_id)).size === 1;
    const wrap = h("div", { class: "reply" }, renderProse(resp, cites, single, ctx));
    wrap.append(renderAnswer(resp, { ...ctx, prose: false, collapsible: true }));
    return wrap;
  }
  const log = ctx.log || (() => {});
  const cites = new Map((resp.citations || []).map((c) => [c.chunk_id, c]));
  const caseIds = [...new Set((resp.citations || []).map((c) => c.case_id))];
  const single = caseIds.length === 1;
  const card = h("article", { class: "answer", "aria-label": "Answer", dataset: { status: resp.status } });

  if (single) {
    const c = resp.citations[0];
    card.append(
      h("p", { class: "answer__source-line" },
        "From ", h("cite", {}, niceTitle(c.case_title)), `, ${c.court}, ${formatDate(c.decision_date)}`,
        c.is_translation ? ". Read in English translation." : ""),
    );
  }

  const list = h("ol", { class: "claims" });
  resp.sentences.forEach((s, i) => {
    const supported = s.support === "supported";
    const mark = supported
      ? h("span", { class: "mark mark--supported" }, svg("check"), "Checked")
      : h("span", { class: "mark mark--unverified" }, svg("open"), "Not confirmed");
    mark.setAttribute("title", supported
      ? "This sentence passed the check against the paragraph it cites."
      : "This sentence passed the rules, but the check could not confirm it against its paragraph.");

    const chips = s.citations.map((id) => cites.get(id)).filter(Boolean).map((c) => citeChip(c, single, i, ctx));
    const text = h("p", { class: "claim__text" }, s.text, " ", chips);
    const row = h("li", { class: "claim", dataset: { support: s.support, index: String(i) } }, mark, text);

    if (ctx.feedback !== false) row.append(feedbackButtons(i, ctx));
    if (!supported) {
      const paras = s.citations.map((id) => cites.get(id)).filter(Boolean).flatMap((c) => c.paragraphs);
      row.append(h("p", { class: "claim__note" },
        `I could not confirm this sentence against ¶${paras.join(", ¶")}. Read the paragraph before relying on it.`));
    }

    if (ctx.verifyFirst) {
      row.classList.add("claim--locked");
      text.setAttribute("aria-hidden", "true");
      const first = s.citations.map((id) => cites.get(id)).find(Boolean);
      const unlock = h("button", {
        class: "btn btn--quiet claim__unlock",
        onclick: () => {
          if (first && ctx.onCite) ctx.onCite(first, { sentence: i, all: resp.citations, resp });
          row.classList.remove("claim--locked");
          text.removeAttribute("aria-hidden");
          unlock.remove();
          log("verify_first_reveal", { sentence: i });
        },
      }, `Read ¶${first ? first.paragraphs.join(", ¶") : ""} first, then show the sentence`);
      row.append(unlock);
    }
    list.append(row);
  });
  const checked = resp.sentences.filter((s) => s.support === "supported").length;
  const n = resp.sentences.length;
  if (ctx.collapsible) {
    const all = checked === n;
    const checks = h("details", { class: "checks", open: true },
      h("summary", { class: "checks__summary" },
        h("span", { class: `mark ${all ? "mark--supported" : "mark--unverified"}` }, svg(all ? "check" : "open"), all ? "Checked" : `${checked} of ${n} checked`),
        h("span", {}, `How each sentence was checked against the judgment`)),
      list);
    card.append(checks);
  } else {
    card.append(list);
  }

  const foot = h("footer", { class: "answer__foot" },
    h("p", { class: "tally" },
      `${n} ${n === 1 ? "sentence" : "sentences"}. ${checked === n ? (n === 1 ? "It was" : "All were") : `${checked} of ${n} were`} checked against the judgment.`),
  );
  const actions = h("div", { class: "answer__actions" });
  if (ctx.onOpenJudgment && caseIds.length) {
    actions.append(h("button", {
      class: "btn btn--quiet",
      onclick: () => ctx.onOpenJudgment(resp.citations[0], resp),
    }, svg("book"), single ? "Open judgment" : "Open first judgment"));
  }
  if (ctx.onCopy) actions.append(h("button", { class: "btn btn--quiet", onclick: () => ctx.onCopy(resp) }, svg("copy"), "Copy with sources"));
  if (ctx.onReport) actions.append(h("button", { class: "btn btn--quiet", onclick: () => ctx.onReport(resp) }, svg("flag"), "Report a problem"));
  if (actions.childElementCount) foot.append(actions);
  if (ctx.showDeep !== false) foot.append(deepDive(resp));
  card.append(foot);
  return card;
}

function citeChip(c, single, sentence, ctx) {
  const label = single ? `¶${c.paragraphs.join("–")}` : `¶${c.paragraphs.join("–")} ${shortTitle(c.case_title)}`;
  const chip = h("button", {
    class: `cite${c.is_translation ? " cite--tr" : ""}`,
    type: "button",
    "aria-expanded": "false",
    "aria-label": `Source: paragraph ${c.paragraphs.join(" to ")} of ${niceTitle(c.case_title)}${c.is_translation ? ", English translation" : ""}. Opens the judgment.`,
  }, label);
  chip.addEventListener("click", () => {
    hidePopover();
    ctx.onCite?.(c, { sentence });
  });
  let timer;
  const show = () => {
    clearTimeout(timer);
    timer = setTimeout(() => {
      showPopover(chip, c);
      ctx.log?.("cite_preview", { chunk_id: c.chunk_id, sentence });
    }, 220);
  };
  chip.addEventListener("mouseenter", show);
  chip.addEventListener("focus", show);
  chip.addEventListener("mouseleave", () => { clearTimeout(timer); hidePopover(); });
  chip.addEventListener("blur", () => { clearTimeout(timer); hidePopover(); });
  return chip;
}

let popover;
function showPopover(anchor, c) {
  hidePopover();
  const quote = c.quote.length > 520 ? `${c.quote.slice(0, 520)}…` : c.quote;
  popover = h("div", { class: "popover", role: "tooltip" },
    h("p", { class: "popover__head" }, `¶${c.paragraphs.join("–")}, ${niceTitle(c.case_title)}`),
    h("p", { class: "popover__quote" }, h("span", { class: "hl" }, quote)),
    h("p", { class: "popover__hint" }, c.is_translation ? "English translation. Click to read it in the judgment." : "Click to read it in the judgment."),
  );
  document.body.append(popover);
  const r = anchor.getBoundingClientRect();
  const w = popover.offsetWidth;
  const left = Math.max(16, Math.min(window.scrollX + r.left, window.scrollX + window.innerWidth - w - 16));
  const below = r.bottom + popover.offsetHeight + 12 < window.innerHeight;
  popover.style.left = `${left}px`;
  popover.style.top = below ? `${window.scrollY + r.bottom + 8}px` : `${window.scrollY + r.top - popover.offsetHeight - 8}px`;
  anchor.setAttribute("aria-expanded", "true");
  popover._anchor = anchor;
}
export function hidePopover() {
  if (popover) {
    popover._anchor?.setAttribute("aria-expanded", "false");
    popover.remove();
    popover = null;
  }
}

function feedbackButtons(i, ctx) {
  const wrap = h("div", { class: "claim__fb", role: "group", "aria-label": `Feedback on sentence ${i + 1}` });
  const up = h("button", { class: "icon-btn", "aria-pressed": "false", "aria-label": "This sentence is right", title: "This sentence is right" }, svg("up"));
  const down = h("button", { class: "icon-btn", "aria-pressed": "false", "aria-label": "This sentence is wrong", title: "This sentence is wrong" }, svg("down"));
  const set = (val) => {
    up.setAttribute("aria-pressed", String(val === "up"));
    down.setAttribute("aria-pressed", String(val === "down"));
    ctx.onFeedback?.(i, val);
  };
  up.addEventListener("click", () => set(up.getAttribute("aria-pressed") === "true" ? null : "up"));
  down.addEventListener("click", () => set(down.getAttribute("aria-pressed") === "true" ? null : "down"));
  wrap.append(up, down);
  return wrap;
}

function deepDive(resp) {
  return h("details", { class: "deep" },
    h("summary", {}, "Details for reviewers"),
    h("dl", {},
      h("dt", {}, "Request"), h("dd", {}, resp.request_id || "none"),
      h("dt", {}, "Model"), h("dd", {}, resp.model || "not reported"),
      h("dt", {}, "Prompt"), h("dd", {}, resp.prompt_version || "not reported"),
      h("dt", {}, "Sources"), h("dd", {}, (resp.citations || []).map((c) => c.chunk_id).join(", ") || "none"),
    ),
  );
}

/** Non-answer states. Each says what happened, why, and what to do next [L11-4, L12-1]. */
export function renderState(resp, ctx = {}) {
  if (resp.status === "chat") {
    return h("div", { class: "reply" }, h("div", { class: "prose" }, h("p", {}, resp.message || "")));
  }
  const wrap = h("article", { class: "answer", dataset: { status: resp.status } });
  if (resp.status === "abstained") {
    // Show whatever the message adds after the title sentence (for example the demo-mode note).
    const title = "I could not find this in the indexed judgments.";
    const extra = (resp.message || "").startsWith(title) ? resp.message.slice(title.length).trim() : (resp.message || "");
    const isDemo = resp.model === "fixture";
    wrap.append(h("div", { class: "state state--abstained" },
      h("p", { class: "state__title" }, title),
      h("p", { class: "state__body" }, extra || "I only answer from about 200 public judgments, and I do not guess when I cannot find the answer."),
      !isDemo && h("p", { class: "state__body" }, "You could name the case, ask about one issue at a time, or browse the cases to pick one."),
      h("div", { class: "state__actions" },
        isDemo && ctx.onSettings && h("button", { class: "btn btn--primary", onclick: ctx.onSettings }, "Use the live service"),
        ctx.onBrowse && h("button", { class: "btn", onclick: ctx.onBrowse }, "Browse cases"),
        ctx.onRephrase && h("button", { class: "btn btn--quiet", onclick: ctx.onRephrase }, "Edit my question"),
      ),
    ));
  } else if (resp.status === "refused" && resp.refusal_reason === "legal_advice") {
    wrap.append(h("div", { class: "state state--refused" },
      h("p", { class: "state__title" }, "I can't advise on your own case."),
      h("p", { class: "state__body" }, "I can tell you what courts decided in the judgments I hold, but not what you should do or whether you will win. A lawyer or legal-aid service can help with that."),
      LEGAL_AID(),
      h("div", { class: "state__actions" },
        ctx.onRephrase && h("button", { class: "btn", onclick: ctx.onRephrase }, "Ask a general question instead"),
      ),
    ));
  } else if (resp.status === "refused") {
    wrap.append(h("div", { class: "state state--refused" },
      h("p", { class: "state__title" }, "I can only answer questions about the indexed court judgments."),
      h("p", { class: "state__body" }, "Try asking what a court decided, why, or what a judgment says about a law."),
      h("div", { class: "state__actions" },
        ctx.onRephrase && h("button", { class: "btn", onclick: ctx.onRephrase }, "Edit my question"),
      ),
    ));
  }
  if (ctx.showDeep !== false) wrap.append(h("div", { class: "answer__foot" }, deepDive(resp)));
  return wrap;
}

export function renderError(err, ctx = {}) {
  const busy = err.kind === "busy";
  const notConf = err.kind === "not_configured";
  return h("article", { class: "answer", dataset: { status: "error" } },
    h("div", { class: "state state--error" },
      h("p", { class: "state__title" },
        busy ? "The service is busy right now." : notConf ? "The answer service is not set up." : err.kind === "network" ? "I could not reach the service." : "Something went wrong on our side."),
      h("p", { class: "state__body" },
        busy ? "Your question was not lost. Try again in a minute."
          : notConf ? "The backend is running without a language model (LLM_MODEL is not set). You can still browse cases."
            : "Your question is still in the box. Try again, or report the problem."),
      err.requestId && h("p", { class: "hint" }, `Request ${err.requestId}`),
      h("div", { class: "state__actions" },
        ctx.onRetry && h("button", { class: "btn btn--primary", onclick: ctx.onRetry }, "Try again"),
        ctx.onBrowse && h("button", { class: "btn", onclick: ctx.onBrowse }, "Browse cases"),
      ),
    ),
  );
}

export function renderChecking() {
  return h("div", { class: "answer checking", role: "status", "aria-live": "polite" },
    h("span", { class: "checking__bar", "aria-hidden": "true" }),
    h("span", {}, "Checking the judgments. I show sentences only after they are checked against the source."),
  );
}

/** Free-text answer with no sources: the unconstrained baseline in the study. */
export function renderPlainAnswer(text) {
  const card = h("article", { class: "answer", "aria-label": "Answer" });
  const body = h("div", { class: "plain-answer" });
  text.split(/\n{2,}/).forEach((p) => body.append(h("p", {}, p)));
  card.append(body);
  return card;
}

/** Text copied from an answer keeps its receipts and the disclaimer [ui-ux §5.1]. */
export function answerAsText(resp, question) {
  const cites = new Map((resp.citations || []).map((c) => [c.chunk_id, c]));
  const lines = [];
  if (question) lines.push(`Question: ${question}`, "");
  resp.sentences.forEach((s) => {
    const refs = s.citations.map((id) => cites.get(id)).filter(Boolean).map((c) => `¶${c.paragraphs.join("-")}`);
    lines.push(`- ${s.text} [${refs.join(", ")}]${s.support === "supported" ? "" : " (not confirmed by the check)"}`);
  });
  lines.push("", "Sources:");
  const seen = new Set();
  for (const c of resp.citations || []) {
    const key = `${c.case_id}#${c.paragraphs.join("-")}`;
    if (seen.has(key)) continue;
    seen.add(key);
    lines.push(`- ${niceTitle(c.case_title)}, ${c.court}, ${c.decision_date}, para ${c.paragraphs.join("-")}${c.is_translation ? " (English translation)" : ""}. ${c.source_url}`);
  }
  lines.push("", resp.disclaimer || "AI-generated. Not legal advice. Check the cited source.");
  return lines.join("\n");
}

/** The source pane: the court's words, with the cited paragraphs highlighted. */
export class SourcePane {
  constructor(el, { api, log = () => {}, onClose } = {}) {
    this.el = el;
    this.api = api;
    this.log = log;
    this.onClose = onClose;
    this.state = null;
    this.openedAt = null;
  }

  get isOpen() {
    return !this.el.hidden;
  }

  /**
   * @param {object} o
   * @param {string} o.caseId
   * @param {number[]} [o.focus]      paragraphs to scroll to
   * @param {object[]} [o.citations]  citations of the current answer for this case (highlighted, navigable)
   * @param {number[]} [o.gold]       gold paragraphs (annotation mode only)
   * @param {string} [o.label]
   */
  async open(o) {
    const sameCase = this.state && this.state.caseId === o.caseId;
    this.state = { ...o, citations: o.citations || [] };
    if (!this.isOpen) {
      this.el.hidden = false;
      this.openedAt = performance.now();
      this.log("source_open", { case_id: o.caseId, focus: o.focus || [] });
      this.onOpenChange?.(true);
    } else {
      this.log("source_focus", { case_id: o.caseId, focus: o.focus || [] });
    }
    if (!sameCase || !this.paras) {
      this.el.replaceChildren(h("p", { class: "source__empty" }, "Opening the judgment…"));
      try {
        const [detail, paras] = await Promise.all([this.api.caseDetail(o.caseId), this.api.judgment(o.caseId)]);
        this.detail = detail;
        this.paras = paras;
      } catch (e) {
        this.detail = null;
        this.paras = null;
        this.error = e;
      }
    }
    this.render();
  }

  close() {
    if (!this.isOpen) return;
    const ms = this.openedAt ? Math.round(performance.now() - this.openedAt) : null;
    this.el.hidden = true;
    this.log("source_close", { case_id: this.state?.caseId, ms });
    this.openedAt = null;
    this.onOpenChange?.(false);
    this.onClose?.();
  }

  render() {
    const { caseId, focus = [], citations, gold = [], label } = this.state;
    const d = this.detail;
    const cited = new Set(citations.flatMap((c) => c.paragraphs));
    const focusSet = new Set(focus);
    const goldSet = new Set(gold);

    const closeBtn = h("button", { class: "btn btn--quiet", onclick: () => this.close() }, svg("close"), "Close");
    const head = h("header", { class: "source__head" },
      h("div", { class: "source__top" }, h("span", { class: "source__label" }, label || "The judgment (the court's own words)"), closeBtn),
    );
    if (d) {
      head.append(
        h("h2", { class: "source__title" }, niceTitle(d.title)),
        h("p", { class: "source__meta" },
          h("span", {}, d.court), h("span", {}, formatDate(d.decision_date)),
          h("span", {}, `Outcome: ${OUTCOME[d.outcome] || d.outcome}`),
          d.neutral_citation && h("span", {}, d.neutral_citation)),
      );
      if (d.is_translation) {
        const lang = LANGUAGE[d.language_original] || d.language_original;
        const method = TRANSLATION_METHOD[d.translation_method] || "translation";
        head.append(h("p", { class: "translation-note" },
          `English translation of a judgment in ${lang} (${method}). Check the original for exact wording.`));
      }
    } else {
      head.append(h("h2", { class: "source__title" }, caseId));
    }

    const nav = h("div", { class: "source__nav" });
    const citedSorted = [...cited].sort((a, b) => a - b);
    if (citedSorted.length) {
      nav.append(h("span", {}, "Cited in this answer:"));
      citedSorted.forEach((n) => nav.append(h("button", { class: "cite", onclick: () => this.scrollTo(n, true) }, `¶${n}`)));
    } else {
      nav.hidden = true;
    }

    const find = h("form", { class: "find", role: "search", onsubmit: (e) => { e.preventDefault(); this.findNext(input.value); } });
    const input = h("input", { type: "search", placeholder: "Find in this judgment", "aria-label": "Find in this judgment" });
    find.append(input, h("button", { class: "btn", type: "submit" }, "Find"));
    input.addEventListener("input", () => this.highlightFind(input.value));

    const body = h("div", { class: "judgment", tabindex: "0", "aria-label": "Judgment text" });
    if (!this.paras) {
      body.append(h("p", { class: "source__empty" }, d
        ? (DEMO_ONLY ? "The full text of this judgment is not bundled in this demo. Use the link to the original below." : "The full text of this judgment is not bundled in demo mode. Use the link to the original below, or connect the live service.")
        : "I could not open this judgment."));
    } else {
      for (const p of this.paras) {
        const isCited = cited.has(p.n);
        const txt = isCited ? h("span", { class: "hl" }, p.text) : p.text;
        body.append(h("p", {
          class: ["para", p.n === 0 ? "para--preamble" : "", isCited ? "para--cited" : "", focusSet.has(p.n) ? "para--focus" : "", goldSet.has(p.n) ? "para--gold" : ""].join(" ").trim(),
          id: `para-${p.n}`,
          dataset: { n: String(p.n) },
        }, h("span", { class: "para__n", "aria-label": `Paragraph ${p.n}` }, p.n === 0 ? "" : p.n), h("span", { class: "para__t" }, txt)));
      }
    }

    const foot = h("footer", { class: "source__foot" });
    const url = d?.source_url || citations[0]?.source_url;
    if (url) foot.append(h("a", { href: url, target: "_blank", rel: "noopener", onclick: () => this.log("original_pdf", { case_id: caseId }) }, "Original judgment (PDF)"));
    foot.append(h("span", { class: "hint" }, "AI-generated answers can be wrong. The judgment is the authority."));

    this.el.replaceChildren(head, nav, find, body, foot);
    this.body = body;
    if (focus.length) requestAnimationFrame(() => this.scrollTo(focus[0], false));
    else body.scrollTop = 0;
    if (window.matchMedia("(max-width: 1023px)").matches) closeBtn.focus();
  }

  scrollTo(n, logIt) {
    const p = this.body?.querySelector(`#para-${n}`);
    if (!p) return;
    this.body.querySelectorAll(".para--focus").forEach((x) => x.classList.remove("para--focus"));
    p.classList.add("para--focus");
    this.body.scrollTop = p.offsetTop - this.body.offsetTop - 12;
    if (logIt) this.log("source_jump", { case_id: this.state.caseId, n });
  }

  highlightFind(q) {
    if (!this.body) return;
    this.body.querySelectorAll("mark.find-hit").forEach((m) => m.replaceWith(document.createTextNode(m.textContent)));
    this.body.normalize();
    this.findIndex = -1;
    if (!q || q.trim().length < 3) return;
    const re = new RegExp(escapeRegExp(q.trim()), "gi");
    const walker = document.createTreeWalker(this.body, NodeFilter.SHOW_TEXT);
    const nodes = [];
    while (walker.nextNode()) nodes.push(walker.currentNode);
    for (const node of nodes) {
      if (!re.test(node.nodeValue)) continue;
      re.lastIndex = 0;
      const frag = document.createDocumentFragment();
      let last = 0;
      node.nodeValue.replace(re, (m, idx) => {
        frag.append(node.nodeValue.slice(last, idx), h("mark", { class: "find-hit" }, m));
        last = idx + m.length;
        return m;
      });
      frag.append(node.nodeValue.slice(last));
      node.replaceWith(frag);
    }
  }

  findNext(q) {
    let hits = [...(this.body?.querySelectorAll("mark.find-hit") || [])];
    if (!hits.length) {
      this.highlightFind(q);
      hits = [...(this.body?.querySelectorAll("mark.find-hit") || [])];
      if (!hits.length) return;
    }
    this.findIndex = ((this.findIndex ?? -1) + 1) % hits.length;
    const m = hits[this.findIndex];
    this.body.scrollTop = m.offsetTop - this.body.offsetTop - 60;
    this.log("find", { case_id: this.state.caseId, q: q.slice(0, 60), hits: hits.length });
  }
}
