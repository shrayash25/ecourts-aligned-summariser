# Context

This file records the project brief and every decision made since. Read it before the outline and the PRD.

## Brief

The original brief is kept verbatim in [project-description.md](project-description.md).

In short: build a prototype LLM tool that summarises multilingual Indian court judgments for the e-Courts system. It must have explicit safeguards against hallucinated legal citations and misstated rulings. The brief requires:

- summaries validated against the source by people with legal training;
- a measured hallucination / error rate, compared with an unconstrained baseline LLM;
- positive usability feedback from law students or legal-aid volunteers;
- publicly available, non-sensitive judgments only;
- a clear label that output is AI-generated and is not legal advice;
- retrieval grounded in the source documents, in preference to free generation.

Early ideas from the first discussion are in [project-ideas.md](project-ideas.md). They are background only. Where they disagree with this file, this file wins.

## Decisions

1. **Three workstreams.** The project is split into three parts:
   - **Documents workstream:** sources and processes the judgments.
   - **RAG workstream:** builds the ETL pipeline, the index, retrieval, guardrails and the chat backend.
   - **UI workstream:** builds the chatbot interface and the statistical insights view.
2. **This repo and these docs cover the RAG workstream.** The documents and UI workstreams are built separately. The PRD defines the contracts between the RAG workstream and the other two.
3. **Corpus.** 200 public e-Courts judgments:
   - 140 in English;
   - 60 in regional languages, translated into English by the documents workstream before indexing.

   The cases cover varied case types.
4. **Categorisation.** The documents workstream categorises every case. The categories feed a statistical insights section.
5. **Summaries.** The documents workstream generates one summary per case and stores it in the case metadata.
6. **Order of work.** Documents first. Then a free ETL pipeline. Then indexing of all document contents with citations, so that every answer is traceable to its source. Then guardrails. Then the chatbot UI is connected.
7. **Free.** The ETL pipeline must use free tools only.
8. **Docs.** All project docs live in `docs/` in this repo and are committed.
9. **LLM.** The system uses a free API tier, not a local model and not a paid API.
10. **Regional languages.** The set of languages follows from the documents. They are delivered together.
11. **Translation.** The 60 regional cases are English translations from nine languages (Hindi, Punjabi, Malayalam, Marathi, Telugu, Tamil, Gujarati, Bengali, Odia). The metadata records each one as a human translation (`translation_method: human`). The translation must preserve legal citations specifically.
12. **Case package format.** The documents workstream accepts the format in PRD section 4.1, including the `[n]` paragraph markers.
13. **Scoring.** Independent AI agents check answers and summaries, not human reviewers. The brief asks for validation by someone with legal training, so this is a gap against the brief. It is recorded as a limitation in PRD section 9.
14. **English only in the RAG workstream.** The RAG workstream indexes, searches and answers in English only. For regional-language cases it uses only the English translation; the original-language text is not delivered to it. Questions are asked in English only.
15. **Embedding model.** `BAAI/bge-base-en-v1.5` (English, about 0.4 GB) replaces the multilingual `bge-m3`.
16. **Citation list in metadata.** The documents workstream lists every citation in `metadata.json` (text, kind, paragraph). For translated cases the list is taken from the original document. The RAG workstream checks each listed citation against the English text. A missing citation is a warning, and the case still loads.
17. **Documents guide.** What the documents workstream must deliver is written in [documents-guide.md](documents-guide.md).
