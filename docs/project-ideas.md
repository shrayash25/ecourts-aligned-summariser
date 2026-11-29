Here are some ideas. Most are built on one shared core, and each adds a different angle.

## The shared core (all ideas use this)

- **Data:** public judgments only. You can get them from the Supreme Court and High Court websites, Indian Kanoon, or the eCourts judgments portal. There are also ready-made datasets: **MILDSum** (English judgments with English and Hindi summaries), **IN-Abs / IN-Ext** (Indian judgments with reference summaries), and **ILDC** (judgments with known outcomes).
- **Baseline:** give the LLM the full judgment and ask it to "summarise this". This is the unconstrained baseline you must beat.
- **Your system:** split the judgment into numbered paragraphs, retrieve the paragraphs that matter, and generate the summary only from them. Every sentence must point to its source paragraph.

## Ideas

**1. "Every sentence has a receipt": a claim-linked summary**
- The summary has fixed sections: Facts, Issues, Arguments, Holding, Outcome, Citations.
- Each sentence links to the paragraph it came from. Click a sentence and the source text is highlighted.
- A second check (an NLI model or an LLM judge) tests each sentence against its source. Sentences that fail are flagged or removed.
- **Why it is strong:** it is easy to demo, and it directly answers the main risk.

**2. Citation firewall**
- Use regex to pull every citation out of the source before the LLM runs. This covers formats like AIR, SCC, "Section 302 IPC", and "Article 21".
- The LLM can only refer to citations by ID from that list (for example `[C3]`). Your code then puts the real text back in.
- With this design, a citation the source does not contain cannot appear. That is a clear, measurable win over the baseline.
- Do the same for the **outcome**: a separate step classifies it (allowed, dismissed, partly allowed, remanded) and checks it against the operative part at the end of the judgment.

**3. Multilingual output for litigants**
- Make and verify the summary in English first. Then translate it into Hindi or another regional language. Citations and party names stay untranslated.
- Add a back-translation check to catch meaning drift.
- Test the cases where the source itself mixes English with a regional language.

**4. Different views for different users**
- **Litigant:** plain language, "what happened in my case", and a strong "not legal advice" notice.
- **Clerk:** parties, dates, orders, and next steps.
- **Lawyer or judge:** the legal reasoning, the precedents relied on, and the statutes applied.
- **HCI study:** does each group do its task better with its own view than with a generic summary?

**5. Trust and over-reliance study (the strongest HCI angle)**
- Show "verified" and "unverified" badges, show confidence, and let the system say "could not find this in the document" when it is not sure.
- **Experiment:** put known errors into some summaries and see whether law students catch them, with and without the badges. This measures whether the UI makes people check, or makes them trust blindly.

**6. Reviewer tool (this gives you your hallucination rate)**
- A simple interface where law students mark each claim as correct, or as one of these errors: fabricated citation, wrong outcome, wrong party, misattributed argument, unsupported claim, or important omission.
- You need this anyway to meet the "validated by someone with legal training" goal. Make it a real part of the project.

**7. Case timeline from daily orders (a less common niche)**
- Summarise the many short daily orders in one case into a timeline for clerks. These are shorter and more structured, so it is easier to get good accuracy.

## How to evaluate (meets the brief's criteria)

- Use 30–50 judgments, with 2–3 law student annotators per summary.
- Report the error rate per summary and per claim, broken down by error type, for baseline vs. your system.
- Report inter-annotator agreement (Cohen's kappa) so the numbers are credible.
- **Usability:**
  - Task test: answer 5 questions about a case using the summary vs. the full judgment, and record time and accuracy.
  - SUS questionnaire.
  - Short interviews.

## My recommendation

Build **1 + 2 + 6** as the core. They give you the measured drop in hallucination that the brief asks for. Add **5** as the HCI contribution, because the planted-error study is the most interesting result. Add **3** only if you have time.

## Questions before we go further

1. Is this course graded on the HCI side (user studies, interface design) or the NLP side (accuracy of the model)?
2. How many people are on the team, and how many weeks do you have?
3. Can you get law students or legal-aid volunteers as annotators and test users? About how many?
4. Which regional language or languages do you want to cover, if any?
5. Do you have an LLM API budget? I will not make any paid calls without your approval.
