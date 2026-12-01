# Design decision log: Judgment Reader (UI/UX prototype and study)

**What this is:** raw material for the team. It records each decision made so far: the options weighed, their pros and cons, what we chose and why, with the course concept behind it (IDs such as `[L20-R3]` refer to [hci-course-context.md](hci-course-context.md)).

**What this is not:** blog text. The course requires the blog post to be **100% human-written** `[L27-0]`. Use these notes to remember the facts and the reasoning, then write the post in your own words. Do not paste from here.

---

## Part 1. How we worked

### D1. Turning the course into something a designer can use

| Option | Pros | Cons |
|---|---|---|
| Read the slides and design from memory | Fast | Decisions can't be traced; easy to cite the course loosely |
| Summarise each lecture | Complete | A summary doesn't tell you what to do on a screen |
| **A context file: each lecture → rule for this chatbot, with an ID** | Every design choice can point to a course concept; doubles as a heuristic-evaluation checklist and the paper's design-rationale table | Takes time; risk of over-claiming that a lecture "requires" something |

- **Chosen:** the context file. 20 PDFs were read in full (one turned out to be unrelated chemical-engineering notes and was excluded).
- **Why:** "useful knowledge is revisable, actionable and justifiable" `[L2-3]`. IDs make each choice justifiable and open to challenge.
- **Side effect:** checking the docs against the real corpus found three wrong assumptions, which we corrected: the translations are recorded as *human*, not machine; they come from nine languages, not only Hindi; and 130 of 200 cases are Supreme Court judgments.

### D2. Design philosophy in one line

"The judgment is the product; the AI is a guide to it." Every choice tries to move attention from the AI's words to the court's words, at the lowest possible effort.
- **Course roots:** gulf of evaluation `[L11-2]`; appropriate reliance, not maximum trust `[L20-R1]`; "what works makes people engage with the case, not just the AI's answer" `[L20-R8]`.
- **Rejected alternative:** "make the AI answer as helpful and trusted as possible". Fluent, trusted text is exactly what led to *Mata v. Avianca* `[L16-1]`.

### D3. Fidelity and prototyping path

| Option | Pros | Cons |
|---|---|---|
| Paper / Post-it prototypes | Cheapest; invites criticism `[L6-1]` | Hard to test reliance or timing |
| Figma mock-ups | Looks real | Polished mock-ups suppress criticism `[L6-2]`; no real data |
| **Coded prototype on Wizard-of-Oz fixtures, with a switch to the live API** | Real judgments, real interaction, identical output for every participant `[L6-3]`; works offline in a lab | More effort; looks "finished", which can mute feedback |

- **Chosen:** coded prototype with fixtures plus live mode. The protocol still asks for paper sketches and a heuristic evaluation first, and tells think-aloud participants the design is unfinished.
- **Why:** the study needs controlled, repeatable answers (same answer for everyone), which Wizard of Oz gives; the live mode shows it really runs on the RAG backend.

### D4. Technology

| Option | Pros | Cons |
|---|---|---|
| React + Vite | Familiar; component ecosystem | Build step, node_modules, version drift; heavier for slow phones |
| A UI kit (Material, Bootstrap) | Fast, consistent | Generic look; kit defaults fight our specific rules (status marks, serif/sans split) |
| **Plain HTML, CSS and JavaScript modules, no build, no dependencies** | Runs from any static server, offline, in a lab; tiny; any team member can read it | More hand-written code; no framework conveniences |

- **Chosen:** plain modules: `api.js` (live and demo share one interface), `answer.js` (answer rendering and the source pane, shared by app and study), `app.js`, `study.js`, `annotate.js`.
- **Why:** low-bandwidth users `[L13-2]`, lab robustness, and the study and annotation tools reuse the exact same answer renderer, so participants see what real users would see.

---

## Part 2. The interface

### D5. Which overall design direction

Four directions were sketched in `ui-ux-directions.md`:

