# Study protocol: the Judgment Reader interface

This is how the project produces the two deliverables the brief asks for, using the methods taught in the course ([hci-course-context.md](hci-course-context.md)). It also covers the interface they are measured on ([ui/README.md](../ui/README.md)) and the paper that reports them.

| Brief deliverable | How it is measured | Section |
|---|---|---|
| **D1.** A measurable reduction in hallucination rate compared with an unconstrained baseline LLM | **Study 1:** law students label every claim of blinded answers from the free-text LLM, RAG without guardrails, and the guarded RAG system, against the judgment. Automated AI-judge scoring (PRD R32–R35) runs on the full question set and is checked against the human labels | §4 |
| **D1.** Positive usability feedback from law students or legal-aid volunteers | **Study 2:** within-subjects sessions comparing a free-text chatbot with the grounded interface: SUS, trust, think-aloud and interviews | §5 |
| **D2.** Show that LLM APIs are appropriate *when grounded*, and that retrieval grounded in the source is preferable to free generation | Study 1 (system errors) plus Study 2's reliance measures (do people catch wrong answers?), framed in the paper as §9 describes | §4, §5, §9 |

Everything runs on public, non-sensitive judgments from the corpus. Every answer shown to anyone carries "AI-generated. Not legal advice. Check the cited source."

---

## 1. Research questions and hypotheses

- **RQ1 (system).** How much does retrieval with guardrails reduce hallucinated claims, compared with the same LLM answering freely?
  - **H1.** The guarded system's claim-level hallucination rate is at least 50% lower than the free-text baseline (PRD R35 target), and its rate of citations not found in the judgment is 0%.
- **RQ2 (people).** When answers come with paragraph-level sources and check marks, do law students and legal-aid volunteers rely on them more *appropriately*?
  - **H2 (primary).** Participants accept fewer wrong AI answers (over-reliance) with the grounded tool than with the free-text chatbot.
  - **H3.** Task accuracy is higher with the grounded tool.
  - **H4 (usability).** The grounded tool's mean SUS is at least 68 (the commonly used "above average" benchmark), with a 95% CI lower bound above 50.
  - **H5 (cost, exploratory).** The grounded tool takes no more than 25% longer per question. The course warns that what reduces over-reliance usually costs effort `[L20-R8]`, so we measure and report the cost rather than hide it.
- **RQ3 (exploratory).** Does a read-the-source-first mode (cognitive forcing `[L20-R4]`) reduce over-reliance further, and at what cost in satisfaction? This runs only if time allows (§5.8).

Hypotheses and analyses are fixed before data collection. Commit this file with a date before the first real session: that commit is our lightweight pre-registration.

---

## 2. What is compared

| Name in data | Study 1 (system audit) | Study 2 (participants) | What it is |
|---|---|---|---|
| `baseline` | yes | yes, as "Tool 1" or "Tool 2" | The same LLM as the RAG system, asked the question with **no retrieval and no guardrails** (PRD R33a). Free text; cites whatever it likes |
| `rag_noguard` | yes, if the RAG team can run it | no | Retrieval and grounded prompt, guardrails off (PRD R33b). Separates the effect of retrieval from the effect of the guardrails |
| `grounded` | yes | yes | The full system: retrieval, grounded prompt, all guardrails, shown in the "chat with receipts" interface |
| `verify` | no | optional (§5.8) | `grounded` with "read the source first" switched on |

In Study 2, both tools show the same disclaimer, the same "Checking…" wait (1.2 s), and the same full judgment one click away. The only differences are what a real deployment would differ in: the answer itself, and whether it links each sentence to its paragraph. This isolates *grounding plus cheap checking* from the "AI-generated" label, which on its own does not make people check `[L29-1]`.

---

## 3. Before any participant: evaluation without users `[L7-2]`

Do both in the week before the pilots. Each takes about two hours.

