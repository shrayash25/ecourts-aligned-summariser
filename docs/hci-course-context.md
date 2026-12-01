# Course context for the UI/UX and study workstream

This file condenses the BITS F364 *Human–AI Interaction* course (Prof. Siddharth Mehrotra, 2026) into the decisions it forces on the **Legal RAG chatbot**. Use it whenever you design a screen, write interface copy, plan the study or write the paper.

- **Read with:** [ui-ux-directions.md](ui-ux-directions.md) (design philosophy P1–P9, directions A–D) and [study-protocol.md](study-protocol.md) (the evaluation that produces the deliverables).
- **Traceability:** every rule has an ID such as `[L10-G2]` or `[L20-R3]`. Put these IDs in design reviews, issue titles, heuristic-evaluation sheets and the paper's design-rationale table, so each design choice traces back to the course.
- **Source:** the course slides, kept locally in `hci-slides/` (gitignored, never committed). This file paraphrases them. Do not paste slide content into the repo.
- **Excluded:** `KRD_Chapter10_lecture_notes.pdf` (chemical reactor design) was in the slide folder but is not part of this course.

---

## 0. What the course asks of this project

| Item | Requirement | What it means for us |
|---|---|---|
| Stance | Human-centric AI: consider users throughout; build their constraints in early; judge the system on acceptability, user experience and societal impact as well as accuracy `[L1-1]` | The hallucination rate (accuracy) is necessary but not sufficient. We must also show usability, appropriate reliance and harm mitigation |
| Output | A research article for the **CHI Student Research Competition** (SRC, 5 pages) or a poster (4 pages + poster) `[L20-0]` | One paper, two contributions at most three `[L22-3]` |
| Deadlines (from slides) | Final report 1 Dec 2026; conference submission 15 Dec 2026; invited reviewed submissions 15 Jan 2027 | The study must be small, piloted, and runnable in a few lab days |
| Blog post | Mandatory, **100% human-written** `[L27-0]` | No AI-generated text in the blog post. This file and the tooling must not be used to write it |
| Brief (project 11) | Measured hallucination/error rate vs an unconstrained baseline; positive usability feedback from law students or legal-aid volunteers; public non-sensitive judgments; "AI-generated, not legal advice" label; RAG grounded in the source preferred over free generation | The study protocol is built around these two measurable deliverables |

---

## 1. Lecture-by-lecture: principle → interface rule

Each row: what the course teaches (paraphrased), then the rule it creates for this chatbot.

### L2 Understanding people: perception

| ID | Principle | Rule for the chatbot |
|---|---|---|
| L2-1 | You cannot design for people you do not understand. Behaviour is driven by things you cannot observe directly, so use theories, concepts, taxonomies, models and guidelines to reason about users | Write personas from real proxy users (law students, legal-aid volunteers, litigants) before building. Do not design from developer intuition |
| L2-2 | Seven dimensions of the human: perception and motor control (core), cognition and needs (inner), experience (outer), communication and collaboration | Check every screen against all seven, especially for a stressed litigant on a phone (perception, motor) and a volunteer helping a client (collaboration) |
| L2-3 | Useful knowledge is revisable, simplifying, actionable and justifiable | Design rationale must be written down, and changed when the study shows otherwise |

### L3 Understanding people: cognition

| ID | Principle | Rule for the chatbot |
|---|---|---|
| L3-1 | Visual saliency decides what is seen first | The verification status of each sentence must be the most salient element of an answer, before the text itself |
| L3-2 | Working memory holds about 2–6 items | At most ~4 top-level actions per answer. One claim per line. Never a wall of text |
| L3-3 | Recognition beats recall | Example questions to tap; case pickers instead of typing case numbers; filters instead of query syntax |
| L3-4 | Reading is saccades (~230 ms each, ~13 characters); long lines and dense text slow reading | Line length ≈ 60–75 characters; plain language; the quoted paragraph is shown in short, highlighted form first |
| L3-5 | Power law of practice; GOMS / Model Human Processor predicts task time (Project Ernestine: the "improved" design was 3% slower) | Count the steps to check a claim (target: one click or tap). Use a GOMS-style keystroke count in the cognitive walkthrough |
| L3-6 | Classical conditioning: environments trigger learned actions | Do not train users to click "accept" by habit. No "Looks good ✓" button that becomes a reflex |

### L4 Needs and motivation

