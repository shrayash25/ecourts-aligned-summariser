# Judgment Reader (UI workstream)

The chatbot interface for the e-Courts aligned summariser, plus the two research tools used to evaluate it. Plain HTML, CSS and JavaScript modules: no build step, no dependencies, runs offline.

| Page | What it is | Who uses it |
|---|---|---|
| `index.html` | Landing page for the project: the problem, how it works, the guardrails, the judgments (live counts from `GET /stats`, bundled copy when the API is off), the evaluation and the limitations | Course evaluators, visitors |
| `chat.html` (served at `/chat`) | The app: chat with a source for every sentence, the judgment beside the answer, browse cases with statistics, and an "About this tool" card | Everyone |
| `study.html` | Study 2 session runner: consent, two tools in Latin-square order, questions, SUS and trust, debrief, session export | Facilitator and participant |
| `annotate.html` | Study 1 claim validation: label every claim of blinded answers against the judgment | Law-student annotators |

The design rationale is in [docs/ui-ux-directions.md](../docs/ui-ux-directions.md) and [docs/hci-course-context.md](../docs/hci-course-context.md). The evaluation is in [docs/study-protocol.md](../docs/study-protocol.md).

## Run it

From the repo root:

```bash
python3 study/build_fixtures.py
python3 tools/serve_ui.py          # serves ui/ on :5173, with clean addresses
```

Then open http://localhost:5173 for the landing page, or http://localhost:5173/chat for the chatbot (`/study` and `/annotate` for the study tools). `tools/serve_ui.py` maps these addresses to the HTML files; any other static server must do the same, or open `chat.html` directly. ES modules do not load from `file://`, so always use a local server.

- **Demo data (default).** Works offline. It answers only the example questions (prepared fixtures) and shows the designed refusal and "not found" states. Case browsing and statistics cover all 200 cases. Full judgment text is bundled for the cases the stimuli use.
- **Live service.** Run the backend (`uv run rag serve`, see the root README), then choose **Settings → Live service** and set the address (default `http://127.0.0.1:8000`). The backend allows CORS from `localhost:5173` by default (`CORS_ORIGINS` in `.env`; add `http://127.0.0.1:5173` if you open the UI by IP).

## Files

```
ui/
  index.html  chat.html  study.html  annotate.html
  css/app.css         tokens (light and dark), every component
  css/landing.css     landing page only (builds on app.css)
  js/util.js          DOM helper, formatting, storage guard, seeded shuffle, sentence splitter
  js/api.js           LiveApi (the HTTP API in PRD §4.2) and DemoApi (fixtures), same interface
  js/answer.js        answer card, states, citation chips and preview, source pane
  js/app.js           the app
  js/landing.js       landing page: icons, corpus counts from /stats or demo.json
  js/study.js         Study 2 runner
  js/annotate.js      Study 1 annotation tool
  data/demo.json             built by study/build_fixtures.py
  data/stimuli.pilot.json    built from study/stimuli/pilot.src.json
```

## Design decisions you should not undo without a reason

These rules come from the course and are traced in `docs/hci-course-context.md`.

- **Typeface encodes provenance.**
  - Serif (Newsreader) is used only for the court's words: judgment text and quoted paragraphs.
  - Sans (Geist) is used for the AI's words and the interface. Geist Mono is used for paragraph chips (`¶7`) and paragraph numbers.
- **Palette.** Warm stone neutrals and one yellow accent, in light and dark (dark text on yellow buttons; a darker gold for text links, for contrast). Green means only "Checked" and orange only "Not confirmed". The cited paragraph gets a soft yellow highlight.
- **Icons are Lucide** (lucide-static 0.469.0, ISC licence), inlined in `js/util.js` so the UI still works offline. Add new icons there.
- **The status mark is the first and most salient thing on every line.** It is an icon plus a word ("Checked" / "Not confirmed"), never colour alone `[L3-1]`.
- **One claim per line**, with a citation chip on each. Hover or focus previews the quote; a click opens the judgment beside the answer, with the paragraph highlighted. Checking must cost less than trusting `[L20-R3]`.
- **Nothing is streamed.** "Checking the judgments" is shown until the guarded answer arrives `[L20-R6]`.
- **No confidence percentages.** The model's own confidence is poorly calibrated `[L20-R2]`. The only marks shown come from deterministic checks.
- **Abstention, refusal, busy and error are designed states** with a next step. The legal-advice refusal always shows the legal-aid route `[L12-1, L18-2]`.
- **The disclaimer is persistent**, never a click-through modal. "Copy with sources" keeps the citations and the disclaimer `[L4-5]`.
- **Translated judgments are flagged neutrally**, naming the actual language and the translation method from metadata (the corpus records human translation, not machine translation) `[L17-2]`.
- **No engagement mechanics**, no personalisation of answers, no account `[L4-4, L10-G13]`.
- **Touch targets are 44 px or more.** The layout works at 360 px. Light and dark themes. Reduced motion is respected `[L13-1]`.

## What the UI stores

- Settings are kept in the browser's `localStorage`.
- **Live mode:** per-sentence thumbs and "report a problem" entries go to `POST /feedback`, linked to the answer's audit record by `request_id`. If sending fails, they are kept on the device instead.
- **Demo mode:** answers are not in any audit log, so feedback is kept on the device. Saved entries can be downloaded from **Settings**.
- Study and annotation sessions are saved in `localStorage` after every step, and downloaded as JSON at the end. Move them to `results/` (gitignored). They never go into git.

## Known gaps

- Past chats (**History**) need the live service; demo mode keeps no history.
- Hand-authored pilot stimuli are for piloting the flow only. Generate real ones with `study/build_stimuli.py`.