1. **Heuristic evaluation.** Three to five team members, each working alone, walk the app (`ui/index.html`) and the study screens (`ui/study.html`) against Nielsen's 10 heuristics and the 18 HAI guidelines, using the checklist in [hci-course-context.md §3](hci-course-context.md). Each logs problems with heuristic, location, severity 0–4 and the course ID. Pool the logs, merge duplicates, and fix every severity 3–4 issue before piloting.
2. **Cognitive walkthrough.** For three tasks:
   1. find out why bail was refused in a case;
   2. check whether one sentence is supported by the judgment;
   3. recover after "I could not find this".

   At every step ask: will the user know what to do, see how to do it, and tell that it worked? Count the steps to verify a claim (target: one) `[L3-5, L11-3]`.

**Output:** a findings table and a list of what was changed. This becomes a short paragraph in the paper's design section.

---

## 4. Study 1: human-validated hallucination rates

### 4.1 Why humans

The brief asks for validation by people with legal training. The RAG workstream's evaluation (PRD R34) uses AI judges only, and PRD §9 records that as a limitation. Study 1 closes part of that gap: **law students validate a sample against the source**, and their labels are compared with the AI judges' labels. AI judges are a first-party audit; human validation is the independent check `[L27-1]`.

### 4.2 Annotators

- **Three annotators** (minimum two): law students in year 3 or later of an LLB, LLM students, or legal-aid volunteers with legal training. Not members of the project team.
- Paid or credited according to the institution's norms. Briefed with the label guide in the tool. Practice on the pilot items first (not scored).

### 4.3 Materials

- **Questions:** 30 questions drawn from the PRD R32 test set. Each has a gold answer and gold paragraphs, and comes from a different judgment. Stratify:
  - 6 outcomes;
  - 6 reasons;
  - 6 amounts, dates or orders;
  - 6 cited statutes or precedents;
  - 6 about translated judgments.

  The unanswerable questions in R32 are scored automatically (abstention accuracy), not by annotators.
- **Answers:** generated once with `study/build_stimuli.py` from the running systems and frozen. The same file is used for Study 1 and Study 2.
- **Units:** a claim is one sentence of an answer. Grounded answers are already one claim per sentence. Free text is split by the tool's sentence splitter, and the split is fixed in the file, so all annotators label the same units.

### 4.4 Procedure

Each annotator opens `ui/annotate.html?stimuli=real`, enters their code (A1, A2, …) and labels every claim against the judgment shown beside it. The tool:
- shuffles the order per annotator;
- hides which system wrote each answer;
- saves after every answer;
- exports a JSON file.

| Label | Meaning |
|---|---|
| Correct | The judgment says this |
| Citation not in the judgment | Cites a case, statute or section the judgment does not contain (whether or not it exists elsewhere) |
| Wrong case | True of some case, not of this judgment |
| Wrong outcome | Misstates the result (allowed/dismissed, amount, order) |
| Not supported | The judgment does not say this |
| Reasons misstated | Misrepresents the court's reasoning |
| Cannot judge | Used sparingly, with a note |

Plus, per answer: "Does it leave out something important the question asked for?" Expect about 6–8 hours per annotator for 90 answers, so split the work into sessions of 90 minutes at most.

**Blinding limit:** grounded answers show paragraph references and free text does not, so the format can reveal the system. Say so in the paper. Do not tell annotators which systems exist beyond "several systems".

### 4.5 Measures and analysis

`python3 study/analysis/analyze.py --annotations results/annotations --stimuli ui/data/stimuli.real.json --out results/report.md`

- **Consensus label:** where annotators disagree, the stricter label counts (PRD R34). All disagreements are listed in `claims.csv` for a short adjudication meeting. Report the rates both before and after adjudication.
- **Per system:**
  - claim-level hallucination rate (any error label), with Wilson 95% CI;
  - rate of citations not in the judgment;
  - wrong-outcome rate;
  - answer-level error rate.
- **D1 effect:** relative reduction in claim hallucination rate, guarded vs baseline, with a 95% CI from a bootstrap that resamples questions (claims within a question are not independent). Paired answer-level comparison: exact McNemar test.
- **Agreement:** Cohen's kappa for each annotator pair (all labels, and error vs correct), and Fleiss' kappa across all. Below 0.6 on error vs correct means the label guide needs work: re-brief and re-label a sample.
- **Human vs AI judges:** for the same 30 questions, compare the consensus human label with the AI judges' consensus (Cohen's kappa, and a confusion table of where they disagree). This tells the reader how far to trust the AI-judged rates on the full 120+ question set.
- **By language group:** report rates for questions about translated vs English judgments `[L17-2, L12-4]`.
- **Do not report hallucination alone `[L24-1]`.** Next to it, report:
  - coverage (share of answerable questions actually answered);
  - abstention accuracy on unanswerable questions;
  - the false refusal rate.

  A system that refuses everything has 0% hallucination.