| ID | Principle | Rule for the chatbot |
|---|---|---|
| L4-1 | Six psychological needs (Hassenzahl): relatedness, meaning, stimulation, competence, popularity, **security** | Litigants come with a security need (fear about their case). Tone: calm, respectful, never alarming |
| L4-2 | Self-Determination Theory: autonomy, competence, relatedness | **Autonomy:** the user decides what to read and can always open the source. **Competence:** the interface teaches the user to read a judgment, not to depend on the AI. **Relatedness:** a human route (legal aid) is always visible |
| L4-3 | Values vs needs; Friedman's 25-cent switch: a cheap, visible control that protects a value | Our "25-cent switch": a visible control to view the original source, plus a clear statement that questions are not linked to identity |
| L4-4 | Quasi-needs (streaks, infinite scroll, loot boxes) are learned cravings, not needs | No streaks, badges, "people also asked", infinite feeds or engagement counters |
| L4-5 | Internalisation continuum: external → introjected → identified → integrated regulation. Compliance training clicked through quickly is external regulation | The disclaimer must not be a click-through modal. Checking sources should become an identified habit ("I check because it matters"), helped by making it cheap |
| L4-6 | Behaviour change is an ethical obligation. "Transparency is the line" | Any nudge toward checking sources must be visible and explainable to the user |

### L5–L6 Behaviour change, dark patterns, prototyping

| ID | Principle | Rule for the chatbot |
|---|---|---|
| L5-1 | Transtheoretical model: precontemplation, contemplation, preparation, action, maintenance | Onboarding meets first-time users where they are. No assumption that they know what a "paragraph citation" is |
| L5-2 | Dark patterns: disguised ads, fake urgency, hard opt-out, hidden costs, bad defaults | None of these. Defaults favour safety: citations shown, disclaimer on, sources expanded on the first answer |
| L5-3 | Nudges are psychological effects that steer choice | Allowed: the source preview opened by default for the first answer. Not allowed: hiding the "report a problem" path |
| L6-1 | Low fidelity for exploring, medium for fine-tuning, high for realism. Horizontal, vertical and scenario prototypes; evolutionary vs throwaway | Paper → Wizard-of-Oz medium-fidelity → coded prototype on the real API |
| L6-2 | Polished prototypes suppress criticism ("looks done") | In think-aloud sessions say that the design is unfinished, and invite criticism |
| L6-3 | Wizard of Oz: a human or script simulates complex system behaviour | The study runs on **pre-generated answers** (fixtures) so every participant sees identical, controlled output. This is the course-sanctioned method for complex AI behaviour |

### L7–L9 Evaluation

| ID | Principle | Rule for the chatbot / study |
|---|---|---|
| L7-1 | Evaluate throughout; early designs analytically, later ones with users | Heuristic evaluation and cognitive walkthrough before any participant session |
| L7-2 | Without users: literature review, cognitive walkthrough, heuristic evaluation (3–5 independent evaluators), model-based evaluation (GOMS) | Use Nielsen's 10 plus the 18 HAI guidelines as the heuristic set. Pool findings across evaluators |
| L7-3 | With users, qualitative: model extraction, silent observation, think-aloud, constructive interaction, retrospective testing | Think-aloud for usability. Model extraction ("what does ✓ mean?") checks whether users understand verification marks |
| L7-4 | Quantitative: controlled experiments with hypotheses, IVs/DVs, between- vs within-subjects, Latin square, randomisation ≠ counterbalancing, pilot first, ≥10 participants, power analysis (G*Power), α = 0.05 | Within-subjects comparison of baseline vs grounded, Latin-square counterbalanced (see the study protocol) |
| L7-5 | Validity (internal, external) and reliability (replicable procedure) | Fixed tasks, scripted instructions, pre-registered analysis, the same stimuli for everyone |
| L7-6 | Dealing with users: test the system, not them; the right to stop; privacy; consent; never show dissatisfaction; debrief; recordings shown outside the team only with written consent | Built into the study flow: consent screen, "you can stop at any time", debrief screen, no names in exports |
| L8-1 | Nielsen's heuristics: H1 visibility of status, H2 match with the real world, H3 user control, H4 consistency, H5 error prevention, H6 recognition over recall, H7 flexibility and efficiency, H8 minimalist design, H9 error recovery, H10 help | Each heuristic has a concrete answer in the interface (section 3) |

