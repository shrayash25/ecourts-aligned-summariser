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
7. **Evaluation.** A test question set, a plain-LLM baseline, error rates checked by legal reviewers, and a report.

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
| 5. Evaluation | Baseline vs guarded system, scored by legal reviewers | Report with error rates and reviewer agreement |
| 6. UI hand-off | UI connected to the chat API | UI workstream confirms it works end to end |

## Proposed stack (all free)

- **Language:** Python 3.12.
- **ETL:** Plain Python pipeline steps run by one CLI command. Each step is idempotent and can be re-run.
- **Store:** PostgreSQL with `pgvector` for vectors and built-in full-text search for keywords. One store holds metadata, chunks, citations and logs.
- **Embeddings:** `BAAI/bge-m3`, run locally. It is multilingual, so it can match questions in Indian languages to English text.
- **Reranker:** `BAAI/bge-reranker-v2-m3`, run locally.
- **LLM:** behind one interface, so we can switch providers. Default: a local model through Ollama. A free-tier API is optional. The choice is an open question in the PRD.
- **API:** FastAPI.

## Main risks

- **Bad paragraph alignment** between the original and the English translation breaks traceability for the 60 regional cases.
- **Cross-case mixing:** the chatbot searches all 200 cases, so it can attribute a holding from one case to another.
- **Free local LLMs** are weaker. Guardrails must catch more, and answers can be slower.
- **Sensitive content:** some public judgments still name victims or juveniles. These must be excluded.
- **Reviewer time:** law-student reviewers are a limited resource. The evaluation set must be sized to fit it.
