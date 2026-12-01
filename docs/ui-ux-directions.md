# UI/UX directions

This document has three parts:

- a **design philosophy** for the chat and case-browsing interface, built from the Human–AI Interaction course this project belongs to;
- **plausible directions** for the UI workstream to prototype and test;
- the **API fields** each design element depends on.

Read sections 1–2 for the philosophy, section 4 for the directions, and sections 5–8 when building. The RAG backend contract is in [02-prd.md](02-prd.md) section 4.2.

Related:
- [hci-course-context.md](hci-course-context.md): the full course distilled into traceable rules (`[L10-G2]`, `[L20-R3]`, …), with four more principles (P10–P13).
- [study-protocol.md](study-protocol.md): the studies that produce the brief's deliverables. It replaces section 8 below as the plan to follow.
- [../ui/README.md](../ui/README.md): the built interface (directions B + A + D, with C as a setting and a study condition).

---

## 1. What the course teaches that shapes this interface

The course frames Human–AI Interaction as designing AI around the people who use it. That means considering users from the start, and judging a system by acceptability, user experience and societal impact as well as by accuracy. The lessons below apply most directly to a legal summarisation tool.

| Course topic | The lesson | What it means here |
|---|---|---|
| Understanding people: perception, cognition | Working memory holds about 2–6 items. Recognition beats recall. Visual saliency decides what is seen first | Few things on screen at once. Example questions instead of a blank box. The verification status must be the most salient thing on an answer |
| Understanding people: needs (Self-Determination Theory, psychological needs) | People need autonomy, competence and security. Quasi-needs (streaks, infinite scroll) are learned cravings, not needs | Litigants are often anxious, and they need security and a sense of control. No engagement loops, no gamification, no dark patterns |
| Behaviour change and dark patterns | Nudges and dark patterns can manipulate. "Transparency is the line" | Never hide the disclaimer, never use fake urgency, never make the legal-aid route hard to find |
| Prototyping | Low fidelity for exploring, medium for fine-tuning. Horizontal, vertical and scenario prototypes. Wizard of Oz for complex AI behaviour | Start on paper. Use Wizard of Oz to test answer designs before relying on the live backend |
| Evaluation | Heuristic evaluation (Nielsen's 10), cognitive walkthrough, think-aloud, controlled experiments, respect for participants | Section 8 |
| Guidelines for Human–AI Interaction (18 guidelines, Amershi et al., CHI 2019) | Make clear what the system can do and how well. Support efficient correction and dismissal. Scope services when in doubt. Make clear why the system did what it did | Section 7 maps all 18 |
| Interaction as a dialogue | The gulfs of execution and evaluation. Communication repair. Dialogue metrics: turns to goal, error-recovery cost, reversibility | Users must be able to tell *whether an answer is grounded* (gulf of evaluation) and to rephrase easily after an abstention (repair) |
| Practical ML | ML adds uncertainty and will be wrong sometimes. Severe failures need mitigation. Model cards | Design the failure states as carefully as the answers. Publish an "About this tool" card |
| Dataset documentation (Data Cards) | Layered ("telescopic") detail: summary, then detail, then deep dive, for different stakeholders | Every answer and every case page unfolds in three layers |
| Fairness and bias | Representational harm. Quality can be uneven across languages | Translated cases must be clearly flagged, but never treated as second-class |
| Explainability | "An explanation is an interface. Design it for a specific person and a specific decision." Different audiences need different explanations. Offer a route to a human | A litigant, a clerk and an auditor each need a different view of the same answer |
| LLM safety | Hallucination (the course cites the *Mata v. Avianca* sanctions over invented case citations). "I'm not sure" must be acceptable in the UI. Cite sources the user can click and check. Defence in depth | Clickable paragraph citations everywhere. Abstention shown as a normal, useful result |
| Appropriate reliance | Aim for appropriate reliance, not maximum trust. Explanations can *increase* over-reliance (Bansal et al., 2021). Cognitive forcing reduces over-reliance but lowers satisfaction (Buçinca et al., 2021). Calibrated confidence calibrates trust (Zhang et al., 2020). Fluent text breeds trust, and first-person uncertainty reduces over-reliance (Kim et al., 2024). Teaching how the AI fails helps (Chiang & Yin, 2022) | The core of this document: *"what works makes people engage with the case, not just with the AI's answer."* |
| Governance | Contestability: a real route to a human. Incident tracking after launch | A "report a problem" path on every answer, plus legal-aid contacts |
| Algorithmic auditing | Systems should be open to audit: by code, users, scraping, API, sock puppets, crowds | A request ID on every answer. Visible guardrail decisions in an auditor view |
| Eye tracking (*Same Scrutiny, More Time*, ASE 2026) | Labelling content as AI-generated made reviewers spend up to 60% more time, but with **no more thorough** scanning | An "AI-generated" label alone does not make people check. The interface must make checking *structural* and cheap |
| Qualitative analysis | Thematic analysis of interviews and think-aloud | How to analyse usability feedback (section 8) |

---

## 2. Design philosophy: evidence first, answer second

One sentence: **the judgment is the product, and the AI is a guide to it.** Every design choice should move the user's attention from the AI's words to the court's words, at the lowest possible effort.

### P1. The source is the product
The court's paragraph is the authority, and the AI sentence is a pointer to it. Every claim links to the exact paragraph it came from, one click or tap away. The source opens next to the answer, not in a new tab.
*Why:* this closes the gulf of evaluation. A user can only judge whether an answer is right by seeing what it rests on.
*Anti-pattern:* a polished paragraph of AI text with a "Sources" list at the bottom.

### P2. Calibrate, don't comfort
Aim for appropriate reliance, not trust. Show what the guardrails actually know:
- **Supported:** the sentence passed the claim check against its cited paragraph.
- **Unverified:** it passed every rule, but the claim check could not confirm it.

Sentences that failed a check never reach the user. Abstaining ("I could not find this in the indexed judgments") is a good, normal result, not an error.
*Why:* fluent text is over-trusted (Kim et al., 2024), and an LLM's own stated confidence is poorly calibrated (L20–21). Our verification labels come from deterministic checks, so they are more honest than a model's self-reported percentage.
*Anti-patterns:*
- a "94% confident" badge;
- a typing animation that makes the answer look thought through;
- a cheerful tone on an empty result.

### P3. Make checking cheaper than trusting
Checking the evidence should take less effort than accepting the answer:
- hover a citation to see the quote;
- click it to scroll the judgment to the highlighted paragraph;
- use the keyboard to step through citations.

*Why:* explanations reduce over-reliance only when checking is easier than solving the task (Vasconcelos et al., 2023). The *Same Scrutiny, More Time* study shows that labels alone do not produce scrutiny.

### P4. Say what it can and cannot do, before and during use
Before the first question, show:
- what the tool covers (about 200 public judgments, English text, translated cases marked);
- what it does not do (no personal legal advice, no cases outside the corpus);
- how it fails (it abstains when unsure, and it can still be wrong).

During use, repeat the relevant limit in context. For example, a translated-case notice appears next to a citation from a translated case.
*Why:* guidelines G1 and G2. "Teach how the AI fails" lowers over-reliance.

### P5. Respect the person's situation
Many users are litigants or legal-aid clients. They may be stressed, short on time, not native English speakers, or on a cheap phone with slow internet.
- Write in plain language, in short sentences.
- No streaks, no gamification, no "people also asked" rabbit holes.
- Show the legal-aid route plainly and kindly, never as a dead-end refusal.

*Why:* psychological needs (security, autonomy, competence), the ethics of behaviour change, and contestability.

### P6. Failure is a first-class state
Abstained, refused (legal advice), refused (out of scope), service busy, and network error each have a designed screen. Each one says what happened, why, and what the user can do next.
*Why:* Nielsen's H9 (help users recognise and recover from errors), guidelines G10 (scope services when in doubt) and G11 (make clear why), and communication repair in dialogue design.

### P7. Layered detail for different readers
Show everything in three levels, following the Data Cards idea:
1. **Summary:** the answer sentences with their status.
2. **Detail:** the quoted paragraphs, case name, court and date.
3. **Deep dive:** the full judgment, its metadata, and (for auditors) the guardrail notes and request ID.

A litigant stops at level 1 or 2. A law student lives at level 2–3. An auditor needs level 3.

### P8. Accountable by design
Every answer carries its `request_id`, model, and prompt version (in the deep-dive layer). It can be reported in two taps, and feedback is per sentence (G15). When the model or prompt changes, the "About this tool" card says so (G18).
*Why:* governance, auditing and contestability. It also makes the evaluation in section 8 possible.

### P9. Equal care across the corpus
- Translated judgments are marked with the actual language and method from metadata, for example "Translated from Punjabi (human translation)". The mark is visible and neutral, and is not shown as a warning colour on every line. (The delivered corpus records `translation_method: human` for all 60 translated cases, from nine languages; never hard-code "machine".)
- Categories and statistics use neutral wording.
- Do not imply that a translated case is less authoritative. Only say that its English text may differ from the original.

*Why:* representational harm and uneven quality across languages (L15–19).

---

## 3. Users and their key tasks

| User | Typical task | Main risk | Layer |
|---|---|---|---|
| Litigant or member of the public | "What did the court decide in a case like mine, and why?" | Over-reliance; reading general information as advice about their own case | 1–2 |
| Court clerk | "Parties, dates, orders, outcome of case X" | Copying a wrong detail into a record | 2 |
| Law student or legal-aid volunteer | "How have courts treated bail after the chargesheet is filed?" | Citing a misattributed holding | 2–3 |
| Auditor or reviewer (and our evaluation) | "Why did the system say this? What did it remove?" | Missing guardrail failures | 3 |

---

## 4. Plausible directions

Four directions, each a full concept. They can be combined. Section 4.5 gives a recommendation.

### 4.1 Direction A: "Reading room" (document-first split view)

The judgment is always on screen. The AI works in a side panel, and citations scroll and highlight the judgment.

```
┌──────────────────────────────────────────────────────────────────────────┐
│ AI-generated. Not legal advice. Check the cited source.   About this tool│
├──────────────────────────────────────┬───────────────────────────────────┤
│ Arjun Mehta v. State of Fictionland  │ Ask about this judgment           │
│ High Court · 20 Nov 2024 · Allowed   │ ┌───────────────────────────────┐ │
│ [Summary ▾] [Citations ▾]            │ │ Why was bail granted?         │ │
│                                      │ └───────────────────────────────┘ │
│ [4] The Public Prosecutor opposed…   │                                   │
│▌[5] The investigation is over, the   │ ✓ The investigation was complete  │
│▌    chargesheet is filed, and the    │   and the trial was not likely to │
│▌    trial is not likely to finish…   │   finish within a year.  [¶5]     │
│ [6] The appeal is allowed…           │ ✓ The court said bail is the rule │
│                                      │   and jail the exception. [¶5]    │
│                                      │ Found in ¶5 · 2 of 2 supported    │
└──────────────────────────────────────┴───────────────────────────────────┘
```

- **Best for:** law students, clerks, and single-case mode (`case_id` filter).
- **Strengths:** P1 and P3 at their strongest. Checking is a glance, not a task. The judgment is always the frame of reference.
- **Risks:** too dense on phones, where it becomes two tabs ("Answer" / "Judgment") with a sticky citation bar. It is less suited to questions across many cases.
- **API:** `GET /cases/{id}`, `GET /cases/{id}/paragraphs/{n}`, `POST /chat` with `case_id`; `citations[].paragraphs` drives the highlight.

### 4.2 Direction B: "Chat with receipts" (conversation-first)

A familiar chat, but every sentence carries its receipt: a citation chip and a status mark. A source drawer slides in when a chip is tapped.

```
┌───────────────────────────────────────────────┐
│ AI-generated. Not legal advice.               │
│                                               │
│  You: Why was bail granted to the appellant?  │
│                                               │
│  ┌─────────────────────────────────────────┐  │
│  │ ✓ The investigation was complete and     │  │
│  │   the trial was far off.  [Mehta ¶5]     │  │
│  │ ✓ Section 439 CrPC must be used with     │  │
│  │   regard to liberty.      [Mehta ¶5]     │  │
│  │                                          │  │
│  │ 2 sentences · both checked against the   │  │
│  │ judgment · Open judgment →               │  │
│  │ 👍 👎  Report a problem                   │  │
│  └─────────────────────────────────────────┘  │
│                                               │
│ ┌─ Source: Mehta v. State, ¶5 ─────────────┐  │
│ │ "The investigation is over, the           │  │
│ │ chargesheet is filed, and the trial…"     │  │
│ │ High Court of Fictionland · 20 Nov 2024   │  │
│ │ View in judgment → · Original PDF →       │  │
│ └───────────────────────────────────────────┘ │
│ [ Ask a question about the judgments…    ] ⏎ │
└───────────────────────────────────────────────┘
```

- **Best for:** litigants and first-time users, and questions across all cases.
- **Strengths:** low gulf of execution, because everyone knows chat. It works on phones. Conversation context supports follow-up questions (R17).
- **Risks:** chat is the format that most invites over-reliance, because fluent and confident text gets trusted. Mitigations:
  - one claim per line, never a merged paragraph;
  - a status mark on every line;
  - no typing animation;
  - the answer appears only after the guardrails have run, never streamed raw.
- **API:** `POST /chat`, `sentences[]`, `citations[]`, `status`, `message`, `refusal_reason`.

### 4.3 Direction C: "Verify first" (cognitive-forcing research mode)

The interface asks the user to engage with the evidence before showing the AI's conclusion. Two variants:

- **C1, evidence first:** show the retrieved paragraphs and ask "What do you think the court decided?" (one tap: allowed / dismissed / not sure). Then reveal the AI answer next to the user's own reading.
- **C2, claim checklist:** show the AI sentences folded. Each opens to its quote with "Does this paragraph say this? Yes / No / Unsure". The full answer unlocks after the first check.

```
┌───────────────────────────────────────────────┐
│ Step 1 of 2 · Read the relevant paragraphs     │
│ ┌───────────────────────────────────────────┐ │
│ │ [6] The appeal is allowed. The appellant  │ │
│ │ shall be released on bail on furnishing…  │ │
│ └───────────────────────────────────────────┘ │
│ What did the court decide?                    │
│ ( ) Bail granted  ( ) Bail refused  ( ) Unsure │
│                         [ Show AI answer → ]  │
└───────────────────────────────────────────────┘
```

- **Best for:** the research study, and students learning to read judgments. It is not the default for litigants.
- **Strengths:** this is the intervention family with the clearest evidence for *reducing* over-reliance (Buçinca et al., 2021). It is the strongest experimental contribution for the CHI paper.
- **Risks:** slower, and rated less pleasant. Use it as a **mode** or a **study condition**, not as everyone's default.
- **API:** the same `POST /chat` response. The UI orders and hides parts of it, so no backend change is needed.

### 4.4 Direction D: "Case explorer and insights" (browse-first)

A searchable, filterable list of the corpus, with the statistics view and an "About this data" card.

```
┌──────────────────────────────────────────────────────────────┐
│ 200 public judgments · 140 English · 60 translated            │
│ About this data ▸                                             │
├───────────────┬──────────────────────────────────────────────┤
│ Filters       │ Case type ▇▇▇▇▇▇ criminal 62                  │
│ ☐ Criminal    │           ▇▇▇▇ civil 41                       │
│ ☐ Civil       │           ▇▇ consumer 18 …                    │
│ ☐ Consumer    │ Outcome  ▇▇▇▇▇ allowed · ▇▇▇▇ dismissed …     │
│ Court  [All ▾]│──────────────────────────────────────────────│
│ Year 2015–24  │ Mehta v. State · HC · 2024 · Allowed · bail   │
│ Language [▾]  │ Varma v. Desai · DC · 2023 · Dismissed · prop │
│ Outcome [▾]   │ Rao v. Bright Appl. · Consumer · Translated ⓘ │
└───────────────┴──────────────────────────────────────────────┘
```

- **Best for:** the statistical-insights section, clerks, and anyone who wants to *find* a case before asking about it.
- **Strengths:** recognition over recall (H6), and no prompt to write. It sets honest expectations about the corpus (P4). The "About this data" card follows the Data Cards pattern: a one-line summary, then a paragraph, then a deep dive covering the source courts, translation method, citation-check results and known gaps.
- **Risks:** statistics invite over-reading, for example concluding that "courts allow most bail appeals" from a 200-case sample. Every chart needs a caption saying it describes this sample, not Indian courts in general.
- **API:** `GET /cases` (filters), `GET /stats`, `GET /cases/{id}`.

### 4.5 Recommendation

Build **B as the entry point**, with **"Open judgment" leading into A** for deep reading, and **D as the browse and statistics area**. Keep **C as a switchable mode** and use it as the experimental condition in the study (section 8). Together these cover all four users and all three layers. The trust-calibration lessons from the course then become something we can measure.

---

## 5. Component rules (build these the same way in every direction)

### 5.1 Answer card
- **One sentence per line**, each with its status mark and its citation chip(s), in that order.
- The **status mark** is the most salient element on the line: ✓ "Checked against the judgment" for `supported`, and ○ "Not confirmed by the check" for `unverified`. Use icon plus words, never colour alone (accessibility).
- **Footer:** "N sentences · M checked against the judgment", plus "Open judgment →", per-sentence feedback, and "Report a problem".
- **Copy and share** always include the citations, the case names and the disclaimer. A copied answer must never lose its receipts.
- **No** raw streaming of text before the guardrails finish. Show a neutral "Checking the judgments…" state instead.

### 5.2 Citation chip and source drawer
- The chip shows a short case name and paragraph: `[Mehta ¶5]`. Avoid opaque IDs like `FX-001#p4-5` at layer 1; they belong in the deep-dive layer.
- Hover or long-press shows the quote. Click or tap opens the drawer, or scrolls the reading room, and highlights the exact paragraphs.
- The drawer shows the quote, case title, court, date, "View in judgment" and "Original PDF" (`source_url`).
- If `is_translation` is true, the drawer says: "English translation of a judgment in [language] ([translation_method]). Check the original for exact wording."

### 5.3 States: every outcome is designed

| State (API) | Headline | Body | Next step offered |
|---|---|---|---|
| `answered` | — | Answer card | Open judgment · follow-up |
| `abstained` | "I could not find this in the indexed judgments." | "The tool only answers from 200 public judgments. It does not guess." | Rephrase tips · browse cases (D) · ask about a specific case |
| `refused` + `legal_advice` | "I can't advise on your own case." | The legal-aid message (DLSA, NALSA), in a calm, supportive tone | Legal-aid contacts · "Ask a general question instead" with examples |
| `refused` + `out_of_scope` | "I can only answer questions about the indexed court judgments." | One-line explanation | Example questions |
| HTTP 503 `service_busy` | "The service is busy right now." | "Your question was not lost." | Retry (keep the question in the box) |
| Network or other error | "Something went wrong on our side." | Request ID, small | Retry · report |

In every state the disclaimer stays visible (R27). Never show an empty card.

### 5.4 Onboarding and empty state
- A short "What this tool can and can't do" card (G1, G2, P4), in three bullets, which can be dismissed but reopened from "About this tool".
- 4–6 **example questions** to tap (recognition over recall, H6). Mix single-case examples ("What did the court decide in …?") and cross-case ones ("How have courts treated bail after the chargesheet is filed?").
- No sign-up, no tracking prompt, no "Allow notifications".

### 5.5 Disclaimer
- A persistent, quiet banner: "AI-generated. Not legal advice. Check the cited source." It cannot be removed.
- It appears again inside every copied or shared answer.
- It must not be a modal that people click through without reading. That is introjected compliance, the "mandatory training you click through fast" anti-pattern from L4.

### 5.6 Microcopy
- Plain English, short sentences, an active voice for the system ("I could not find…").
- **First-person uncertainty where it is true** ("I could not confirm this sentence"), because it reduces over-reliance (Kim et al., 2024). Do not hedge every sentence, because over-hedging lowers trust in correct answers too.
- Polite, non-judgmental phrasing (G5), for example "Try asking about…", not "Invalid question".
- Never use "I think" or "I believe" for supported sentences. The evidence speaks, not the model.

### 5.7 Feedback and reporting
- Thumbs up or down per sentence, and "Report a problem" per answer, with categories: wrong fact, wrong case, wrong outcome, missing information, other.
- Reports carry `request_id`, so the backend audit log can be checked (P8). This also produces user-reported errors for the evaluation.

---

## 6. API fields each element needs

From `POST /chat` (PRD section 4.2, built in M5–M6):

| UI element | Field |
|---|---|
| State screen | `status`, `refusal_reason`, `message` |
| Answer lines | `sentences[].text` |
| Status mark | `sentences[].support` (`supported`, `unverified`) |
| Citation chips | `sentences[].citations[]` resolved via `citations[].chunk_id` |
| Chip label | `citations[].case_title`, `citations[].paragraphs` |
| Source drawer | `citations[].quote`, `court`, `decision_date`, `source_url`, `is_translation` |
| Disclaimer | `ai_generated`, `disclaimer` |
| Deep dive (auditor) | `request_id`, model and prompt version, guardrail notes. M7 will expose these through the audit log |

Case and statistics views use `GET /cases`, `GET /cases/{id}`, `GET /cases/{id}/paragraphs/{n}` and `GET /stats` (M7).

---

## 7. The 18 Guidelines for Human–AI Interaction, applied

| # | Guideline | How this interface applies it |
|---|---|---|
| G1 | Make clear what the system can do | Onboarding card, example questions, corpus count in D |
| G2 | Make clear how well it can do it | "It abstains when unsure, and can still be wrong." Status marks. "About this tool" reports measured error rates once the evaluation exists |
| G3 | Time services based on context | No unprompted pop-ups. Help appears only after an abstention or refusal |
| G4 | Show contextually relevant information | The source drawer opens on the cited paragraph. The translation notice appears only for translated citations |
| G5 | Match relevant social norms | Polite, respectful tone. Legal terms explained in plain words |
| G6 | Mitigate social biases | Neutral wording for categories and parties. Equal care for translated cases (P9) |
| G7 | Support efficient invocation | The question box is always available. "Ask about this judgment" in A. Example questions |
| G8 | Support efficient dismissal | The onboarding card and drawers close in one action. C mode can be switched off |
| G9 | Support efficient correction | Edit and resend the question. Per-sentence feedback. Report a problem |
| G10 | Scope services when in doubt | Abstention with rephrase tips. A "Did you mean this case?" suggestion when a case name is ambiguous (future) |
| G11 | Make clear why the system did what it did | Each sentence shows its paragraph. Abstentions and refusals say why. The deep-dive layer shows guardrail notes |
| G12 | Remember recent interactions | Session follow-ups (R17). A recently viewed cases list |
| G13 | Learn from user behaviour | **Deliberately not done:** answers must stay grounded and the same for everyone. Personalisation is limited to UI conveniences |
| G14 | Update and adapt cautiously | Prompt and model changes are versioned, and the same question gives the same answer, since it is cached |
| G15 | Encourage granular feedback | Per-sentence thumbs, categorised reports |
| G16 | Convey the consequences of user actions | "Reports go to the project team for review. They do not change answers automatically." |
| G17 | Provide global controls | Settings for text size, C mode on or off, and the default view (chat or reading room) |
| G18 | Notify users about changes | A "What's new" line in "About this tool" when the model, prompt or corpus changes |

---

## 8. How to evaluate (meets the brief's usability criterion)

The brief asks for positive usability feedback from law students or legal-aid volunteers. The course gives the method.

### 8.1 Prototype path
1. **Paper or Post-it prototypes** of directions A–D, for 5-minute team critique (low fidelity, for choosing directions).
2. **Wizard of Oz, medium fidelity:** a Figma or HTML prototype where a teammate pastes pre-written answers. These include deliberately wrong ones for the reliance study (8.4). This lets the study run before or alongside the live backend.
3. **A coded prototype** on the real API (M7) for the final usability test.

### 8.2 Without users (cheap, early)
- **Heuristic evaluation** against Nielsen's 10 by 3–5 independent evaluators, plus the 18 guidelines in section 7. Individual evaluators miss problems, so pool the findings.
- **Cognitive walkthrough** of three tasks:
  1. find out why bail was granted in a case;
  2. check whether a claim is in the judgment;
  3. recover after an abstention.

  For each step, ask whether the user knows what to do and whether they can tell it worked.

### 8.3 With users: usability (qualitative)
- **Think-aloud** sessions with 5–8 law students or legal-aid volunteers on scripted tasks. Optionally use **constructive interaction** (pairs), which is more natural than solo think-aloud.
- Analyse with **thematic analysis**: familiarise, code, build themes, review, name. Themes are meaning-based patterns, not topic lists.
- Collect **SUS** and short interviews afterwards.
- **Participant care**, as the course requires:
  - consent, and the right to stop at any time;
  - it is the system that is being tested, not the participant;
  - no identifiable results published;
  - recordings shown outside the team only with written consent.

### 8.4 With users: appropriate reliance (quantitative, the research contribution)
- **Question:** do verification cues and verify-first design improve how well people detect wrong AI answers?
- **Hypothesis H1:** participants using C (verify first) accept fewer wrong answers than participants using B (chat with receipts), without a large loss in accepting correct ones.
- **Design:**
  - within-subjects, because each participant sees both designs;
  - a **Latin square** for order and case sets;
  - about 12 cases each, with a fixed share of **planted errors**: a wrong outcome, a wrong paragraph, an invented citation.
- **Errors must be planted with Wizard of Oz.** The live system removes most such errors, so they can't be studied without planting them. Do this only in the lab, and tell participants afterwards.
- **Dependent variables:**
  - over-reliance (wrong answers accepted);
  - under-reliance (correct answers rejected);
  - task accuracy and time;
  - SUS;
  - a trust questionnaire.
- **Sample size:** use G*Power. The course rule of thumb is at least 10 participants. Report effect sizes, not only p-values.
- **Validity:** counterbalance, pilot first, and use the same tasks and instructions for all participants.

### 8.5 Optional: gaze
The *Same Scrutiny, More Time* study measured fixation time and saccade length. A similar measure (time on the source drawer versus on the answer) can be logged from UI events without an eye tracker. Use real eye tracking only with a research-licensed tracker and consent.

---

## 9. Anti-patterns: never ship these

- A model's self-reported confidence percentage ("I'm 92% sure").
- Streaming raw model text before the guardrails run, or a typing animation.
- Merged paragraphs that hide which claim comes from which source.
- A disclaimer that can be dismissed for good, or that appears only once in a modal.
- Anthropomorphic framing ("your AI lawyer", or an avatar with a name).
- Streaks, badges, "you asked 5 questions today!", or notification prompts.
- A dead-end refusal with no legal-aid route.
- Hiding that a case is translated, or flagging it in alarm colours.
- Statistics without a "this sample only" caption.
- Copy or share that drops the citations or the disclaimer.

---

## 10. Draft contribution and benefit statement (CHI, 30 words or fewer)

> Presents a citation-grounded summarisation interface for Indian court judgments, and measures how verify-first design affects law students' reliance on AI answers; informs safer legal-aid AI tools.

Contribution types: **artifact** (the interface and guardrail-aware design) and **empirical** (the reliance study).

---

## 11. Open questions for the UI workstream

1. Which device matters most for the demo and the study: desktop (favours A) or phone (favours B)?
2. Are law-student participants available for both the think-aloud sessions and a within-subjects reliance study? Roughly how many?
3. Which stack and design tool will the UI use: Figma for Wizard of Oz, then which web framework?
4. Should C (verify first) be visible to all users as an optional mode, or only inside the study?
5. Do you want a Hindi or other-language interface later? The backend answers in English only, so the interface would still show English answers.
