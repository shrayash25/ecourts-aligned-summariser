# e-Courts Aligned Summariser — RAG backend

A retrieval-augmented question-answering backend over public Indian court judgments. Every answer is meant to point to the exact paragraph of the exact judgment it comes from. Safeguards target the two failures that matter most in a legal setting: **made-up citations** and **misstated outcomes**.

> **AI-generated output. Not legal advice.** This is a research prototype. It uses only publicly available, non-sensitive judgments.

## How the project is split

| Workstream | Does | Where |
|---|---|---|
| Documents | Sources about 200 public judgments (60 translated into English from regional languages), categorises them, writes summaries and citation lists | Delivers case packages, see [docs/documents-guide.md](docs/documents-guide.md) |
| **RAG (this repo)** | Validates and indexes the cases, retrieves evidence, generates grounded answers, applies guardrails, serves an API | `src/ecourts_rag/` |
| UI | Chat interface and statistics view | Calls this repo's API |

The RAG backend works in **English only**. For regional-language judgments it uses the English translation, and it checks the translation against a citation list taken from the original.

## What is built

| Milestone | Status |
|---|---|
| M1 Skeleton: config, Postgres + pgvector, migrations, checks | Done |
| M2 Ingest and validation: schema, paragraph IDs, citation extraction, citation-list check, sensitive-content screen | Done |
| M3 ETL: paragraph-bounded chunks, embeddings, idempotent loading | Done |
| M4 Hybrid retrieval: keyword + vector search, rank fusion, filters, single-case mode | Done |
| M5 LLM client and grounded answers | Done |
| M6 Guardrails: abstain, citation firewall, claim checks, refusals | Done |
| M7 HTTP API and audit log | Done |
| M8 Evaluation against a plain-LLM baseline | Next (needs the real corpus) |

## How it works

```mermaid
flowchart LR
  P["Case packages<br/>metadata.json, text.en.md, source.pdf"] --> V[Validate<br/>+ report]
  V --> C[Paragraphs, citations,<br/>chunks]
  C --> E[Embed]
  E --> DB[(Postgres + pgvector)]
  Q[Question] --> K[Keyword search]
  Q --> S[Vector search]
  DB --> K
  DB --> S
  K --> F[Rank fusion<br/>+ filters]
  S --> F
  F --> R[Top chunks with<br/>case and paragraph IDs]
```

- **Traceable IDs.** Every paragraph has a stable ID, `<case_id>#p<n>`, taken from the `[n]` markers in the judgment text. Every chunk covers whole paragraphs of one case, for example `SC-2019-0001#p4-5`.
- **Validation report.** Each problem is reported with case, field and message. Errors (bad metadata, missing files, broken numbering, sensitive content) stop a case from loading. Warnings (for example, a listed citation not found in the text) let it load and flag it for review.
- **Idempotent ETL.** A fingerprint covers the case files, the embedder and the chunking settings. Re-running the pipeline skips unchanged cases and rewrites a changed case in one transaction.
- **Hybrid retrieval.** Postgres full-text search (English stemming) and cosine vector search, merged with reciprocal rank fusion. Results can be filtered by case, court, case type, category, outcome, original language and year.
- **Grounded answers.** The LLM sees only the retrieved excerpts, each tagged with its ID, and must cite an excerpt ID for every sentence. Citations to anything that was not retrieved are dropped. A citation to one paragraph inside a retrieved chunk is mapped to that chunk. If nothing is retrieved, or the model says the excerpts are not enough, the answer abstains. Every answer carries `ai_generated: true` and a disclaimer.
- **Chat behaviour.**
  - **Small talk** ("hi", "thanks", "what can you do?") gets a fixed reply, with no search and no LLM call.
  - **Follow-ups** ("what about costs?") are rewritten by the model into a standalone search query, using the earlier answered turns (R17). This is one extra, cached LLM call per follow-up.
  - **One chosen case:** a question with nothing to search on ("summarise this") is answered from the judgment's opening and closing parts.
  - **Partial answers:** the model answers what the excerpts support and may add a short "not covered" note. The note has no citation, so a note with a number, a case name or a legal reference is dropped.
