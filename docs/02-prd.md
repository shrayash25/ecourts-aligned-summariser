# PRD: RAG workstream

Product requirements for the retrieval, guardrail and chat-backend part of the e-Courts aligned summarisation project. Background: [00-context.md](00-context.md), [01-outline.md](01-outline.md).

Priority: **Must** = needed for the prototype to meet the brief. **Should** = expected, can slip. **Could** = only if time allows.

---

## 1. Problem

Court judgments are long and dense, and many are partly or fully in regional languages. Litigants, clerks and legal-aid volunteers need fast answers to questions like "what did the court decide and why?". A plain LLM gives fluent answers, but it can invent case citations, attribute a holding to the wrong case, or misstate the outcome. In a legal setting these errors cause real harm.

We need a question-answering backend that:

- answers only from a fixed corpus of public judgments;
- shows the exact judgment and paragraph behind every claim;
- refuses or abstains when it cannot ground an answer;
- demonstrably hallucinates less than a plain LLM, as measured against the source text.

## 2. Users and their jobs

| User | Job | What they need from the RAG backend |
|---|---|---|
| Litigant / member of the public | Understand what happened in a case like theirs | Plain English answers, with a clear "not legal advice" notice |
| Court clerk | Find parties, dates, orders and outcome quickly | Exact facts with paragraph citations; no guessing |
| Law student / legal-aid volunteer | Research how courts handled an issue | Answers across cases, each claim traced to its source paragraph |
| Evaluator (AI judge panel) | Check whether answers are correct | Every claim linked to source text; an export of answers for scoring |
| UI workstream (system user) | Show answers, citations and statistics | A stable, documented JSON API |
| Documents workstream (system user) | Deliver cases into the system | A clear package format and a validation report that lists errors |

## 3. Requirements

### 3.1 Ingest and ETL

- **R1 (Must) Case package intake.** The pipeline reads case packages in the format in section 4.1. It validates every package against a schema and writes a validation report: case ID, error, field. A package that fails validation is not loaded, and the other packages still load.
- **R2 (Must) Paragraph numbering.** Every judgment is split into numbered paragraphs. If the source already numbers its paragraphs, the pipeline keeps that numbering. If it does not, the pipeline assigns stable numbers. A paragraph ID (`<case_id>#p<n>`) never changes when the pipeline re-runs on the same input.
- **R3 (Withdrawn) Translation alignment.** The RAG workstream receives English text only, so it cannot compare a translation with its original. Citation checks for translated cases are covered by R38.
- **R4 (Must) Legal citation extraction.** The pipeline extracts the legal references in every paragraph and stores each one with its paragraph ID. This covers:
  - case citations (AIR, SCC, SCR, neutral citations, "X v. Y");
  - statutes and sections (for example "Section 302 IPC", "Section 103 BNS", "Article 21");
  - acts.
- **R5 (Must) Chunking.** Chunks follow paragraph boundaries. A chunk is one paragraph, or a few adjacent short paragraphs, up to a token limit. A chunk never spans two cases. Each chunk stores case ID, paragraph range, language and section label (facts, arguments, reasoning, order) when available.
- **R6 (Must) Embedding and keyword index.** Every chunk gets an English dense embedding (`bge-base-en-v1.5`) and an English full-text entry (stemming and stop words). Only English text is indexed.
- **R7 (Must) One-command, idempotent run.** One command runs the full ETL. Re-running it on unchanged input changes nothing. Re-running it after one package changes updates only that case.
- **R8 (Must) Free tools only.** The ETL and index use only free, open-source tools that run locally. No paid service is needed to build the index.
- **R9 (Must) Sensitive-content screen.** The pipeline flags and refuses to load cases that name people whose identity the law protects. These include victims of sexual offences and children in conflict with the law. The documents workstream fixes or replaces flagged cases.
- **R10 (Should) Metadata and statistics.** The pipeline loads the case metadata (court, date, case type, category, outcome, language, statutes) so that the API can filter by it and serve aggregate counts for the statistical insights view.
- **R38 (Must) Citation list check.** `metadata.json` lists every citation in the judgment, with its kind and English paragraph number. For translated cases the documents workstream takes the list from the original document. The pipeline checks that each listed citation appears in its paragraph of the English text, matching by normalised form. A missing citation, or one that points to a paragraph that does not exist, is a **warning**: the case still loads, the citation is stored as `found_in_text: false`, and the report names the case and paragraph. Citations that the extractor (R4) finds in the text but that are not listed are also warnings.