### L10 Guidelines for Human–AI Interaction (Amershi et al., CHI 2019)

Initially: **G1** make clear what it can do; **G2** make clear how well. During interaction: **G3** time services to context; **G4** show contextually relevant information; **G5** match social norms; **G6** mitigate social biases. When wrong: **G7** efficient invocation; **G8** efficient dismissal; **G9** efficient correction; **G10** scope services when in doubt; **G11** make clear why. Over time: **G12** remember recent interactions; **G13** learn from behaviour; **G14** update and adapt cautiously; **G15** encourage granular feedback; **G16** convey consequences of actions; **G17** global controls; **G18** notify about changes.

`[L10-G2]` is implemented in two layers: the AI's *own* deterministic check labels ("checked against the judgment"), and the **measured** error rates from the study, published in the "About this tool" card once they exist. The full mapping is in [ui-ux-directions.md §7](ui-ux-directions.md).

### L11 Interaction as a dialogue

| ID | Principle | Rule for the chatbot |
|---|---|---|
| L11-1 | LLM prompting is brute-force trial and error when quality is poor (Liu & Chilton) | Do not make users "prompt engineer". Offer example questions, case scoping and rephrase suggestions |
| L11-2 | Norman's seven stages; gulf of execution (what do I do?) and gulf of evaluation (did it work?) | Execution: a single box, examples, case filter. Evaluation: per-sentence check marks and one-click sources so users can tell whether an answer is grounded |
| L11-3 | Dialogue as a finite-state machine. Metrics: consistency, dialogue length (turns to goal), number of choices, **error-recovery cost**, connectedness, **reversibility** | Instrument these: turns to answer, turns to recover after an abstention, and whether every state can reach "ask again" in one action |
| L11-4 | Robustness and communication repair; people hyperarticulate when misunderstood | After an abstention, offer concrete repair: narrower wording, choose a case, browse cases. Never just "I don't understand" |
| L11-5 | Code-switching to the partner's level | Plain-language layer for litigants; legal detail one layer down for students and clerks |

### L12 Practical ML in Human–AI Interaction

| ID | Principle | Rule for the chatbot |
|---|---|---|
| L12-1 | ML adds uncertainty and unpredictability, and will be wrong sometimes | Design the failure states (abstain, refuse, busy, error) as carefully as the answer |
| L12-2 | Severe failures need mitigation; blunt blacklists cause "censorship without context" (Zo) | Refusals must be narrow and explained. Track the **false refusal rate**, not only the harm rate |
| L12-3 | Errors have types (false positives, false negatives, disparity) and trade-offs with ethical weight | Measure both: hallucinations that get through, and correct answers wrongly withheld (over-abstention) |
| L12-4 | Model cards report performance by subgroup | An "About this tool" card with error rates by language group (English vs translated) |
| L12-5 | Performance drifts after deployment because users change | The audit log and per-answer reports make drift visible |

### L13 Reality-based interaction

| ID | Principle | Rule for the chatbot |
|---|---|---|
| L13-1 | Fat-finger problem: finger ≈ 45–57 px, thumb ≈ 72 px wide; thumbs dominate on phones | Touch targets ≥ 44 × 44 CSS px; citation chips and per-sentence feedback spaced so a thumb cannot hit the wrong one |
| L13-2 | Mobile breaks the stationary assumption | Litigants use cheap phones on slow networks: single-column layout, no heavy assets, works at 360 px wide |
| L13-3 | "A good tool is an invisible tool" (Weiser) | The interface should disappear behind the judgment: the court's text is the focus, the AI is a pointer |
| L13-4 | Compulsive use and locus of control | No engagement design (see L4-4) |

### L14 Dataset documentation (Data Cards)

| ID | Principle | Rule for the chatbot |
|---|---|---|
| L14-1 | Layered ("telescopic") detail: summary → detail → deep dive | Every answer, citation and case page unfolds in three levels (P7) |
| L14-2 | Stakeholders: producers, reviewers/agents, users/readers | Litigant view, student/clerk view, auditor view of the same answer |
| L14-3 | Documentation is a responsible-AI safeguard, not paperwork; undocumented data passes on harm | An "About this data" card: courts, years, languages, translation method, how cases were chosen, known gaps |

### L15 Responsible AI: harms from automated decision systems (guest slides, J. Stoyanovich)