- **Guardrails.** These follow the usual input, retrieval and output rails pattern. They are checked in this order, and each removal is recorded with its requirement ID:
  1. **Before any LLM call:** clear requests for personal legal advice are refused with a pointer to free legal aid (R24). Attempts to override instructions or extract the prompt are refused (R26). A search that finds nothing at all abstains (R18). Otherwise the model decides whether the excerpts answer the question.
  2. **The model** may also answer `legal_advice` or `out_of_scope` (R24, R25). Excerpt text is escaped, so a judgment cannot close its own tag and inject instructions (R26).
  3. **Per sentence after the answer**, a sentence is removed if it:
     - has no valid citation (R19);
     - repeats the system prompt (R26);
     - quotes a case citation, statute, article or case name that is not in the excerpts it cites (R20);
     - names a case without citing it (R22);
     - states an outcome that differs from the case metadata (R23).
  4. **Claim support (R21):** what is left is checked against its cited excerpts. The default is an offline lexical check.
     - A number that is not in the excerpt removes the sentence.
     - Low word overlap keeps the sentence but marks it "Not confirmed" (flag, don't delete), because it is often a fair paraphrase.
     - An LLM judge can be turned on instead; it costs one extra call per answer, and the sentences it marks unsupported are removed.
     - If nothing is left, the answer abstains.
- **LLM client.** One client for any OpenAI-compatible endpoint, with retry, backoff and a Postgres response cache. Re-running the same request costs no quota.
- **Spend tracking.** Every LLM call is logged in `llm_usage`: model, purpose (prompt version), outcome (`ok`, `cached`, `http_429`, …) and tokens. No question text is stored there. `rag usage` prints the totals, the calls served from the cache, and the cost at paid-tier prices. On the free tier the actual spend is $0.

## Quick start

Needs: Python 3.12, [uv](https://docs.astral.sh/uv/), Docker.

```bash
uv sync                       # install dependencies
cp .env.example .env          # local settings (defaults work)
docker compose up -d --wait   # Postgres + pgvector on port 5433

uv run rag db-upgrade                                  # create the schema
uv run rag etl --cases-dir tests/fixtures/cases       # load the synthetic sample cases
uv run rag search "Why was bail granted?" --top-k 3   # see the retrieved chunks
```

`rag etl` writes a JSON report to `reports/etl-report.json`, and exits with code 1 if any case was rejected.

### Run the app

```bash
uv run rag serve                  # API on http://127.0.0.1:8000
python3 tools/serve_ui.py         # UI on http://localhost:5173 (landing page); chatbot at /chat
```

Use `localhost`, not `127.0.0.1`, for the UI: the API allows browser requests only from the origins in `CORS_ORIGINS`. In the chatbot, choose **Settings → Live service** to ask your own questions; each question can make a real LLM call.

### Host the demo (Vercel)

The UI is a static site, so it can be hosted without the backend. On any host other than `localhost` or `127.0.0.1`, the app runs on the bundled demo data only: the live-service option is hidden, and the page makes no request to an API and no LLM call. Example questions show full answers with sources; other questions get a "demo only" note.

1. In Vercel, import this GitHub repository. Leave the framework as "Other" and the root directory as the repo root.
2. Deploy. `vercel.json` serves `ui/` with no build step: `/` is the landing page, `/chat` the chatbot, `/study` and `/annotate` the study tools.

`.vercelignore` uploads only `ui/` and `vercel.json`: no backend code, corpus or secrets.

### Real embeddings

The default embedder (`hashing`) works offline and needs no download. It is meant for tests and quick runs. For real retrieval quality:

```bash
uv sync --extra models        # PyTorch + sentence-transformers
# in .env:
EMBEDDER=bge-base-en          # BAAI/bge-base-en-v1.5, about 0.4 GB, downloaded on first use
```

Changing the embedder re-indexes every case on the next `rag etl` run.

## Commands

| Command | Does |
|---|---|
| `rag db-upgrade` | Apply database migrations |
| `rag etl --cases-dir DIR [--report PATH] [--prune]` | Validate, chunk, embed and load every case folder in `DIR`. `--prune` deletes stored cases that are no longer in `DIR` |
| `rag search "QUESTION" [--case-id ID] [--top-k N]` | Show the top chunks for a question, with keyword and vector ranks |
| `rag serve [--host 127.0.0.1] [--port 8000]` | Run the HTTP API for the UI (local only). OpenAPI docs at `/docs`. **Each `/chat` request can make a real LLM call** |
| `rag ask "QUESTION" [--case-id ID]` | Answer with paragraph citations. **Makes a real LLM call** (uses your quota) unless the same request is cached |
| `rag usage` | LLM calls, tokens, cache hits, and spend (actual, and estimated at paid-tier prices) |

## HTTP API

`uv run rag serve` starts the API on `http://127.0.0.1:8000`. Interactive docs are at `/docs`; the contract is at `/openapi.json`.

| Endpoint | Returns |
|---|---|
| `POST /chat` | A guarded answer: `status` (`answered`, `abstained`, `refused`), `sentences` with citations and `support`, `citations` (quote, case, court, date, paragraphs, `is_translation`, `source_url`), `ai_generated`, `disclaimer`, `request_id`, `session_id` |
| `POST /chat/stream` | The same answer as server-sent events: a `status` event, then one `answer` (or `error`) event. The answer is sent whole, after the guardrails. Raw model text is never streamed |
| `GET /cases` | Case list. Filters: `court`, `case_type`, `category`, `outcome`, `language`, `year_from`, `year_to`, `q` (title). Pages: `page`, `page_size` (at most 100) |
| `GET /cases/{case_id}` | Metadata, summary (with `summary_ai_generated`), citation list with `found_in_text` |
| `GET /cases/{case_id}/paragraphs/{n}` | One paragraph, so the UI can show the source of a citation |
| `GET /cases/{case_id}/paragraphs?from=&to=` | Paragraphs `from`..`to` (inclusive), at most 200 per call, so the UI can open a whole judgment in one request. `to` defaults to `from` + 199. Follow `next_from` (null at the end). Gaps in numbering are skipped |
| `GET /stats` | Counts by case type, category, court, year, language and outcome, with a "this sample only" note |
| `GET /health` | Database, case and chunk counts, embedder, whether the LLM is configured |
| `POST /sessions` | Start a new chat. Returns a `session_id` |
| `GET /sessions` | Previous chats, most recently used first: title (the first question), turn count, times. Pages: `page`, `page_size` |
| `GET /sessions/{session_id}` | Read a chat back: every question with its answer exactly as it was shown, including refusals and abstentions |
| `POST /feedback` | A thumb on one sentence (`kind: thumb`, `sentence` 0-based, `value` `up`/`down`/null) or a problem report (`kind: report`, `category`, optional `comment` up to 1000 characters) for an answer, by its `request_id`. Returns `201`. Unknown `request_id` is `404 unknown_request`; a sentence the answer does not have is `422 invalid_sentence`; extra fields are rejected |

- **Chats:**
  - **Start:** `POST /sessions`, or send `/chat` without a `session_id`. A new chat is created, and its id is in the answer.
  - **Continue:** send that `session_id` with each question. The last 3 turns are given to the model as context, but every fact still has to come from retrieved excerpts.
  - **Follow-up retrieval:** only an *answered* previous turn is used to widen the search. A refused or abstained turn is not.
  - **Unknown id:** an unknown `session_id` returns `404 session_not_found`, rather than silently starting a new chat.
  - **Local, single-user:** there are no accounts, so every chat is visible to whoever runs the API.
- **Errors:** `422` for invalid input, `503` for `service_busy` or `llm_not_configured`, `502` for `llm_error`, and `404` for `not_found`. Every error body carries `ai_generated` and the disclaimer.
- **Audit log:** one `audit_log` row per `/chat` request, with the question, retrieved chunks and scores, raw model output, guardrail notes, final answer, model, prompt version and latency. No IP address or user agent is stored.
- **Feedback:** one `feedback` row per thumb or report, linked to its `audit_log` row by `request_id` (deleted with it). No identity is stored. Feedback is for the team to review: it never changes answers automatically.
- **CORS:** only the origins in `CORS_ORIGINS` (default: local dev ports 3000 and 5173).

## Configuration

All settings come from environment variables or `.env`. See [.env.example](.env.example).

| Variable | Default | Meaning |
|---|---|---|
| `DATABASE_URL` | `postgresql+psycopg://rag:rag@localhost:5433/ecourts_rag` | Main database |
| `TEST_DATABASE_URL` | `…/ecourts_rag_test` | Test database. **The test suite drops and re-creates it**; its name must end in `_test` |
| `EMBEDDER` | `hashing` | `hashing` or `bge-base-en` |
| `CHUNK_MIN_WORDS` / `CHUNK_MAX_WORDS` | `40` / `350` | Short paragraphs merge until a chunk has at least the minimum; a merge never passes the maximum; one paragraph is never split |
| `RETRIEVAL_CANDIDATES` | `50` | Results taken from each search before fusion |
| `RETRIEVAL_TOP_K` | `8` | Chunks given to the LLM per question |
| `LLM_BASE_URL` | Gemini's OpenAI-compatible endpoint | Any OpenAI-compatible chat endpoint (Gemini, Groq, OpenRouter, …) |
| `LLM_API_KEY` | empty | Provider key. Keep it in `.env` only; `.env` is git-ignored |
| `LLM_MODEL` | empty | Model name. No default, so no real call can happen by accident |
| `GEMINI_API_KEY` | — | Accepted in place of `LLM_API_KEY` (the name Google's docs use); `LLM_API_KEY` wins if both are set |
| `CORS_ORIGINS` | local dev ports | Browser origins allowed to call the API |
| `GUARD_MIN_SIMILARITY` | `0` | R18 threshold. `0` stops only an empty search; a higher value saves calls on unrelated questions but refuses some fair ones. Calibrate per embedder |
| `LLM_PRICE_INPUT_PER_M` / `LLM_PRICE_OUTPUT_PER_M` | `0.25` / `1.50` | Paid-tier USD per 1M tokens for the spend estimate (Gemini 3.1 Flash-Lite standard tier) |
| `LLM_FREE_TIER` | `true` | When true, `rag usage` reports the actual spend as $0 |
| `CLAIM_CHECKER` | `lexical` | `lexical` (offline), `llm_judge` (**one extra LLM call per answer**), or `off` |
| `JUDGE_BASE_URL` / `JUDGE_API_KEY` / `JUDGE_MODEL` | empty | Judge for `llm_judge`; empty values fall back to the `LLM_*` settings |
| `LLM_TIMEOUT_SECONDS` / `LLM_MAX_RETRIES` | `60` / `4` | Retries cover rate limits (429) and server errors (5xx), with exponential backoff and `Retry-After` |

## Case package format

One folder per case: `cases/<case_id>/` with `metadata.json`, `text.en.md` and `source.pdf`. The full rules (paragraph numbering, every metadata field, the citation list, cases to leave out) are in **[docs/documents-guide.md](docs/documents-guide.md)**.

## Development

```bash
uv run ruff check .           # lint
uv run ruff format --check .  # formatting
uv run pyright                # types
uv run pytest -q              # unit + integration tests (needs docker compose up)
uv run pytest -q tests/unit   # unit tests only, no database
```

- Tests run **offline**: no network, no model download, no API key. LLM tests use a fake server. They use synthetic fixtures in `tests/fixtures/`; every party, court and URL in them is fictional.
- To change the fixtures, edit `tests/fixtures/make_fixtures.py` and run `uv run python tests/fixtures/make_fixtures.py`.

## Repository layout

```
src/ecourts_rag/
  config.py        settings
  text.py          word tokenizer
  cli.py           the `rag` command
  ingest/          metadata schema, loader, paragraph parser, citation extractor,
                   sensitive-content screen, validation report
  etl/             chunker, embedders, pipeline
  retrieval/       hybrid search
  llm/             LLM client, retry and backoff, response cache
  answer/          prompt, answer assembly, answer service
  guardrails/      question rules, weak-evidence check, per-sentence checks, claim checkers
  api/             FastAPI app and request/response schemas
  audit.py         audit log writer
  sessions.py      chat sessions: start, list, read back, continue
  store/           database models, sessions, migrations runner
alembic/           database migrations
tests/
  unit/            no database
  integration/     against the test database
  fixtures/        synthetic case packages, good and broken
docs/              project context, outline, PRD, build plan, documents guide
```

## Documents

- [docs/00-context.md](docs/00-context.md): the brief and every decision made
- [docs/01-outline.md](docs/01-outline.md): scope, phases, stack and risks
- [docs/02-prd.md](docs/02-prd.md): requirements (R1–R39), API contract, acceptance criteria, limitations
- [docs/03-build-plan.md](docs/03-build-plan.md): milestones and how each part works
- [docs/documents-guide.md](docs/documents-guide.md): what the documents workstream delivers
- [docs/ui-ux-directions.md](docs/ui-ux-directions.md): design philosophy and UI directions for the UI workstream

## Limitations

- Error rates will be scored by independent AI judges, not by people with legal training. See the PRD, section 9.
- The question rules (R24, R26) and the lexical claim check (R21) are pattern-based. They catch clear cases, but they miss reworded ones, and they cannot see negation. The LLM judge and the model's own refusal statuses cover more, at the cost of calls.
- The sensitive-content screen is a keyword safety net. It does not prove that a judgment is safe to publish.
- Citation patterns are tuned on synthetic text and will need checking against the real corpus.
- Answers drawn from translated judgments can carry translation errors beyond the citations that are checked.