| Direction | Pros | Cons |
|---|---|---|
| A. Reading room (judgment always on screen, AI in a side panel) | Checking is a glance; judgment is the frame | Dense on phones; awkward for questions across many cases |
| B. Chat with receipts (chat, every sentence carries its source) | Everyone knows chat (low gulf of execution); works on phones | Chat is the format that most invites over-reliance |
| C. Verify first (read evidence before seeing the AI's conclusion) | Strongest evidence for reducing over-reliance (Buçinca 2021) | Slower and liked less `[L20-R4]` |
| D. Case explorer + statistics | Recognition over recall `[L3-3]`; sets honest expectations | Not a way to get answers on its own |

- **Chosen:** B as the entry point, opening into A (the judgment slides in beside the answer), D as "Browse cases", C as an optional setting ("Read the source first") and a study condition.
- **Why:** B fits litigants and first-time users; A's strength (checking is a glance) is kept by opening the judgment beside the answer; C's cost makes it wrong as a default for anxious litigants but useful for research and students.
- **Mitigating B's risk:** one claim per line, a status mark on every line, no typing animation, no streaming.

### D6. Shape of an answer: paragraph vs one claim per line

| Option | Pros | Cons |
|---|---|---|
| Normal prose paragraph with a "Sources" list at the bottom | Reads naturally | Can't tell which claim comes from which source; fluent prose is over-trusted `[L20-R6]` |
| **One sentence per line, each with its own status mark and paragraph chip** | Each claim is checkable on its own; matches the backend's per-sentence checks; working memory friendly `[L3-2]` | Reads a bit choppy |

- **Chosen:** one claim per line, in the order *status mark → sentence → source chip*.
- **Why:** the mark is placed first because visual saliency decides what is seen first `[L3-1]`.

### D6a. A normal chat answer first, the checks below

Testing showed the claim list alone did not feel like a chatbot.

| Option | Pros | Cons |
|---|---|---|
| Keep one claim per line only | Every claim checkable on its own | Reads like a form, not an answer |
| **Prose answer first, with inline paragraph chips; the per-sentence check card below, open by default** | Reads like a normal chat reply; checking stays one tap away; "Not confirmed" sentences keep a dotted underline in the prose | Same text appears twice; fluent prose is trusted more `[L20-R6]` |

- **Chosen:** prose first, in the app only. The study runner keeps the one-claim-per-line layout, so the study conditions do not change.
- **Mitigation:** the status marks stay visible (dotted underline in the prose, the "Checked" badge at the top of the card), and chips stay on every sentence.
- **Small talk** ("hi", "thanks", "what can you do?") gets a short fixed reply with no sources, because there is nothing to check.

### D7. How to show how reliable each sentence is

| Option | Pros | Cons |
|---|---|---|
| Model's own confidence, e.g. "92% sure" | Familiar; looks precise | LLM self-reported confidence is poorly calibrated and got worse after RLHF `[L20-R2]`; false precision |
| No signal at all | Simple | Gives users nothing to calibrate on |
| Colour only (green/amber text) | Compact | Fails colour-blind users; colour alone carries no meaning |
| **Deterministic check result as icon + word: "Checked" / "Not confirmed"** | Honest (comes from our guardrails, not the model's opinion); accessible | Users may read "Checked" as "a lawyer checked it" |

- **Chosen:** icon + word. Unconfirmed sentences also get a dotted underline and a first-person note: "I could not confirm this sentence against ¶4. Read the paragraph before relying on it."
- **Why:** first-person uncertainty reduces over-reliance, but only where it is true; over-hedging hurts trust in correct answers (Kim et al. 2024) `[L20-R6]`. So checked sentences carry no hedging.
- **Mitigating the con:** the About page says plainly that "Checked" means the automatic check passed, not that a lawyer reviewed it. Study 2's interview asks participants what the marks meant to them (model extraction `[L7-3]`).

### D8. How citations appear and how checking works

| Option | Pros | Cons |
|---|---|---|
| Footnote numbers [1] with a list at the end | Academic convention | Two jumps to verify; easy to ignore |
| Internal chunk IDs (e.g. `FX-001#p4-5`) | Exact | Meaningless to a litigant |
| Link opening the PDF in a new tab | Shows the real source | Loses context; finding the paragraph in a PDF is slow |
| **Paragraph chip (`¶7`, or `¶7 Mehta` if several cases): hover previews the quote, click opens the judgment beside the answer at that paragraph, highlighted** | Checking costs one hover or one tap | More build work; hover doesn't exist on phones (tap opens directly) |

- **Chosen:** chips with preview and side pane. Translated sources get a small "Tr" badge on the chip.
- **Why:** explanations only reduce over-reliance when checking them is easier than doing the task yourself (Vasconcelos 2023) `[L20-R3]`; and labelling something as AI-generated alone did not make people inspect it more thoroughly (*Same Scrutiny, More Time*) `[L29-1]`. So checking has to be built into the interaction and made cheap.
- **Detail:** chips look small but have an enlarged invisible hit area, to meet the 44 px touch target without crowding the text `[L13-1]`.

### D9. Where the source opens

| Option | Pros | Cons |
|---|---|---|
| New browser tab | Simple | Breaks the comparison between claim and source |
| Modal dialog | Focused | Hides the answer you are checking |
| **Side pane on desktop, full-screen sheet with a Close button on phones** | Claim and source side by side; on a phone, one tap back | Takes width on mid-size screens |

- **Chosen:** side pane / sheet, with a "Cited in this answer" bar to jump between cited paragraphs and a "Find in this judgment" box.
- **Why:** the source is the product and opens next to the answer, not elsewhere (principle P1).

### D10. Streaming text vs showing the answer when checked

| Option | Pros | Cons |
|---|---|---|
| Stream tokens as they are generated (typing effect) | Feels fast and "alive" | Shows text before the guardrails run; typing animations make text feel thought-through |
| **Neutral "Checking the judgments…" until the whole checked answer arrives** | Nothing unchecked is ever shown; honest about what the wait is for | Feels slower |

- **Chosen:** no streaming. The waiting message explains: "I show sentences only after they are checked against the source."
- **Why:** defence in depth: the output filter must run before the user sees anything `[L19-3]`; fluency cues inflate trust `[L20-R6]`.

### D11. Failure states

Options: one generic error message, vs a designed screen for each outcome.

- **Chosen:** a designed screen for each: "not found" (abstained), legal-advice refusal, out-of-scope refusal, service busy, not configured, network error. Each says what happened, why, and what to do next (browse cases, edit the question, retry).
- **Legal-advice refusal** always shows the free legal-aid route (DLSA, NALSA helpline) and offers "Ask a general question instead". Never a dead end.
- **Why:** ML will be wrong sometimes, so failure is a first-class state `[L12-1]`; "I'm not sure" must be acceptable in the UI `[L19-2]`; communication repair `[L11-4]`; a route to a human `[L18-2]`.
- **Tone:** calm, never alarming; users may be anxious litigants (security need `[L4-1]`).

### D12. The disclaimer

| Option | Pros | Cons |
|---|---|---|
| Pop-up the user must accept once | Legally visible | Click-through compliance: people dismiss it without reading `[L4-5]` |
| Small print in the footer | Unobtrusive | Easy to miss |
| **Persistent quiet strip under the header on every screen + included in every copied answer** | Always visible, never in the way | Takes a line of screen space |

- **Chosen:** persistent strip "AI-generated. Not legal advice. Check the cited source." "Copy with sources" keeps the citations and the disclaimer, so an answer pasted elsewhere never loses its receipts.

### D13. First screen (onboarding)

| Option | Pros | Cons |
|---|---|---|
| Empty chat box | Clean | Users must invent a prompt (recall, trial and error `[L11-1]`) |
| A tutorial modal | Thorough | Gets clicked through |
| **Short statement + three facts (what I can do / can't do / how I can fail) + example questions + a collapsible "why every sentence has a source" example** | Sets expectations before use `[L10-G1, G2]`; recognition over recall `[L3-3]` | More on screen at first |

- **The "teach one failure" example** shows a free-text chatbot answer (wrong parts underlined) next to the grounded answer for the same real judgment. Teaching how AI fails reduces over-reliance (Chiang & Yin 2022) `[L20-R7]`. It is labelled "illustrative", because the free-text answer was written by us, not produced by a model.
- **Demo examples include a refusal and a "not found"** so people see what failure looks like before they hit it.

### D14. A nudge: the first answer opens its source automatically

- On desktop, the first answered question opens its first cited paragraph beside it. Later answers don't.
- **Pro:** shows new users where answers come from. **Con:** it is a nudge.
- **Why acceptable:** it is visible and explained, and closes with one click. "Transparency is the line" for behaviour change `[L4-6, L5-3]`. Not done on phones, where it would cover the answer.

### D15. Typography: making provenance visible

| Option | Pros | Cons |
|---|---|---|
| One typeface for everything | Clean, simple | Court text and AI text look equally authoritative |
| **Serif for the court's words, sans for the AI's words and the interface** | Who said it is visible without labels | Two typefaces to manage |

- **Chosen:** Source Serif 4 for judgment text, case titles and citation chips; Atkinson Hyperlegible (designed for low-vision readers by the Braille Institute) for the AI and the UI.
- **Why:** principle P1 (the source is the product); the court's text looks like a printed judgment; legibility matters for stressed readers on cheap phones.
- **Trade-off noticed:** Atkinson draws zero with a slash, which looks unusual in amounts like "Rs 25,000"; accepted for its legibility.

### D16. Colour and visual identity

- **Avoided:** the generic "AI product" looks (cream background with orange accent, dark mode with neon accent, identical rounded cards everywhere).
- **Palette:** near-white paper, deep navy "court ink", a royal blue for actions and links (from the blue ink used in Indian court work), green and umber reserved *only* for status marks.
- **The one memorable element:** a yellow highlighter on the cited paragraph, drawn line by line like a marker pen on a printed judgment, which is how law students mark up a paper book.
- **Why one bold element:** attention should go to the evidence; everything else stays quiet `[L3-1]`.
- **Dark mode:** a designed palette, not an automatic inversion, with a darker highlighter that keeps text readable.

### D16a. Visual refresh: cleaner and more minimal

The first build was judged visually weak: heavy type, dense colour, hand-drawn icons.

| Option | Pros | Cons |
|---|---|---|
| Keep the first look | No work | Looked unfinished; hurt first impressions |
| **Refresh tokens, type and icons; keep every interaction rule** | Cleaner, calmer, more premium; no change to what the study measures | Atkinson Hyperlegible's low-vision design is lost |

- **Chosen:** Geist Sans for the interface and the AI's words; Newsreader (serif) only for the court's words, so provenance stays visible in the type (D15 kept in spirit); Geist Mono for paragraph chips.
- **Palette:** warm stone neutrals with one yellow accent (dark text on yellow; darker gold for text links, for contrast); green only for "Checked", orange only for "Not confirmed"; a softer yellow highlight on the cited paragraph (replaces navy, royal blue and the bright marker of D16). Emerald was tried first and replaced by yellow on request.
- **Icons:** Lucide, inlined so the UI still works offline (D4 kept).
- **Unchanged:** status mark first, icon + word, one claim per line, no streaming, persistent disclaimer, 44 px targets on touch, both themes, reduced motion.
- **Trade-off:** Geist is less purpose-built for low vision than Atkinson; the text-size setting stays.

### D17. Accessibility and phones

- 44 px minimum touch targets; finger ≈ 45–57 px, thumb ≈ 72 px `[L13-1]`.
- Single column down to 360 px; header reflows; the source becomes a full-screen sheet `[L13-2]`.
- Status never by colour alone; visible keyboard focus; reduced motion respected; text size setting (normal, large, larger); light/dark/device theme.
- **Bugs found while testing on a phone size and fixed:** the header pushed the settings button off-screen; the read-the-source-first button squeezed the sentence to one word per line; the judgment pane overlapped the search box (a CSS grid row collapsed; switched to a flex column).

### D18. Translated judgments

| Option | Pros | Cons |
|---|---|---|
| Hide that a case is translated | Simple | Dishonest; translation can change meaning |
| Warning colours ("⚠ unreliable translation") on every line | Very visible | Treats translated cases as second-class (representational harm `[L17-2]`) |
| **Neutral factual note naming the actual language and method: "English translation of a judgment in Punjabi (human translation). Check the original for exact wording."** | Honest and respectful; links the original PDF | Easier to overlook than a warning |

- **Chosen:** the neutral note, read from metadata, never hard-coded (the docs had wrongly assumed "machine translation from Hindi").

### D19. Statistics in "Browse cases"

- **Chart form:** single-colour horizontal bar lists with the number written on every bar, so the list doubles as a table; no pie charts, no multi-colour legend.
- **Always captioned:** "Counts describe this sample of indexed judgments only, not Indian courts in general." Without it, a 200-case sample invites wrong conclusions `[L15-3]`.

### D20. "About this tool": layered detail

- Built like a Data Card: one-line summary → a short paragraph → expandable deep-dive sections (how an answer is made, how well it works, about the judgments, what it will not do, privacy, getting help, what's new) `[L14-1]`.
- **"How well it works" says "Not measured yet".** Option rejected: quoting expected or AI-judged numbers before the study. Honest uncertainty over looking finished `[L10-G2]`. It will be filled with the study's measured rates.
- "What's new" exists so model, prompt or corpus changes are announced `[L10-G18]`.

### D21. Feedback and reporting

| Option | Pros | Cons |
|---|---|---|
| One thumbs up/down per answer | Simple | Too coarse: which sentence was wrong? |
| **Thumbs per sentence + "Report a problem" with categories (wrong fact, wrong case, wrong outcome, paragraph doesn't say this, missing, other)** | Granular `[L10-G15]`; categories map to our error taxonomy | Slightly busier answer card |

- Every confirmation says feedback "goes to the project team; it does not change answers automatically" `[L10-G16]`.
- **Deliberately not done:** learning from user behaviour / personalising answers `[L10-G13]`. Answers must stay grounded and the same for everyone, and training on thumbs breeds sycophancy `[L24-2]`.
- Report form asks users not to include personal details.

### D22. Things deliberately left out

- No streaks, badges, "you asked 5 questions", infinite "people also asked" (quasi-needs and dark patterns `[L4-4, L5-2]`).
- No sign-up, no tracking, no notification prompts.
- No avatar or human name, no "your AI lawyer". Name chosen: **Judgment Reader**, which describes the job, not a persona.
- No model "reasoning" shown: LLM reasoning text is often unfaithful `[L18-3]`.

### D23. Global controls

Settings: text size, colours, "read the source first" mode, demo vs live data, download saved feedback `[L10-G17]`.

---

## Part 3. Backend changes the interface needed

### D24. Opening a whole judgment

| Option | Pros | Cons |
|---|---|---|
| Keep one request per paragraph | No backend change | A 106-paragraph judgment took 107 requests |
| Return the full text in the case detail call | One request | Huge responses for long judgments every time a case is viewed |
| **`GET /cases/{id}/paragraphs?from=&to=`, max 200 per call, with `next_from`** | One request for almost every judgment; bounded response size | One more endpoint to maintain |

- Measured result: 106 paragraphs now load in one request. Gaps in paragraph numbering are handled. The UI falls back to the old method on older backends.

### D25. Storing feedback

| Option | Pros | Cons |
|---|---|---|
| Keep feedback in the browser only | No backend work | The team never sees it unless someone downloads it |
| **`POST /feedback`, stored in a `feedback` table linked to the audit log by `request_id`** | Reports can be checked against exactly what the system saw and said (audit, contestability `[L21-2]`) | Needs a migration and validation |

- **Privacy choices:** no IP, no user agent, no account; extra fields are rejected so identity can't be sent by mistake; rows are deleted with their audit record.
- **Validation:** a thumb must name a sentence the answer actually has; a report must have a category.
- If sending fails, the UI keeps the feedback on the device instead of losing it.

---

## Part 4. The study (how the brief's deliverables get measured)

### D26. Measuring hallucination: who judges

| Option | Pros | Cons |
|---|---|---|
| AI judges only (the RAG plan, PRD R34) | Scales to 120+ questions; cheap | Judges may share blind spots with the generator; the brief asks for people with legal training |
| Team members label answers | Cheap | Not independent; not legally trained |
| **Law students label every claim, blind to the system (Study 1), and their labels are compared with the AI judges'** | Independent check; closes part of a known gap; tells readers how far to trust the AI-judged numbers | 6–8 hours per annotator; only ~30 questions |

- **Details:** a claim is one sentence; same claim units for all annotators; order shuffled per annotator; when annotators disagree the stricter label counts; agreement reported (Cohen's / Fleiss' kappa); confidence intervals by bootstrap over questions (claims in one answer aren't independent).
- **Known limit:** grounded answers show paragraph references, so the format can reveal which system wrote an answer. We say so.

### D27. What the "unconstrained baseline" is

| Option | Pros | Cons |
|---|---|---|
| A different, bigger model answering freely | Realistic "ChatGPT" comparison | Confounds model quality with grounding |
| **The same LLM, same question, no retrieval and no guardrails** | Isolates the effect of grounding + guardrails | Less like what users actually use |
| (optional) RAG with guardrails off | Separates retrieval's effect from the guardrails' | Needs a special backend mode |

- **Chosen:** same LLM without retrieval as the main baseline, plus RAG-without-guardrails if the RAG team can run it.

### D28. Guarding against gaming the metric (Goodhart's law)

- A system that refuses everything has 0% hallucination. So hallucination is **always reported together with** coverage, abstention accuracy on unanswerable questions, and the false-refusal rate `[L24-1, L12-3]`.

### D29. Study 2 design: usability and reliance

| Choice | Options weighed | Chosen and why |
|---|---|---|
| Between vs within subjects | Between: no learning effects but needs more people. Within: fewer people, individual differences cancel out, but order effects | **Within**, with a Latin square (4 orders over tool order × task set) to counterbalance `[L7-4]`; ~16 participants, recruited in multiples of 4 |
| Live answers vs pre-generated | Live: realistic but every participant sees different output | **Pre-generated (Wizard of Oz)**, so all see identical answers `[L6-3]` |
| What the participant answers | Free-text answers: rich but hard to score. Multiple choice: scoreable, can include the option a wrong AI answer leads to | **Multiple choice + "I can't tell"**, so over-reliance = picking the option the wrong AI answer led to; plus confidence 1–5 |
| What differs between conditions | Many things could differ | Only the answer and whether sentences link to paragraphs. **Same disclaimer, same 1.2 s "checking" wait, same full judgment one click away** in both. Isolates grounding + cheap checking from the "AI-generated" label `[L29-1]` |
| Primary outcome | Satisfaction, accuracy, trust… | **Over-reliance** (accepting wrong AI answers) for D2; **SUS ≥ 68** for usability. Everything else is labelled exploratory |
| Measuring "checking" | Eye tracker vs interaction logs | **Logs** (source opened, time open, citations previewed/opened, searches): no special hardware; treated as a proxy, not proof of reading `[L29-2]` |
| Questionnaires | Long trust scales vs short | SUS (10 items), 3 trust items (adapted from Jian et al.), 1 mental-effort item: keeps sessions to ~45 min |
| Qualitative | Interviews only vs think-aloud | **Think-aloud for 6–8 participants + short interviews**, analysed with reflexive thematic analysis; theme names must state findings, not topics `[L28-3]` |

### D30. Planted errors and ethics

- The guarded system may make too few errors to measure reliance, so the protocol allows planting a small number of realistic errors (Wizard of Oz), recorded in the stimuli file.
- **Ethics:** consent screen ("we test the tool, not you", right to stop, no names, optional recording); debrief screen that names every error the participant saw and gives the correct answer; participant data kept out of git; course slides kept out of git `[L7-6]`.

### D31. Pilot stimuli

- 9 real judgments, chosen for length and variety (two balanced task sets: each with two translated cases and one motor-accident case).
- Grounded answers written from the actual paragraphs; free-text answers written to imitate typical failures (wrong outcome, citations not in the judgment, misstated reasons). Clearly labelled **hand-authored, pilot only, never to be reported**.
- A build script checks every number and section reference in a grounded sentence against the paragraphs it cites (the same idea as the backend's legal-reference firewall). It caught one real mistake in our own writing: an amount cited to the wrong paragraph.

### D32. Sample sizes (and a correction)

- Study 2: n ≈ 15 from G*Power for a large effect (dz = 0.8, α .05, power .8), rounded to 16.
- Study 1: I first claimed 30 questions could detect a drop from 30% to 15%. Recomputing with clustering (design effect 1.5) showed 30 questions only detect about 30% → 10%; detecting 30% → 15% needs about 45 questions. The protocol was corrected. (Possibly a good blog point about checking your own claims.)

### D33. Analysis tooling

- One script produces every number with confidence intervals and effect sizes, plus CSVs for R. Standard library only, so anyone can run it.
- Tested on clearly synthetic data before any real data exists; a bug found that way (percentage CIs going below 0% and above 100%) was fixed.

---

## Part 5. Honest limitations to mention

- Law students are proxies for clerks and litigants; lab study, not field.
- The comparison is between systems (answer quality + presentation), not presentation alone.
- Multiple choice is a proxy for real reliance; time with the source open is a proxy for reading.
- Most of the corpus is Supreme Court judgments in English or translation.
- Demo mode answers only the prepared example questions; live mode is untested against a real LLM in this prototype (no key during development).
- Not yet done: paper prototypes, the heuristic evaluation, pilots and the real sessions.

## Possible blog structure (headings only; write the text yourselves)

1. The problem: fluent AI and legal citations
2. Our stance: the judgment is the product
3. Five decisions that shaped the interface (pick from Part 2)
4. Designing for failure
5. How we will know if it works (Study 1 and Study 2)
6. What we got wrong and fixed along the way
7. What is still open
