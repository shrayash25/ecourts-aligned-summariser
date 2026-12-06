// Data access. Two implementations with the same shape:
//   LiveApi  - the RAG backend's HTTP API (docs/02-prd.md section 4.2; `uv run rag serve`)
//   DemoApi  - offline fixtures built by study/build_fixtures.py, for demos, pilots and the study
// Every chat() call resolves to { ok: true, data: ChatResponse } or
// { ok: false, kind: "busy" | "not_configured" | "network" | "error", message, requestId }.

import { DEMO_ONLY } from "./util.js";

const DEMO_DELAY_MS = 900;

export async function loadJson(url) {
  const r = await fetch(url, { cache: "no-cache" });
  if (!r.ok) throw new Error(`${url}: HTTP ${r.status}`);
  return r.json();
}

export class LiveApi {
  constructor(baseUrl) {
    this.mode = "live";
    this.base = baseUrl.replace(/\/+$/, "");
  }

  async _get(path) {
    const r = await fetch(this.base + path);
    if (!r.ok) {
      const body = await r.json().catch(() => ({}));
      const err = new Error(body.message || `HTTP ${r.status}`);
      err.status = r.status;
      throw err;
    }
    return r.json();
  }

  health() {
    return this._get("/health");
  }

  async chat(req) {
    let r;
    try {
      r = await fetch(`${this.base}/chat`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          question: req.question,
          session_id: req.session_id || null,
          case_id: req.case_id || null,
          filters: req.filters || {},
        }),
      });
    } catch {
      return { ok: false, kind: "network", message: "The service could not be reached." };
    }
    const body = await r.json().catch(() => ({}));
    if (r.ok) return { ok: true, data: body };
    const kind =
      body.error === "service_busy" ? "busy" : body.error === "llm_not_configured" ? "not_configured" : "error";
    return { ok: false, kind, message: body.message || `HTTP ${r.status}`, requestId: body.request_id };
  }

  async newSession() {
    const r = await fetch(`${this.base}/sessions`, { method: "POST" });
    return r.ok ? r.json() : null;
  }

  /** POST /feedback: a thumb on one sentence, or a problem report. Resolves to true when stored. */
  async feedback(payload) {
    try {
      const r = await fetch(`${this.base}/feedback`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      return r.status === 201;
    } catch {
      return false;
    }
  }

  sessions() {
    return this._get("/sessions?page_size=20");
  }

  session(id) {
    return this._get(`/sessions/${encodeURIComponent(id)}`);
  }

  cases(params = {}) {
    const q = new URLSearchParams();
    for (const [k, v] of Object.entries(params)) if (v !== "" && v !== null && v !== undefined) q.set(k, v);
    return this._get(`/cases?${q}`);
  }

  caseDetail(id) {
    return this._get(`/cases/${encodeURIComponent(id)}`);
  }

  stats() {
    return this._get("/stats");
  }

  /** Full judgment text: GET /cases/{id}/paragraphs in pages of up to 200, following next_from. */
  async judgment(id, detail) {
    const out = [];
    let from = 0;
    try {
      for (let guard = 0; from !== null && guard < 50; guard++) {
        const page = await this._get(`/cases/${encodeURIComponent(id)}/paragraphs?from=${from}`);
        for (const p of page.items) out.push({ n: p.n, text: p.text });
        from = page.next_from;
      }
      return out;
    } catch (e) {
      if (e.status !== 404 || out.length) throw e;
      // An older backend without the range endpoint: fall back to one paragraph per call.
    }
    const d = detail || (await this.caseDetail(id));
    const max = Math.max(d.paragraph_count || 0, 1);
    const want = Array.from({ length: max + 1 }, (_, n) => n);
    for (let i = 0; i < want.length; i += 8) {
      const batch = await Promise.all(
        want.slice(i, i + 8).map((n) =>
          this._get(`/cases/${encodeURIComponent(id)}/paragraphs/${n}`).catch(() => null),
        ),
      );
      for (const p of batch) if (p) out.push({ n: p.n, text: p.text });
    }
    return out;
  }
}

