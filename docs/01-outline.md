# Outline: RAG workstream

## Goal

Build a grounded question-answering backend over 200 public Indian court judgments. Every answer must cite the exact paragraph of the exact judgment it comes from. The backend refuses or abstains when it cannot ground an answer. We also measure how much less it hallucinates than a plain LLM.

## Where this fits

```mermaid
flowchart LR
  D["Documents workstream<br/>sourcing, translation,<br/>categories, summaries"] -->|case package| E
  subgraph R["RAG workstream (this repo)"]
    E[ETL pipeline] --> I[(Index:<br/>paragraphs, chunks,<br/>citations, metadata)]
    I --> Q[Retrieval]
    Q --> G[Answer generation]
    G --> V[Guardrails]
    V --> A[Chat API]
  end
  A -->|JSON answers with citations| U["UI workstream<br/>chatbot, statistics view"]
```

## In scope

1. **Ingest.** Validate and load the case packages that the documents workstream delivers.
2. **ETL.** Clean, split and number the text, align translations with originals, extract legal citations, chunk, embed and load. Free tools only.
3. **Index.** Hybrid search (keyword + vector) over chunks. Every chunk keeps its case ID and paragraph numbers.
4. **Retrieval and generation.** Answer a question only from retrieved chunks, with paragraph-level citations.
5. **Guardrails.** Grounding, citation validation, claim checking, abstention, refusal of legal advice, AI-generated labelling, and prompt-injection defence.
6. **Chat API.** A documented HTTP API that the UI calls. It also serves case data and statistics.
7. **Evaluation.** A test question set, a plain-LLM baseline, error rates checked by independent AI judges, and a report.

## Out of scope (other workstreams)

- Finding, downloading, translating and categorising judgments.
- Writing the per-case summaries.
- The chat interface and the statistics charts.

## Phases

| Phase | Output | Done when |
|---|---|---|
| 1. Contract | Case package format agreed with the documents workstream; chat API shape agreed with the UI workstream | Both workstreams accept the shapes in the PRD |
| 2. ETL + index | One command loads all case packages into the index | All 200 cases load; validation report is clean |
| 3. Baseline RAG | Chat API answers with citations, no guardrails yet | Retrieval tests pass on the test set |
| 4. Guardrails | All guardrails on | Guardrail tests pass; no unknown citation reaches output |
| 5. Evaluation | Baseline vs guarded system, scored by independent AI judges | Report with error rates and judge agreement |
| 6. UI hand-off | UI connected to the chat API | UI workstream confirms it works end to end |

## Proposed stack (all free)

- **Language:** Python 3.12.
- **ETL:** Plain Python pipeline steps run by one CLI command. Each step is idempotent and can be re-run.
- **Store:** PostgreSQL with `pgvector` for vectors and built-in full-text search for keywords. One store holds metadata, chunks, citations and logs.
- **Embeddings:** `BAAI/bge-m3`, run locally. It is multilingual, so it can match questions in Indian languages to English text.
- **Reranker:** `BAAI/bge-reranker-v2-m3`, run locally.
- **LLM:** a free API tier, behind one interface so the provider can be switched. Calls are cached and rate-limit aware. Answer scoring uses independent AI judges, from other model families than the generator.
- **API:** FastAPI.

## Main risks

- **Bad paragraph alignment** between the original and the English translation breaks traceability for the 60 regional cases.
- **Cross-case mixing:** the chatbot searches all 200 cases, so it can attribute a holding from one case to another.
- **Free API tiers** have rate limits and can change terms. Evaluation runs need caching and batching.
- **Machine translation** can alter or drop citations in the 60 regional cases.
- **AI-only scoring** may under-report errors that the judges share with the generator. It also does not meet the brief's call for legal-trained validation unless a human sample is added.
- **Sensitive content:** some public judgments still name victims or juveniles. These must be excluded.