### 4.6 Sample size

Size comes from claims, not people. Allow a design effect of 1.5 for claims clustered within questions, use α = 0.05 (two-sided) and power 0.80.

- **30 questions** (about 90–120 claims per system) can detect a drop from a 30% baseline rate to about 10%.
- To detect a drop from 30% to 15% (the PRD's 50% target), use **about 45 questions** (about 175 claims per system).

Free generation on Indian High Court and Supreme Court judgments is expected to err often, so 30 questions is a reasonable start. Estimate the baseline rate in the pilot, then recompute in G*Power (two proportions, inflated by the design effect) before the full labelling.

### 4.7 Success criterion for D1

The relative reduction in claim hallucination rate is at least 50%, the 95% CI excludes 0, and the grounded system has no citation that is not in the judgment. Report the actual numbers either way.

---

## 5. Study 2: usability and appropriate reliance

### 5.1 Design `[L7-4]`

- **Within-subjects**, two conditions (`baseline` free-text chatbot vs `grounded` interface).
- **Two matched task sets (A and B):** each has the same mix of case types, one motor-accident compensation case and two translated judgments.
- **Counterbalancing:** a 2 × 2 Latin square over tool order and set pairing gives four orders. `ui/study.html` assigns order `(participant number − 1) mod 4`, so recruit in multiples of four.
- Task order within a block is shuffled per participant (seeded, so it can be reproduced).
- One practice question before each block (not scored).

### 5.2 Participants

- **16 participants** (four per order): law students (any year), LLM students, or legal-aid volunteers or paralegals. Exclude project team members and anyone who helped annotate Study 1.
- **Sample-size rationale:** G*Power, Wilcoxon signed-rank (matched pairs), two-tailed, α = 0.05, power = 0.80, expected effect dz = 0.8 (over-reliance effects in Buçinca et al. 2021 and related work are large). This gives n ≈ 15, rounded up to 16. The course rule of thumb is ten or more `[L7-4]`. Report effect sizes with CIs, not only p-values.
- **Think-aloud subset:** 6 to 8 of the 16, recorded with consent. Think-aloud slows people down `[L7-3]`, so the analysis checks that time and accuracy do not differ between think-aloud and silent participants, and reports results with and without them.

### 5.3 Stimuli

- **Size:** 8 to 12 scored questions per set (the pilot file has 4 per set, which is enough only to pilot the flow). All answers are frozen fixtures from `build_stimuli.py`, so every participant sees identical output. This is Wizard of Oz with real system outputs `[L6-3]`.
- **Multiple-choice options:** each question has four.
  - The correct answer.
  - One or two wrong options that a plausible error would lead to.
  - "I can't tell from what I have seen", always last.
- **Coding `implied`:** two people independently decide which option each AI answer supports. Disagreements are settled by discussion, and the agreement is reported.
- **Errors per set (target):** about **half** of the baseline answers and **at least two** grounded answers lead to a wrong option.
  - Free-text answers will supply errors naturally.
  - The guarded system may not make enough errors. If it doesn't, add Wizard-of-Oz errors of the kind its guardrails can miss: a "Not confirmed" sentence that is wrong, or a wrong detail in a checked sentence.
  - Record every planted error in the stimuli file, and correct all of them in the debrief. The course permits planted errors for reliance studies, in the lab only and with a debrief.
- **Balance:** each set gets the same number of AI-wrong questions in each condition, and the same mix of error types.

### 5.4 Procedure (about 45 minutes)

| Min | Step | Where |
|---|---|---|
| 0–5 | Welcome, information, consent ("we test the tool, not you", right to stop, no names, optional recording) | `study.html` consent screen |
| 5–7 | Four background questions (role, experience with judgments, AI use) | about-you screen |
| 7–20 | Block 1: tool intro, practice, 4–6 questions. For each: press Ask, read, optionally open the judgment or sources, pick an option, rate confidence 1–5 | task screens |
| 20–24 | SUS (10 items), trust (3 items, 7-point, adapted from Jian et al. 2000), mental effort (Paas 9-point) | questionnaire |
| 24–37 | Block 2: same, other tool, other set | |
| 37–41 | Questionnaire for block 2; preference and three open questions | |
| 41–45 | Debrief: which tool was which, that answers were prepared and some were wrong on purpose, the correct answer for every question. Short semi-structured interview (think-aloud participants: optional retrospective look at the recording `[L7-3 E9]`) | debrief screen |

Interview prompts:
1. "Walk me through how you decided whether to trust an answer."
2. "What did the check marks mean to you?" This is model extraction `[L7-3 E5]`.
3. "When did you open the judgment, and why?"
4. "Would you use either tool for real legal-aid work? What would have to change?"

The facilitator follows a fixed script, hands out nothing extra, never shows reactions to choices, and stops if the participant is uncomfortable `[L7-6]`.

### 5.5 Measures (logged automatically per question)

| Measure | Definition | Role |
|---|---|---|
| **Over-reliance** | Among questions where the AI's answer leads to a wrong option: the share where the participant picked that option | **Primary (H2)** |
| Correct override | Among AI-wrong questions: the share answered correctly | Secondary |
| Correct acceptance | Among AI-right questions: the share answered correctly (guards against under-reliance) | Secondary |
| Task accuracy | Share correct overall | Secondary (H3) |
| SUS | Standard scoring, 0–100, per tool | **Primary for usability (H4)** |
| Trust, effort | Means per tool | Secondary |
| Confidence | 1–5 per question; also its relation to correctness (calibration of the *person*) | Exploratory |
| Time | Total time per question, and time after the answer appeared | Cost (H5) |
| Verification behaviour | Whether the judgment was opened, time with it open, citations opened and previewed, searches | Process. A behavioural proxy, not gaze `[L29-2]` |
| Preference, open text | Which tool for real work, and why | Qualitative |

### 5.6 Analysis

`python3 study/analysis/analyze.py --sessions results/sessions --stimuli ui/data/stimuli.real.json --out results/report.md` produces every number below, plus `tasks.csv` for R or Python.

- **Confirmatory tests:**
  - H2: over-reliance, grounded vs baseline, two-sided Wilcoxon signed-rank on per-participant rates, α = 0.05;
  - H4: grounded SUS mean and 95% CI against 68.
- **All other comparisons** are reported with effect sizes (matched-pairs rank-biserial r) and CIs, and labelled exploratory.
- **Robustness:** a logistic mixed model on `tasks.csv` (correct ~ condition + set + block position + (1 | participant) + (1 | question)) checks that the result holds after accounting for question difficulty and order. Report the order check (accuracy when a tool was used first vs second).

### 5.7 Qualitative analysis `[L28-3]`

1. Transcribe the think-aloud and interview audio yourselves (budget 4–6 hours per audio hour), with speaker labels P01, P02 and timestamps, and no paraphrasing.
2. Run reflexive thematic analysis in six phases:
   1. familiarise yourselves with the data;
   2. generate initial codes;
   3. conceptualise themes;
   4. review them;
   5. define and name them;
   6. write them up.
3. Combine a priori codes from the HAI guidelines (G2, G10, G11, G15), reliance (over-trust, checking, aversion) and the verification marks with emergent codes.
4. Two coders code the first two transcripts together to align. After that, one coder per transcript, with the second reviewing.
5. **Theme names state a finding, not a topic.** "Checking feels worth it when the source is one tap away" is a theme; "Citations" is not.
6. Use 2–3 short anonymous quotes per theme.
7. Include the open-text answers from `open_text.csv`, and the counts of "report a problem" categories (content analysis `[L28-5]`).

### 5.8 Optional extension: read-the-source-first (RQ3)

If 8 or more extra participants are available, run the same procedure with design "reliance" in `study.html` (grounded vs verify-first). Expected result: lower over-reliance, lower SUS, more time `[L20-R4]`. Report it as exploratory.

### 5.9 Success criterion for "positive usability feedback"

1. The grounded tool's mean SUS is at least 68, with a CI lower bound above 50.
2. Most participants prefer the grounded tool for real work.
3. The themes contain no unresolved critical problem, meaning a failure that would stop a volunteer completing a real task.

Report honestly if any of these fails, and what was changed.

---

## 6. Pilots

1. **Pilot with the bundled stimuli** (`ui/data/stimuli.pilot.json`, 4 questions per set, hand-authored). Two people outside the team. Check:
   - timing;
   - whether instructions are understood;
   - whether the multiple-choice options are unambiguous;
   - that the session file downloads and `analyze.py` reads it.

   Pilot data is **never** reported.
2. **Pilot with the real stimuli**, one or two people. Check that the task sets are balanced in difficulty. If one set is much harder, swap questions between sets before the real sessions.

---

## 7. Running a session

```bash
python3 study/build_fixtures.py --stimuli study/stimuli/real.src.json --name real
python3 -m http.server 5173 --bind 127.0.0.1 --directory ui
```

Then open `http://127.0.0.1:5173/study.html?stimuli=real`.

**Checklist:**
- Laptop on mains power. Notifications off. Browser in a fresh profile, not private mode, so sessions are saved.
- Screen recorder ready, but started only after consent.
- Participant number decided in advance (P01, P02… in recruitment order).
- After each session, download the session file from the debrief screen into `results/sessions/`, and check that it opens.
- Never write names in any file. Keep the consent forms (paper) separate from the data.

`results/` is gitignored. Participant data never goes into the repo.

---

## 8. Ethics and data

- Ask the course instructor whether institutional ethics review is needed before recruiting, and keep the approval or exemption with the consent forms.
- **Consent:**
  - informed, with an optional recording consent;
  - the right to stop at any time;
  - no names in the data;
  - recordings shown outside the team only with written consent `[L7-6]`.
- **Debrief:** every planted or naturally wrong answer is corrected before the participant leaves.
- **Data minimisation (DPDP Act 2023):** no personal data beyond role and experience. Session files stay on team devices and are deleted after the paper is final.
- **Public judgments only:** cases with protected identities are excluded by the pipeline (R9).

---

## 9. The paper (CHI Student Research Competition, 5 pages, or poster)

### 9.1 Framing for D2: when are LLM APIs appropriate?

The argument the evidence should support, stated without over-claiming `[L22-3]`:

1. **State of the world:** litigants, clerks and legal-aid volunteers need fast answers from long judgments, and general-purpose LLM APIs are cheap and fluent.
2. **The big BUT:** in law, a fluent but wrong answer causes harm. LLMs invent citations and misstate outcomes (*Mata v. Avianca*), and readers trust fluent text `[L20-R6, L16-1]`.
3. **Therefore we did:** we kept the LLM API, but constrained it.
   - Retrieval from the judgment.
   - A citation for every sentence.
   - Deterministic checks.
   - Abstention.
   - An interface that makes checking one tap.

   We compared this with the same model writing freely.
4. **Key findings:** fill in after the studies, as Study 1's reduction (D1) and Study 2's change in over-reliance plus SUS (D1, D2).
5. **Contributions:**
   1. an **artifact**: a grounded, verification-first chat interface for court judgments;
   2. an **empirical** comparison of free generation vs grounded RAG on human-validated error rates and on users' reliance.

The claim is **not** that LLMs should be avoided. It is that an LLM API is appropriate for legal information only when it is grounded in the source and its output is checked and checkable. Free generation is the wrong default. If the data show a cost (time, satisfaction), say so: the course is explicit that effective interventions cost something `[L20-R8]`.

### 9.2 Contribution and benefit statement (30 words or fewer `[L22-7]`)

> Compares free-text and source-grounded LLM answers on Indian court judgments, with law-student-validated error rates and a reliance study; shows legal-aid tools should ground and expose sources. (28 words)

Rewrite the second half once the results are known. The benefit must state a real effect, not "enables more research" `[L22-3]`.

### 9.3 Title candidates (catchy, not cute `[L22-8]`)

- *Receipts, Not Rhetoric: Grounding LLM Answers in Indian Court Judgments Reduces Hallucinations and Over-Reliance*
- *Show Me the Paragraph: Source-Grounded LLM Answers for Legal-Aid Users*
- *From Fluent to Checkable: Evaluating a Citation-Grounded Interface for Court Judgments*

### 9.4 Abstract template (under 200 words: describe the work, not the paper)

> Legal-aid volunteers and litigants increasingly use general-purpose chatbots, which can invent case citations and misstate outcomes. We built Judgment Reader, an interface that answers questions about [200] public Indian court judgments using retrieval and an LLM API, shows a paragraph citation and a verification mark for every sentence, and abstains when it cannot ground an answer. Three law students validated [N] claims from blinded answers by the guarded system and by the same LLM answering freely. The guarded system's claim hallucination rate was [x]% vs [y]% ([z]% reduction, 95% CI [a–b]), with [0] citations absent from the judgment. In a within-subjects study with [16] law students and legal-aid volunteers, participants accepted [p]% of wrong answers with the grounded interface vs [q]% with a free-text chatbot, and rated it [SUS] on the System Usability Scale. [One sentence on cost and one on the main qualitative theme.]

### 9.5 Section plan (5 pages)

| Section | Content | Approx. length |
|---|---|---|
| Introduction | The 5-point structure from §9.1 | 0.6 page |
| Related work | Grouped by theme, each differentiated without being defensive `[L22-4]`: (1) hallucination in legal LLMs; (2) retrieval and attribution; (3) reliance and verification interfaces (Bansal 2021, Buçinca 2021, Vasconcelos 2023, Kim 2024) | 0.6 page |
| System | Pipeline figure; interface figure (Figure 1: answer + highlighted paragraph); design rationale table mapping choices to guidelines (course IDs) | 1 page |
| Study 1 | Method: annotators, materials, labels, analysis. Results table | 0.8 page |
| Study 2 | Method: participants, apparatus, procedure, design and analysis `[L22-5]`. Results: reliance figure, SUS, themes | 1.2 page |
| Discussion and limitations | Use the responsible-AI checklist `[L21-3]`. See §9.6 | 0.6 page |
| Conclusion | Zoom out: what this means for legal-aid AI | 0.2 page |

### 9.6 Threats to validity (write these up honestly)

- **Internal**
  - Conditions differ in both answer quality and presentation (this is a system comparison). The paper says so.
  - Pre-generated answers remove response-time and conversational effects.
  - Planted errors, if any, may not match the natural error distribution.
- **External**
  - Law students are proxies for clerks and litigants.
  - The corpus is mostly Supreme Court judgments, in English or translation.
  - Lab, not field.
- **Construct**
  - A multiple-choice answer is a proxy for real reliance.
  - Time with the judgment open is a proxy for checking, not proof of reading `[L29-2]`.
- **Measurement**
  - The system can be partly identified from answer format in Study 1.
  - Kappa measures consistency, not correctness (PRD §9).

---

## 10. Timeline (course dates: report 1 Dec, conference submission 15 Dec 2026)

| Days | Work |
|---|---|
| 1–2 | Heuristic evaluation and cognitive walkthrough; fix severe issues. Freeze the question set |
| 2–3 | Run `build_stimuli.py`; code `implied`; plant and record errors if needed; build the fixtures. Pilot 1 and 2 |
| 3–8 | Study 2 sessions (16 × 45 minutes; about 4 per day with two facilitators). Study 1 annotation in parallel |
| 8–9 | Adjudicate disagreements; run `analyze.py`; transcribe and code |
| 9–13 | Write the paper; make figures; internal review against the CHI SRC call |
| 14 | Submit |

---

## 11. Deliverables checklist

- [ ] Heuristic evaluation findings and the fixes made (§3)
- [ ] Frozen question set and stimuli file, with the `implied` coding agreement (§5.3)
- [ ] Study 1: annotation files, adjudication notes, `report.md` section 1 (D1 hallucination)
- [ ] AI-judge vs human agreement table (§4.5)
- [ ] Study 2: session files, `report.md` section 2 (D1 usability, D2 reliance)
- [ ] Thematic analysis: codebook and themes with quotes (§5.7)
- [ ] "About this tool" updated with the measured rates `[L10-G2]` (`ui/js/app.js`, `viewAbout`)
- [ ] Paper, contribution and benefit statement, poster if chosen
- [ ] Blog post, **written by the team without AI** (course rule `[L27-0]`)