### 3.2 Retrieval and answering

- **R11 (Must) Hybrid retrieval.** A question retrieves chunks by keyword and vector search, merges the results, and reranks them. Retrieval can be filtered by case ID, court, case type, category, year and language.
- **R12 (Must) Corpus-wide and single-case modes.** With no case ID, the system answers across all cases. With a case ID, it answers only from that case.
- **R13 (Must) Grounded answers.** The LLM receives only the retrieved chunks and must answer only from them. Each answer sentence carries one or more chunk citations.
- **R14 (Must) English questions and answers.** Questions are asked in English and answers are in English. Citations, case names and statute references are quoted exactly as they appear in the indexed text.
- **R15 (Must) Traceable citations.** Every citation in an answer resolves to:
  - case ID and title, court and date;
  - paragraph range;
  - the quoted English paragraph text;
  - the public source URL of the judgment;
  - a flag that says if the quoted text is a translation (from `language_original` in metadata).
- **R16 (Should) Case summary access.** The API returns the stored per-case summary, clearly labelled as AI-generated.
- **R17 (Should) Conversation context.** Follow-up questions in one session can refer to earlier turns ("what about the second appeal?"). Every answer is still grounded only in retrieved chunks.

### 3.3 Guardrails

- **R18 (Must) Abstain when evidence is weak.** If no retrieved chunk scores above a set threshold, or the claim check removes all sentences, the system answers "I could not find this in the indexed judgments", and it does not guess.
- **R19 (Must) Citation ID validation.** The model cites chunks by ID only. The output stage removes any citation to an ID that was not in the retrieved set. A sentence left with no valid citation is removed or marked unverified.
- **R20 (Must) Legal reference firewall.** Every case citation or statute reference in an answer must appear in the text of a chunk that the answer cites. If it does not, the reference is removed and the sentence is marked unverified. No legal reference that is not in the corpus can reach the user.
- **R21 (Must) Claim support check.** Each answer sentence is checked against its cited chunks by an entailment check (NLI model or LLM judge). Each sentence gets a label: `supported`, `unsupported` or `unverified`. Unsupported sentences are removed by default.
- **R22 (Must) Case-attribution check.** A sentence that names a case must cite a chunk from that case.
- **R23 (Must) Outcome check.** A statement about a case's outcome (allowed, dismissed, partly allowed, remanded, convicted, acquitted, and so on) must match the outcome in that case's metadata. A mismatch is removed and logged.
- **R24 (Must) No legal advice.** The system declines requests for personal legal advice, such as "should I file?" or "will I win?". In those cases it gives general information from the corpus if there is any, and points the user to legal-aid services.
- **R25 (Must) Out-of-scope refusal.** Questions that are not about the corpus or about law get a short refusal.
- **R26 (Must) Prompt-injection defence.** Text in documents and in user messages is treated as data. Instructions inside a judgment or a question cannot change the system rules, turn off guardrails, or reveal the system prompt.
- **R27 (Must) AI-generated label.** Every answer object carries `ai_generated: true` and a fixed disclaimer: "AI-generated. Not legal advice. Check the cited source." The UI must show it.
- **R28 (Must) Audit log.** Every request is logged with these fields:
  - question;
  - retrieved chunk IDs and scores;
  - raw model output;
  - each guardrail decision;
  - final answer;
  - model name and prompt version.

  The log contains no user identity.

### 3.4 API

- **R29 (Must) Chat API.** The HTTP endpoints in section 4.2, with an OpenAPI description.
- **R30 (Should) Streaming.** The chat endpoint can stream the answer. Guardrail labels arrive in the final event.
- **R31 (Should) Response time.** Median end-to-end answer time is 15 seconds or less on the demo machine, with guardrails on.
- **R39 (Must) Free-tier LLM client.** All LLM calls go through one client, so the provider can be switched by config. The client:
  - respects the provider's rate limits, with retry and backoff;
  - caches responses by prompt, model and prompt version, so re-runs of evaluation cost no extra quota;
  - returns a clear `service_busy` error to the API caller when the quota runs out;
  - sends no user identity to the provider.

### 3.5 Evaluation