| ID | Principle | Rule for the chatbot |
|---|---|---|
| L15-1 | For every use case ask: what are the goals, the benefits and to whom, the harms and to whom? | Harm analysis table in the paper: litigant (misreads an outcome), clerk (copies a wrong detail), student (cites a misattributed holding) |
| L15-2 | Mistakes lead to harms; harms can be cumulative | A wrong outcome is the highest-severity error and gets its own metric |
| L15-3 | Bias can be pre-existing, technical or emergent (Friedman & Nissenbaum) | The corpus is mostly Supreme Court and English. Say so (technical/representation bias), and report results by language group |

### L16–L19 Responsible AI in practice

| ID | Principle | Rule for the chatbot |
|---|---|---|
| L16-1 | Real cases: *Mata v. Avianca* (lawyers sanctioned for ChatGPT-invented cases); Air Canada held liable for its chatbot's made-up policy | Fabricated citations are the signature failure. A **0% fabricated-citation rate** is the headline target |
| L16-2 | An LLM optimises plausible text, not true text | Free generation is the wrong default for law. Ground every claim (the brief's preference) |
| L16-3 | Harm enters at data, model, deployment and **interaction** (over/under-reliance, automation bias, no way to contest). "As HCI people, you own the last column" | Our contribution is the interaction column: reliance, contestability, verification cost |
| L17-1 | Fairness definitions conflict (impossibility theorem); choosing one is a value judgement | Not a classification task, but we commit to **equal quality across language groups** as our fairness criterion, and measure it |
| L17-2 | Representational vs allocational harm; LLM quality is uneven across languages | Translated cases are flagged neutrally, never in alarm colours. Results reported for translated vs English sources |
| L18-1 | "An explanation is an interface. Design it for a specific person and a specific decision." Different audiences: developer/auditor (global), affected person (local), regulator (logs, appeals) | Litigant: plain sentence plus source. Student: paragraph and case metadata. Auditor: request ID, guardrail notes |
| L18-2 | Good explanation design: ranked reasons in plain words, only actionable steps, show the data used and let people correct it, a route to a human | Each answer shows its paragraphs (data used), offers "report a problem" (correction) and legal-aid contacts (human route) |
| L18-3 | LLM "reasoning" text is often unfaithful; treat it as a claim, not evidence. Practical transparency: cite sources, show uncertainty, disclose AI, publish cards | Never show model "reasoning". Show sources, check status, the AI label and cards |
| L19-1 | LLM failure modes: hallucination, sycophancy, jailbreaks, prompt injection, bias, privacy leakage | The UI must not echo user pressure ("Are you sure? I think it was allowed") into changed answers. Answers come from the guarded pipeline only |
| L19-2 | Hallucination drivers: plausibility training, rewarded guessing, rare facts, bad retrieval. Remedies: ground in sources with clickable citations; **allow and reward abstention ("I'm not sure" acceptable in the UI)**; verify before answering; measure on your own tasks | Abstention is designed as a normal, useful result. We measure on our own legal questions, not generic benchmarks |
| L19-3 | Direct vs indirect prompt injection; defence in depth (input filter, spotlighting, aligned model, output filter, least privilege, monitoring). Measure **attack success rate and false refusal rate** | Judgments are untrusted content. Both rates are reported for the guarded system |

### L20–L21 Appropriate reliance and governance

| ID | Principle | Rule for the chatbot |
|---|---|---|
| L20-R1 | Aim for **appropriate reliance**, not maximum trust. Four cells: AI right/wrong × human accepts/overrides; over-reliance = automation bias; under-reliance = algorithm aversion | The study measures all four cells, not just satisfaction |
| L20-R2 | Calibrated confidence: if it says 90% it should be right 90% of the time (reliability diagram, ECE). LLM verbalised confidence is overconfident; calibration worsened after RLHF | **Never show a model's self-reported confidence %.** Our only confidence signals come from deterministic checks |
| L20-R3 | Explanations can increase over-reliance (Bansal et al., CHI 2021), unless checking the explanation is easier than solving the task (Vasconcelos et al., 2023) | Citations must make checking cheaper than trusting: hover or tap shows the quote, one click opens the paragraph |
| L20-R4 | Cognitive forcing (decide first, delays) reduces over-reliance but people like it less (Buçinca et al., CSCW 2021) | Verify-first is a **mode** and a study condition, never the default for litigants |
| L20-R5 | Calibrated confidence calibrates trust but does not by itself improve joint accuracy (Zhang, Liao & Bellamy, 2020) | Do not expect status marks alone to fix reliance; pair them with cheap checking |
| L20-R6 | Fluency breeds trust; first-person uncertainty ("I'm not sure") reduces over-reliance; over-hedging lowers trust in correct answers (Kim et al., FAccT 2024) | First-person uncertainty only where it is true ("I could not confirm this sentence"). No hedging on checked sentences |
| L20-R7 | Teaching how the AI fails reduces over-reliance; effects can fade (Chiang & Yin, 2022) | Onboarding shows one real failure example ("Here is how a free-text chatbot invented a case") |
| L20-R8 | "What works makes people engage with the case, not just with the AI's answer. Everything that works has a cost." | Core design pattern. Report the cost honestly (time, satisfaction) |
| L20-R9 | Design patterns: set expectations, show calibrated uncertainty, cite sources, make correction easy, allow contestation, meaningful human oversight (EU AI Act Art. 14) | All six appear in the interface (section 3) |
| L21-1 | Governance: EU AI Act risk tiers; NIST AI RMF; India's MeitY AI Governance Guidelines (Nov 2025) and the DPDP Act 2023; ISO/IEC 42001 | No personal data is collected (DPDP Act). Study data is anonymous |
| L21-2 | Accountability: audits, impact assessments, incident tracking, contestability (route to a human); provider vs deployer responsibility | Every answer is reportable with its request ID. The paper includes a short impact assessment |
| L21-3 | Responsible AI checklist: data, model, explanation, LLM behaviour, guardrails, interaction, documentation | The paper's limitations section walks this checklist |

### L22–L23 Research contributions and writing (plus Newman 2002; Wobbrock 2015)

| ID | Principle | What we do |
|---|---|---|
| L22-1 | Seven contribution types (Wobbrock): empirical, artifact, methodological, theoretical, dataset, survey, opinion | **Artifact:** the grounded, verification-first chat interface. **Empirical:** a human-validated hallucination comparison plus a within-subjects usability and reliance study. (Optional **dataset:** the law-student-validated claim labels) |
| L22-2 | Abstract: describe the work, not the paper; one sentence of motivation; what was done, what was found; specific numbers ("84%", not "many"); under 200 words | Abstract template in the study protocol §9 |
| L22-3 | Introduction 5-point structure: state of the world → the big BUT → therefore we did → key findings → contributions (1–3). Never "absence from the literature" as motivation; never "enables more research" as the main outcome | Our BUT: plain LLMs invent legal citations (*Mata v. Avianca*), and legal-aid users cannot easily check |
| L22-4 | Related work grouped by theme, with differentiation that is not defensive | Themes: legal LLM hallucination; RAG and attribution; reliance and verification interfaces |
| L22-5 | Method replicable by an expert: participants, apparatus, procedure, design and analysis | The study protocol follows this order exactly |
| L22-6 | Results: tell a story with data; interpret every statistic in words | Report rates with CIs and effect sizes, each followed by a plain-language sentence |
| L22-7 | Contribution and benefit statement, 30 words or fewer (Newman, CHI 2002): the contribution type and how it is unique, plus the main benefit | Draft in [study-protocol.md §9](study-protocol.md) |
| L22-8 | Titles: catchy is good, but avoid being cute | Candidate titles in the study protocol §9 |

### L24 Reward hacking and Goodhart's law

| ID | Principle | Rule for the chatbot / study |
|---|---|---|
| L24-1 | "When a measure becomes a target, it stops being a good measure." Agents optimised a grader that checked only the flag, not how it was obtained | **A system that abstains on everything has 0% hallucinations.** Always report hallucination rate *together with* answer coverage, abstention accuracy and false refusals. Never tune guardrails against the hallucination number alone |
| L24-2 | Training on thumbs-up feedback produces sycophancy | Per-sentence feedback is for humans to review, not for automatic tuning (G13 deliberately not done) |

### L25–L27 Algorithmic auditing

| ID | Principle | Rule for the chatbot |
|---|---|---|
| L25-1 | An audit queries a system with controlled inputs, records outputs, and infers behaviour; it can be descriptive or causal | The study's stimulus set is a small **API audit** of baseline vs grounded systems |
| L26-1 | Six external audit methods: code, user survey, scraping, API, sock puppet, crowd-sourced, each with weak spots | We use code (open repo), API (stimulus runs) and user (study) audits. Limitations named per method |
| L26-2 | Audits of welfare algorithms in India (Samagra Vedika): when code is refused, audit outcomes | Our audit log and open code make first- and third-party audits possible |
| L27-1 | First-, second- and third-party audits; "who audits the auditors?" Common audit practice is quantitative; robustness and structural checks are neglected | Our AI-judge scores are a first-party audit. Human (law student) validation is the independent check, with agreement reported |

### L28 Qualitative data analysis

| ID | Principle | Rule for the study |
|---|---|---|
| L28-1 | Transcribe your own data (4–6 h per audio hour); timestamps; no paraphrase; speaker labels; mark [inaudible] | Budget transcription time. Use anonymous labels (P01…) |
| L28-2 | Codes → categories → themes. Emergent (bottom-up) vs a priori (top-down) coding | A priori codes from the HAI guidelines plus emergent codes |
| L28-3 | Thematic analysis: familiarise, code, conceptualise themes, review, define and name, report. **Themes are meaning-based patterns, not topic summaries** | Theme names state a finding ("Checking feels worth it when it is one tap"), not a topic ("Citations") |
| L28-4 | Grounded theory: open, axial, selective coding; constant comparison | Not needed at our scale. State that we use reflexive thematic analysis |
| L28-5 | Content analysis: frequency of categories | Used for open-ended "report a problem" comments |

### L29 Eye tracking

| ID | Principle | Rule for the study |
|---|---|---|
| L29-1 | *Same Scrutiny, More Time* (ASE 2026): labelling code as LLM-generated increased fixation time by up to 60%, with no change in scanning thoroughness (saccade length) | An "AI-generated" label alone does not make people check. Checking must be built into the interaction |
| L29-2 | Eye–mind hypothesis and its limits: covert attention, looking without seeing; long fixations are ambiguous | Our UI-event proxy (time with the source open, citations opened) is a behavioural measure. Pair it with task accuracy and think-aloud. Never read it as proof of careful reading |
| L29-3 | Gaze as input has the Midas-touch problem; consumer trackers are not licensed for research data | No gaze input. Use a research-licensed tracker only, and only with consent |
| L29-4 | The course demo replicated a labelled vs unlabelled condition with n = 1 and discussed confounds (order, difficulty, demand) | Our study counterbalances order and case sets for exactly these confounds |

---

## 2. Synthesis: what the course adds to the existing design philosophy

[ui-ux-directions.md](ui-ux-directions.md) already sets nine principles (P1–P9). The full set of slides adds four more:

- **P10. Report coverage with every hallucination number** `[L24-1, L12-3, L19-3]`. Hallucination rate, abstention accuracy, false refusal rate and answer coverage are always shown together, in the paper and in the "About this tool" card.
- **P11. Thumb-first, low-bandwidth** `[L13-1, L13-2]`. 44 px minimum targets, a single column at 360 px, no heavy assets, readable at 200% zoom.
- **P12. Teach one real failure** `[L20-R7, L4-2]`. Onboarding shows a real example of free-generation failure next to the grounded version, so users learn *why* they should check.
- **P13. Measure the interaction, not only the model** `[L16-3, L11-3, L29-2]`. The interface logs dialogue metrics (turns to answer, recovery cost) and verification behaviour (sources opened, time with the source), without identity, so reliance can be studied.

### Corrections to earlier assumptions (checked against the corpus on `documents/corpus-200`)

1. **Translation method.** The docs assume machine translation. The delivered corpus records `translation_method: "human"` for all 60 translated cases. Interface copy must read `translation_method` from metadata, never hard-code "machine translation".
2. **Languages.** Translated cases come from nine languages (hi 15, pa 15, ml 9, mr 6, te 6, ta 3, gu 3, bn 2, or 1), not only Hindi. The translation notice names the actual language.
3. **Court mix.** 130 of 200 cases are Supreme Court of India. Every statistics view must carry the "this sample only" caption `[L15-3]`.

---

## 3. Design checklist (use in reviews and heuristic evaluation)

Tick each item for every screen. The IDs say why.

**Before use**
- [ ] Says what it can do (≈200 public judgments) and cannot do (no personal advice, nothing outside the corpus) `[L10-G1]`
- [ ] Says how well: "It checks each sentence against the judgment, abstains when unsure, and can still be wrong", plus measured error rates once the study exists `[L10-G2, L20-R9]`
- [ ] Example questions to tap `[L3-3, L11-1]`
- [ ] One real failure example `[P12, L20-R7]`

**Each answer**
- [ ] One claim per line, each with a status mark (icon + words, never colour alone) and citation chips `[L3-1, L3-2]`
- [ ] Checking costs one tap: hover/tap shows the quote, click opens the paragraph in the judgment `[L20-R3]`
- [ ] No streamed raw text, no typing animation, no self-reported confidence % `[L20-R2, L20-R6]`
- [ ] First-person uncertainty only where true `[L20-R6]`
- [ ] Disclaimer visible, persistent, not a click-through modal `[L4-5, L5-2]`
- [ ] Translated source flagged neutrally, with the actual language `[L17-2, §2 correction 2]`
- [ ] Copy/share keeps citations and the disclaimer `[L16-1]`

**When wrong or unsure**
- [ ] Abstention is a calm, useful state with repair options `[L11-4, L19-2]`
- [ ] Legal-advice refusal gives the legal-aid route kindly `[L18-2, L21-2]`
- [ ] Per-sentence feedback and "report a problem" with categories and request ID `[L10-G15, L21-2]`
- [ ] Edit-and-resend in one action `[L10-G9, L11-3]`

**Over time**
- [ ] Recent chats remembered `[L10-G12]`
- [ ] No personalisation of answers; no engagement mechanics `[L10-G13, L4-4, L24-2]`
- [ ] "What's new" when the model, prompt or corpus changes `[L10-G18]`
- [ ] Global controls: text size, verify-first mode, default view `[L10-G17]`

**Everywhere**
- [ ] Touch targets ≥ 44 px; works at 360 px; keyboard reachable; visible focus `[L13-1, L13-2]`
- [ ] Plain language; polite, non-judgmental tone `[L10-G5]`
- [ ] Neutral wording for parties and categories `[L10-G6, L17-2]`

---

## 4. Evaluation toolkit mapped to the brief's deliverables

| Brief deliverable | Course method | Our instrument | Where |
|---|---|---|---|
| Measured hallucination rate vs an unconstrained baseline | Controlled experiment `[L7-4]`, API audit `[L25-1]`, independent validation `[L27-1]` | **Study 1:** law students validate each claim of blinded answers from the baseline LLM, RAG without guardrails, and guarded RAG, against the source paragraphs; AI judges score the same claims; agreement reported | `ui/` annotation mode; `study/analysis` |
| Positive usability feedback from law students or legal-aid volunteers | Think-aloud `[L7-3]`, SUS and interviews, thematic analysis `[L28-3]` | **Study 2:** task-based within-subjects sessions (free-text baseline vs grounded interface), SUS per condition, think-aloud, short interview | `ui/` study mode |
| RAG grounded in the source preferred over free generation | Appropriate-reliance measures `[L20-R1]` | Study 2's reliance metrics: wrong answers accepted, correct answers rejected, task accuracy, sources opened | `ui/` event log; `study/analysis` |
| Heuristic quality before users | Heuristic evaluation `[L7-2]`, cognitive walkthrough | 3–5 evaluators, Nielsen 10 + HAI 18; three walkthrough tasks | [study-protocol.md §3](study-protocol.md) |

---

## 5. Quick reference: phrases to use and avoid in the interface

| Use | Avoid | Why |
|---|---|---|
| "Checked against the judgment" | "Verified", "100% accurate", "Confident" | Says what was checked, not a promise `[L20-R2]` |
| "I could not confirm this sentence" | "I think…", "Probably…" on checked lines | First-person uncertainty only where true `[L20-R6]` |
| "I could not find this in the indexed judgments." | "No results", "Error" | Abstention is a normal result `[L19-2]` |
| "I can't advise on your own case. Free legal help: …" | "Request denied" | Kind, with a human route `[L18-2]` |
| "AI-generated. Not legal advice. Check the cited source." | Hiding or shortening the disclaimer | Required by the brief and R27 |
| "Translated from Punjabi (human translation)" | "⚠ Unreliable translation" | Neutral, factual `[L17-2]` |
| "Counts describe this sample of indexed judgments only." | "Courts usually…" | Sample caveat `[L15-3]` |
| "Legal research assistant" | "Your AI lawyer", a named avatar | No anthropomorphism |
