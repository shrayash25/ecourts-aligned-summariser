# Build plan: RAG workstream

How the RAG backend in [02-prd.md](02-prd.md) gets built. Requirement IDs (R1…) refer to the PRD.

## Approach

- Build in milestones. Each milestone ends with passing tests and a working command.
- Build against **synthetic fixture cases** until the real case packages arrive. Fixtures are small, clearly fake judgments in the section 4.1 format. When the real packages arrive, they drop into the same pipeline.
- All automated tests run **offline**. They use a fake embedder and a stub LLM, so they need no network, no model download and no API key.
- One LLM client speaks the **OpenAI-compatible** chat API. Most free tiers offer it (Groq, Gemini, OpenRouter), so the choice of provider is one config value. It can be made later.

## Stack

| Part | Choice | Why |
|---|---|---|
| Language | Python 3.12, `uv` | Already installed; fast, locked installs |
| Store | PostgreSQL 17 + `pgvector`, in Docker | One free store for metadata, paragraphs, chunks, vectors, full-text search, LLM cache and audit log |
| Database access | SQLAlchemy 2 + Alembic migrations | Typed models; repeatable schema changes |
| Embeddings | `BAAI/bge-base-en-v1.5` through `sentence-transformers`, local | Free; English only; about 0.4 GB |
| Keyword search | Postgres full-text search (`english` config) | Stemming and stop words; no extra service |
| Fusion | Reciprocal rank fusion of keyword and vector results | Simple, no tuning needed |
| Reranker | `BAAI/bge-reranker-base`, local (later milestone, optional) | Better top results; can be turned off |
| LLM | Free API tier through an OpenAI-compatible client | Decision 9; provider is config |
| API | FastAPI | Typed request and response models; OpenAPI out of the box |
| Checks | `ruff`, `pyright`, `pytest` | Lint, types, tests |

## Repo layout

```
pyproject.toml          uv project, tool config
docker-compose.yml      Postgres + pgvector
.env.example            every setting, no secrets
alembic/                migrations
src/ecourts_rag/
  config.py             settings from env
  ingest/               R1, R2, R4, R9, R38: package schema, loader, paragraph parser,
                        citation extractor and citation-list check, sensitive screen, report
  store/                SQLAlchemy models and repositories
  etl/                  R5–R7, R10: chunker, embedder, loader, `rag etl` command
  retrieval/            R11, R12: keyword, vector, fusion, filters, reranker
  llm/                  R39: client, rate-limit retry, response cache
  answer/               R13, R14, R17: prompts and answer assembly
  guardrails/           R18–R27: each guardrail is one small module
  api/                  R29, R30: FastAPI app and routes
  audit/                R28: request log
  eval/                 R32–R37: test set, baselines, judges, metrics
tests/
  fixtures/cases/       synthetic case packages, good and broken
```

## Milestones

| # | Milestone | Requirements | Done when |
|---|---|---|---|
| M1 | Skeleton | — | `uv run pytest`, `ruff`, `pyright` pass; Postgres starts with one command; empty migration applies |
| M2 | Ingest and validation | R1, R2, R4, R9, R38 | Fixture packages load; every broken fixture shows up in the report with the right field |
| M3 | Store and ETL | R5, R6, R7, R10 | `rag etl` loads all fixtures; second run reports 0 changes |
| M4 | Hybrid retrieval | R11, R12 | Fixed probe questions return the right paragraph in the top 5, in single-case and corpus mode |
| M5 | LLM client and grounded answers | R13, R14, R15, R39 | With the stub LLM: every sentence cites a retrieved chunk; cache and rate-limit tests pass |
| M6 | Guardrails | R18–R27 | Each guardrail has a test with a stub LLM that tries to break it |
| M7 | API and audit log | R16, R17, R28, R29, R30 | Contract tests pass for every endpoint |
| M8 | Evaluation harness | R32–R37 | Runs on the real corpus once it arrives |

M1–M6 are built. M5 talks to any OpenAI-compatible endpoint; the provider is Gemini (free tier), set by config. M6 adds the guardrails; the claim check (R21) defaults to an offline lexical checker, with an optional LLM judge. M7 adds the local HTTP API, the audit log and follow-up sessions. M8 waits for the real corpus.

## How the key parts work

- **Paragraph IDs (R2):** `<case_id>#p<n>`, taken from the `[n]` markers. Each paragraph stores a content hash, so a re-run can see what changed (R7).
- **Citation list check (R38):** each citation listed in `metadata.json` must appear in its English paragraph. Matching is by normalised key, so "s. 439 Cr.P.C." matches "Section 439 of the Code of Criminal Procedure". A missing citation is a warning, and the case still loads. Citations found in the text but not listed are warnings too.
- **Citation extraction (R4):** regex patterns for:
  - AIR, SCC, SCR and neutral citations;
  - "Section X of the Y Act" and short forms like "s. 302 IPC";
  - Articles;
  - "A v. B" case names.

  Each reference is normalised, for example `section 302 ipc`, so that the R20 and R38 checks can compare references.
- **Sensitive screen (R9):** keyword and pattern rules flag cases under POCSO, the rape sections (IPC 376 / BNS 63–70) and the Juvenile Justice Act. A flagged case is not loaded unless its metadata says the names are already masked. This is a safety net, not a guarantee.
- **Chunks (R5):** one paragraph per chunk, merged with neighbours when short, never across cases.
- **Retrieval (R11, R12):** take the top-k results from full-text search and from vector search, merge them with reciprocal rank fusion, apply the filters, and optionally rerank. A `case_id` filter gives single-case mode.

## Branch and commits

- Work happens on branch `feat/rag-core`, not on `main`.
- Commits are made as `shrayash25`.
- Nothing is pushed until you say so.