export class DemoApi {
  constructor(demo, stimuli) {
    this.mode = "demo";
    this.demo = demo;
    this.stimuli = stimuli;
    this.byId = new Map(demo.cases.map((c) => [c.case_id, c]));
    this.answers = new Map();
    const items = [stimuli.practice, ...stimuli.tasks].filter(Boolean);
    for (const t of items) this.answers.set(norm(t.question), { ...t.answers.grounded.response });
    for (const x of stimuli.demo_extras || []) this.answers.set(norm(x.question), { ...x.response });
  }

  static async load(base = "data") {
    const [demo, stimuli] = await Promise.all([
      loadJson(`${base}/demo.json`),
      loadJson(`${base}/stimuli.pilot.json`),
    ]);
    return new DemoApi(demo, stimuli);
  }

  /** Example questions for the empty state: real grounded fixtures plus the designed failure states. */
  examples() {
    const tasks = this.stimuli.tasks.slice(0, 4).map((t) => ({ question: t.question, kind: "About one judgment" }));
    const extras = (this.stimuli.demo_extras || []).slice(0, 2).map((x) => ({
      question: x.question,
      kind: x.response.status === "refused" ? "Shows how a refusal looks" : "Shows how 'not found' looks",
    }));
    return [...tasks, ...extras];
  }

  async health() {
    return { status: "ok", database: false, cases: this.demo.cases.length, chunks: 0, embedder: "demo", llm_configured: false };
  }

  async chat(req) {
    await new Promise((r) => setTimeout(r, DEMO_DELAY_MS));
    const hit = this.answers.get(norm(req.question));
    const session_id = req.session_id || "demo";
    if (hit) {
      if (req.case_id && hit.citations?.length && !hit.citations.every((c) => c.case_id === req.case_id)) {
        return { ok: true, data: notFound(session_id, "I could not find this in the judgment you selected.") };
      }
      return { ok: true, data: { ...hit, session_id, request_id: `demo-${Date.now().toString(36)}` } };
    }
    return {
      ok: true,
      data: notFound(
        session_id,
        DEMO_ONLY
          ? "I could not find this in the indexed judgments. This online demo only answers the example questions, so try one of those."
          : "I could not find this in the indexed judgments. This is demo mode: it only answers the example questions. Connect the live service in Settings to ask anything.",
      ),
    };
  }

  async newSession() {
    return { session_id: `demo-${Date.now().toString(36)}` };
  }

  /** Demo answers are not in any audit log, so feedback stays on this device. */
  async feedback() {
    return false;
  }

  async sessions() {
    return { items: [], total: 0 };
  }

  async cases(params = {}) {
    let items = this.demo.cases;
    const { case_type, outcome, language, q, court, year_from, year_to } = params;
    if (case_type) items = items.filter((c) => c.case_type === case_type);
    if (outcome) items = items.filter((c) => c.outcome === outcome);
    if (language) items = items.filter((c) => c.language_original === language);
    if (court) items = items.filter((c) => c.court.toLowerCase().includes(court.toLowerCase()));
    if (year_from) items = items.filter((c) => +c.decision_date.slice(0, 4) >= +year_from);
    if (year_to) items = items.filter((c) => +c.decision_date.slice(0, 4) <= +year_to);
    if (q) items = items.filter((c) => c.title.toLowerCase().includes(q.toLowerCase()));
    const page = +params.page || 1;
    const size = +params.page_size || 20;
    return { items: items.slice((page - 1) * size, page * size), total: items.length, page, page_size: size };
  }

  async caseDetail(id) {
    const c = this.byId.get(id);
    if (!c) throw Object.assign(new Error(`No case ${id}`), { status: 404 });
    const text = this.demo.texts[id];
    return {
      ...c,
      summary_ai_generated: true,
      paragraph_count: text ? text.length : 0,
      citations: [],
      disclaimer: this.demo.disclaimer,
    };
  }

  async stats() {
    return this.demo.stats;
  }

  async judgment(id) {
    return this.demo.texts[id] || null;
  }
}

function norm(s) {
  return String(s || "").toLowerCase().replace(/[^a-z0-9]+/g, " ").trim();
}

function notFound(session_id, message) {
  return {
    status: "abstained",
    refusal_reason: null,
    message,
    sentences: [],
    citations: [],
    ai_generated: true,
    disclaimer: "AI-generated. Not legal advice. Check the cited source.",
    request_id: `demo-${Date.now().toString(36)}`,
    session_id,
    model: "fixture",
    prompt_version: "demo",
  };
}