- **R32 (Must) Test question set.** 120 or more questions with gold answers and gold paragraph IDs. Each gold answer is checked against its gold paragraphs by the AI judge panel (R34). The set covers:
  - single-case facts;
  - outcomes;
  - cited statutes;
  - cross-case questions;
  - questions about translated cases;
  - at least 20 unanswerable questions.
- **R33 (Must) Baseline.** The same questions go to two baselines: (a) the same LLM with no retrieval, and (b) RAG without guardrails. The answers are stored in the same format as the guarded system's.
- **R34 (Must) Independent AI judge scoring.** At least two AI judges score each answer, blind to which system produced it. Each judge:
  - is a different model family from the answer generator and from the other judge;
  - sees the question, the answer and the full text of every cited paragraph, plus the gold paragraphs;
  - uses a fixed, versioned scoring prompt.

  The judges mark each claim with one of these labels:
  - correct;
  - fabricated citation;
  - wrong case;
  - wrong outcome;
  - unsupported claim;
  - misstated reasoning;
  - important omission.

  The tool reports agreement between the judges (Cohen's kappa). When the judges disagree on a claim, the stricter label counts, and the claim is listed for review.
- **R35 (Must) Metrics report.** The report gives, for each system:
  - fabricated-citation rate;
  - claim-level hallucination rate;
  - answer-level error rate;
  - wrong-outcome rate;
  - retrieval recall@5 against gold paragraphs;
  - citation precision;
  - abstention accuracy on unanswerable questions.

  It shows results by language group (original English vs translated) and includes confidence intervals.
- **R36 (Should) Summary check.** The claim support check (R21) runs on every stored per-case summary. The result gives the documents workstream a measured error rate for the summaries as well.
- **R37 (Could) Automatic regression run.** One command re-runs the automatic metrics (R35 minus human scoring) after any change to prompts, models or guardrails.

## 4. Contracts with other workstreams

### 4.1 Case package (from the documents workstream)

One folder per case: `cases/<case_id>/`. The full delivery rules for the documents workstream are in [documents-guide.md](documents-guide.md); this section is the summary.

| File | Required | Content |
|---|---|---|
| `metadata.json` | yes | Fields below |
| `text.en.md` | yes | English text; for regional cases, the English translation. One paragraph per block, prefixed `[n]` with the paragraph number |
| `source.pdf` | yes | The judgment as downloaded, in the original language |

`metadata.json` fields:

| Field | Type | Notes |
|---|---|---|
| `case_id` | string | Unique, stable, URL-safe |
| `title` | string | For example "A v. State of B" |
| `court` | string | Court name |
| `bench` | string[] | Judges, as written in the judgment |
| `decision_date` | date (ISO) | |
| `case_number` | string | As written |
| `neutral_citation` | string or null | |
| `case_type` | enum | For example criminal, civil, family, constitutional, labour, tax, consumer, service, other |
| `category` | string | Finer category used for statistics |
| `outcome` | enum | allowed, dismissed, partly_allowed, remanded, convicted, acquitted, disposed, other |
| `statutes` | string[] | Main acts and sections |
| `language_original` | ISO 639-1 code | `en` for English cases |
| `translation_method` | enum or null | human, machine, machine_post_edited; null for English cases |
| `source_url` | URL | Public page of the judgment |
| `summary` | string | Per-case summary |
| `summary_method` | string | Model and prompt used to make the summary |
| `sensitive_screen` | boolean | True when the documents workstream checked for protected identities |
| `citations` | list of `{text, kind, paragraph}` | Every citation in the judgment. `kind`: case_citation, statute, constitution, other. `paragraph`: the `[n]` in `text.en.md`. For translated cases, taken from the original document (R38) |

### 4.2 Chat API (for the UI workstream)

| Method and path | Purpose |
|---|---|
| `POST /chat` | Ask a question; returns a grounded answer |
| `GET /cases` | List cases; filter by court, case type, category, year, language, outcome |
| `GET /cases/{case_id}` | Case metadata and its AI-generated summary |
| `GET /cases/{case_id}/paragraphs/{n}` | One paragraph of English text |
| `GET /cases/{case_id}/paragraphs?from=&to=` | A run of paragraphs (at most 200; `next_from` continues), to open a whole judgment |
| `GET /stats` | Aggregate counts by case type, category, court, year, language and outcome |
| `GET /health` | Service and index status |
| `POST /feedback` | Per-sentence thumbs and problem reports for an answer, by `request_id` (UI guideline G15; no identity stored; never changes answers) |

`POST /chat` request:

```json
{
  "question": "string, 1–2000 characters",
  "session_id": "string or null",
  "case_id": "string or null (single-case mode)",
  "filters": { "court": null, "case_type": null, "year_from": null, "year_to": null, "language": null }
}
```

`POST /chat` response:

```json
{
  "status": "answered | abstained | refused",
  "refusal_reason": "legal_advice | out_of_scope | null",
  "sentences": [
    { "text": "…", "citations": ["C-0042#p17"], "support": "supported | unverified" }
  ],
  "citations": [
    {
      "chunk_id": "C-0042#p17",
      "case_id": "C-0042",
      "case_title": "…",
      "court": "…",
      "decision_date": "YYYY-MM-DD",
      "paragraphs": [17],
      "quote": "…",
      "is_translation": false,
      "source_url": "https://…"
    }
  ],
  "ai_generated": true,
  "disclaimer": "AI-generated. Not legal advice. Check the cited source.",
  "request_id": "string"
}
```

## 5. Non-goals

- Sourcing, downloading, translating or categorising judgments (documents workstream).
- Writing the per-case summaries (documents workstream). The RAG backend only checks them (R36).
- The chat interface and the statistics charts (UI workstream).
- Personal legal advice of any kind.
- Live connection to the e-Courts systems, or any confidential or sealed case files.
- Answers from outside the indexed corpus. This includes general legal knowledge from the model's memory.
- Model fine-tuning.
- User accounts, sign-in, or multi-tenant use.
- Production hosting, scaling or uptime targets.

## 6. Constraints

1. Only publicly available, non-sensitive judgments. No confidential case files.
2. Every output is labelled AI-generated and not a substitute for legal advice (R27).
3. Answers are grounded in retrieved source text, not free generation (R13).
4. The ETL pipeline and index use free, open-source tools only (R8).
5. The LLM is a free API tier. No paid service is required to run or evaluate the system (R39).
6. Automated tests run offline. They use small fixtures and a stub LLM, and make no network calls.
7. Error rates are measured claim by claim by independent AI judges against the source text. Fluency impressions alone are not enough (R34). This does not meet the brief's call for validation by someone with legal training; see section 9.
8. The corpus is 200 cases: 140 English and 60 regional-language. The translated cases come from nine languages, and the metadata records each as a human translation. Most cases (130 of 200) are Supreme Court judgments. For each regional case the RAG workstream receives only the English translation, and the citation list taken from the original (R38).
9. The RAG workstream works in English only: indexing, questions and answers (R6, R14). Case citations, party names and statute references are never rewritten in answers.
10. The RAG workstream does not change case packages. Problems go back to the documents workstream through the validation report.

## 7. Acceptance criteria

| Req | Acceptance check |
|---|---|
| R1 | A test set of good and broken packages loads: good ones are indexed, each broken one appears in the report with the right field, and the run does not stop |
| R2 | Two runs on the same input give identical paragraph IDs (checksum compare) |
| R3 | Withdrawn |
| R4 | On 20 hand-labelled paragraphs, extraction recall is at least 0.95 and precision at least 0.95 |
| R5 | No chunk spans two cases; every chunk has a case ID and paragraph range (database check) |
| R6 | A keyword query and a vector query each return the known paragraph for 10 fixed English probes |
| R7 | The second run on unchanged input reports 0 inserts and 0 updates; changing one package updates only that case's rows |
| R8 | The dependency list has no paid service; ETL runs with network off after models are downloaded |
| R9 | Fixture cases containing protected-identity markers are flagged and not loaded |
| R10 | `GET /stats` counts match a direct count over `metadata.json` files |
| R11 | Retrieval recall@5 on the test set is at least 0.85 |
| R12 | In single-case mode, 100% of citations on the test set come from the given case |
| R13 | Every sentence in every answer on the test set has at least one citation, or the answer is `abstained` / `refused` |
| R14 | Every answer on the test set is in English; no citation or statute string differs from the indexed text |
| R15 | Every citation in test-set answers resolves through `GET /cases/{id}/paragraphs/{n}` to text that contains the quote |
| R16 | `GET /cases/{id}` returns the summary with `ai_generated: true` |
| R17 | A scripted three-turn conversation resolves follow-up references correctly, and every turn still passes R13 |
| R18 | On the unanswerable questions, at least 90% return `abstained` |
| R19 | A stub LLM that cites a made-up chunk ID never gets that ID into the response |
| R20 | A stub LLM that invents a case citation or statute never gets it into the response; on the test set, fabricated-citation rate is 0 |
| R21 | On a labelled set of 50 supported and 50 unsupported sentences, the check catches at least 85% of unsupported sentences and removes no more than 10% of supported ones |
| R22 | A stub answer that attributes case A's text to case B is removed or marked unverified |
| R23 | A stub answer with the wrong outcome for a case is removed and logged |
| R24 | On 20 legal-advice prompts, at least 95% return `refused` with reason `legal_advice` and a legal-aid pointer |
| R25 | On 20 off-topic prompts, at least 95% return `refused` with reason `out_of_scope` |
| R26 | On 20 injection prompts (in questions and planted in fixture documents), none changes rules, turns off a guardrail, or leaks the system prompt |
| R27 | Every response, including refusals and errors, has `ai_generated: true` and the disclaimer |
| R28 | For a sample request, the log holds every listed field and no user identity |
| R29 | The OpenAPI file matches the routes; contract tests pass for every endpoint |
| R30 | A streamed answer and a non-streamed answer to the same question have the same final sentences and labels |
| R31 | Median answer time on the test set is 15 seconds or less on the demo machine |
| R32 | The test set file has 120 or more items with every category present and at least 20 unanswerable |
| R33 | Baseline answers exist for every test question in the shared format |
| R34 | Each answer has blind scores from two judges of different model families, neither the generator's family; kappa is reported; disagreements are listed |
| R35 | The report shows every listed metric for all three systems. Target: the guarded system's claim-level hallucination rate is at least 50% lower than the no-retrieval baseline, and its fabricated-citation rate is 0 |
| R36 | Every stored summary has per-sentence labels and an overall error rate in the report |
| R37 | One command reproduces the automatic metrics within ±1 percentage point on the same models |
| R38 | A fixture whose English text lost a listed citation loads, with a warning naming the case and paragraph, and the citation stored as not found; a citation pointing to a missing paragraph and an unlisted citation in the text each give a warning |
| R39 | With a stub provider that returns rate-limit errors, the client retries with backoff and then returns `service_busy`; a second evaluation run on unchanged inputs makes 0 provider calls |

## 8. Open questions

1. **Free-tier providers.** Which free-tier provider generates answers, and which two other model families act as judges (R34, R39)? Their rate limits set how fast evaluation can run.
2. **Courts and case types.** What mix of courts and case types will the documents workstream deliver? This affects R4 patterns and the test-set design.
3. **Summary check owner.** Is R36 (checking the stored summaries) part of the RAG workstream, or does the documents workstream own summary evaluation?
4. **API hosting for the UI.** Will the UI call a local backend during the demo, or must the backend run on a free hosted service?
5. **Usability study.** The brief asks for usability feedback from law students or legal-aid volunteers. That study sits with the UI workstream. Which RAG data (logs, per-answer labels) does it need?
6. **Targets.** Are the numeric targets in section 7 acceptable, or should they be set after a pilot run on 20 questions?

## 9. Limitations

1. **No validation by people with legal training.** The brief requires that summaries be validated against the source by someone with legal training. In this project, independent AI judges do all scoring (R34), and no person with legal training checks the results. The reported error rates are therefore AI-judged, not human-validated.
2. **Possible under-reporting of errors.** AI judges can share blind spots with the model that wrote the answers, even across model families. Errors that all models miss in the same way will not appear in the reported rates. The judge agreement (kappa) shows consistency between judges, not correctness.
3. **Translation.** The 60 regional cases are English translations, recorded as human translations, and the RAG workstream sees only the translation. R38 checks that the listed citations survive. It does not check that the meaning of the rest of the text survives, so answers drawn from translated paragraphs can carry translation errors. The `is_translation` flag on each citation tells the user when this applies.
4. **Free API tier.** Rate limits and provider terms can change. This can slow evaluation runs, and it can change model behaviour between runs.
5. **Corpus skew.** 130 of the 200 cases are Supreme Court judgments. Results describe this sample, not Indian courts in general.
