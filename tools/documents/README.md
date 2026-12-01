# Documents workstream: corpus

Raw material for the 200 case packages described in
`ecourts-aligned-summariser/docs/documents-guide.md`.

## How it was built

```bash
cd scripts
python3 -I build_shortlist.py            # full run (about 10 minutes)
python3 -I build_shortlist.py --dry-run  # pick only, no downloads
python3 -I build_shortlist.py -h         # all options
```

Sources: open mirrors of the official portals, CC-BY-4.0, no login or CAPTCHA.

| Bucket | Count | Source |
|---|---|---|
| `sc_en` | 70 | Supreme Court, English, 2019–2024 ([registry](https://registry.opendata.aws/indian-supreme-court-judgments/)) |
| `hc_en` | 70 | 7 High Courts (Delhi, Bombay, Madras, Kerala, Gujarat, Rajasthan, Karnataka), 2023 ([registry](https://registry.opendata.aws/indian-high-court-judgments/)) |
| `sc_regional` | 60 | Supreme Court regional-language versions (Hindi, Marathi, Telugu, Gujarati, Malayalam, Tamil, …) |

Dataset attribution (CC-BY-4.0): Indian Supreme Court Judgments and Indian
High Court Judgments, Dattam Labs, via the AWS Open Data Registry.

### Hindi originals (Bihar district court)

```bash
pip install pypdf
python3 -I scripts/fetch_bihar_hindi.py              # scan 2020–2025, pick 20
python3 -I scripts/fetch_bihar_hindi.py --offline --count 30   # re-pick from cache
```

Judgments **first written in Hindi**, from Civil Court, Araria (Bihar), via the
public `indian-district-court-judgments` bucket. It's the only court there with
Hindi PDFs. The archives are streamed, not saved. Candidates are cached in
`.cache/bihar/`. Output goes into `cases/DC-BR-ARA-*`, plus `shortlist_bihar.csv`
and `rejected_bihar.csv`.

- Most are typed in the old **Kruti Dev** font: the text comes out as Latin
  gibberish and must be converted to Unicode Hindi before use.
- Mostly criminal cases (appeals, revisions, complaints).
- Rape, POCSO and juvenile cases are dropped using the eCourts act/section data.
  Cases under IPC 354/509 are kept but flagged in `_notes.check`.
- `source_url` is the archive. The PDF's name inside it is in `_notes`.
- To keep 200 cases, drop the same number of `sc_regional` cases.
- Only Kruti Dev PDFs are picked by default. The "Unicode" PDFs from this court
  have broken text layers (तिथि comes out as वतवि) and would need OCR
  (`--allow-unicode` to include them anyway).

### Kruti Dev → Unicode Hindi

```bash
python3 -I scripts/kruti2unicode.py --cases .     # all Kruti Dev cases -> work/<id>/original.hi.txt
python3 -I scripts/kruti2unicode.py --pdf cases/DC-BR-ARA-2023-0001/source.pdf   # one file to stdout
```

- Maps Kruti Dev keys to Unicode and fixes the reordered ि and र्.
- Leaves English alone: case headers, quoted English passages, medical reports,
  section numbers like `3(2)(va)` and `302/34`, vehicle numbers. It recognises
  English with the macOS word list (`/usr/share/dict/words`).
- Picks, per document, whether the curly quotes stand for श or ष.
- Drops "Page N of M" footers.
- `work/conversion_report.csv` gives per-case counts. Across the 20 cases:
  about 140,000 Hindi words, 0.06% malformed.
- Known leftovers: a few श/ष swaps (वर्श, आदेष), ॉ vs ाँ in words not on the
  built-in list, and English names standing next to Hindi words. The checks are
  automatic, so have a Hindi reader skim each file before translating.
- `work/` is a working folder, not part of the delivery. The translation into
  `text.en.md` comes from these files.

### text.en.md for all 200 cases

```bash
python3 -I scripts/build_text_en.py              # 140 English cases -> cases/<id>/text.en.md
python3 -I scripts/build_text_en.py --official   # 60 SC regional cases -> text.en.md from the Court's official English
python3 -I scripts/build_text_en.py --originals  # Bihar Hindi -> work/<id>/original.hi.md (numbered, not delivered)
python3 -I scripts/validate_text.py              # the guide's loader checks on every text.en.md
```

**Regional cases use the Supreme Court's own English version**
(`reference/<id>/official_en.pdf`), not a machine translation. The regional PDF
is the Court's translation of that English judgment, so English [n] and regional
[n] are the same paragraph. `translation_method` says so. (Machine translation
was tried and dropped; see the end of this section.)

- Removes page headers and footers, signature stamps, the A–H margin letters
  of Supreme Court Reports, and Gujarat's reporting checklist.
- Uses the court's own paragraph numbers. A number counts only if it continues
  the sequence, so numbered quotes and party lists are skipped.
- Sub-paragraphs (`4.1`, `(a)`) stay inside their paragraph. A paragraph that
  starts straight at "6.1", with no "6." line, is still paragraph [6].
- A jump of two ("4." then "6.") is accepted only if the missing number doesn't
  turn up later; otherwise the "6." was a quoted list item.
- Tables of contents (3+ lines with dot leaders and page numbers) are dropped, so
  their entries are not read as paragraphs.
- Paragraph 0:
  - **Supreme Court:** built from the metadata (court, case number, title,
    date, bench). The SCR headnotes, case-law list and counsel list are
    editorial, not part of the judgment. They go to `work/<id>/headnotes.txt`.
  - **High Courts:** the cause title as printed.
- Results (`work/text_en_report.csv`, `work/text_en_official_report.csv`):
  - English: 135 of 140 use the court's numbering; 5 short unnumbered orders are
    numbered by layout;
  - regional (official English): 59 of 60 use the court's numbering; SC-2022-0006
    has no numbers and is numbered by layout;
  - `validate_text.py`: 193 clean, 7 with gap warnings, 0 errors. Every
    remaining gap is in the court's own numbering (the number is nowhere in the PDF);
  - no citations lost from the judgment text. Counts drop only because SCR page
    headers (`SUPREME COURT REPORTS [2019] 9 S.C.R.`) and the headnotes'
    case-law list are removed;
  - High Courts keep 88–99% of the PDF's words, the Supreme Court about 75%
    (the headnotes are left out).
- Not handled: footnotes stay inline where the PDF puts them. The guide asks
  for them as numbered paragraphs at the end.

### Metadata

```bash
python3 -I scripts/fill_metadata.py        # citations, statutes, category, outcome, neutral_citation
python3 -I scripts/align_citations.py      # match citations to the RAG loader's own extractor (needs the RAG repo next to this one)
python3 -I scripts/merge_summaries.py      # merge subagent summaries from work/summaries/out/
python3 -I scripts/validate_text.py --final
python3 -I scripts/finalize.py             # build delivery/cases/ and run the RAG loader on it (needs pydantic)
python3 -I scripts/replace_cases.py --reason "..." HC-XXX-2023-0001   # swap a High Court case (same bench)
```

- **`citations`**: `fill_metadata.py` extracts case citations (AIR, SCC, SCR, SCC
  OnLine, INSC, High Court neutral citations, regional reporters), sections and
  articles, one entry per section per paragraph. `align_citations.py` then uses the
  RAG side's own extractor (`ecourts_rag.ingest.citations`):
  - it keeps every entry the loader can find in its paragraph;
  - it adds every reference the loader sees that the list lacks;
  - result: about 4,600 entries, with no citation warnings from the loader.
- **`statutes`**: the sections cited in at least two paragraphs (top 5).
- **`summary`, `outcome`, `category`**: written by Claude Sonnet subagents (10
  batches of about 20 cases), following `work/summaries/BRIEF.md`:
  - each subagent read the judgment and wrote `work/summaries/out/<id>.json`;
  - `merge_summaries.py` checked each file before merging: word count, allowed
    values, and that every number in the summary appears in the judgment;
  - the few numbers not found verbatim were checked by hand (mostly
    "Rs.65,755,155" written as "about Rs.6.57 crore");
  - `summary_method` records the model and brief.
- **`outcome`**: read from each judgment's operative order. The earlier automatic
  guesses are kept in `_notes.auto.outcome_before_review` where they differed.
- **`case_type`**: 35 keyword guesses that the subagents found clearly wrong were
  corrected (old value in `_notes.auto.case_type_before_review`). Largest type: civil, 19%.
- **`translation_method`**: `human` for the 60 regional cases. The guide allows only
  `machine`, `machine_post_edited` or `human`.
- **`sensitive_screen`**: `true` only for HC-GUJ-2023-0010. The RAG screen flags its
  one use of "prosecutrix", but it is an abetment-of-suicide case (IPC 306/498A)
  with no protected identity (`_notes.sensitive`).
- **Full-text sensitive check** (not only descriptions) found three High Court
  rape/POCSO cases. They were replaced (HC-BOM-2023-0009, HC-KAR-2023-0005,
  HC-KER-2023-0009); the old ones are in `work/removed/`.
- **SC-2022-0018**: its compensation table is an image in the PDF. The table was read
  from the page image and is applied from `work/manual_patches/` whenever
  `build_text_en.py` runs.
- **Review notes**: `_notes.check` in 106 drafts, also in
  `work/summaries_report.csv`. Most are settled; the ones worth a human look are
  listed under "Known limits".
- Backups of the drafts before filling: `work/metadata_backup/`.

### Machine translation (tried, not used)

These scripts work, but the team chose the official English versions instead.
They are kept in case true regional originals (such as the Bihar cases) are
needed later.

- `scripts/ocr_regional.py`: OCRs the regional PDFs with Tesseract (38 of 60
  had broken text layers) into numbered originals in `work/<id>/original.<lang>.md`,
  using the official English numbering as a guide. Mean 90% of paragraph numbers found.
- `scripts/translate_indictrans2.py`: IndicTrans2 (AI4Bharat, gated on Hugging
  Face) run locally. It keeps citations with placeholders, and does about 2
  sentences a second on an M1 (`--batch 8`). Quality on OCR text was only fair,
  and citations in regional script came out broken.
- `scripts/translate_gemini.py`: Gemini API with JSON paragraph batches. In
  November 2026 the free tier refused every request: older models are closed to
  new users, and newer ones gave empty 404s or "high demand" errors.
- `scripts/compare_translations.py`: scores a translation against the official
  English (chrF++, citation and number recall).

## Layout

```
delivery/cases/<case_id>/              THE DELIVERY: metadata.json, text.en.md, source.pdf (built by finalize.py)
cases/<case_id>/                       working copies: source.pdf, text.en.md, metadata.draft.json (with _notes)
extra/bihar_hindi/                     20 Hindi-original Bihar cases, not in the 200
reference/<case_id>/official_en.pdf    official English, regional cases (source of their text.en.md)
shortlist.csv                          every case picked
rejected.csv                           candidates dropped, and why
build.log                              last run's output
```

`reference/` is **not** part of the delivery. It holds the Supreme Court's own
English version of each regional case, which `text.en.md` is built from.
`work/` is a scratch folder and is not delivered either.

The 20 Bihar cases (now in `extra/bihar_hindi/`) are **not** in the 200. They were
written in Hindi with no official English, and machine translation was dropped.

## Delivery status

`delivery/cases/` holds all 200 cases, each with exactly `metadata.json`,
`text.en.md` and `source.pdf`. The RAG loader loads 200 of 200 with 0 errors. Its
9 warnings are 8 gaps in the courts' own paragraph numbering and the expected
`sensitive_screen` note on HC-GUJ-2023-0010.

After any edit to `cases/`, rerun `validate_text.py --final` and `finalize.py`.

## Known limits

- **Regional cases are official translations of English judgments**, not
  judgments first written in a regional language. The team must agree this
  meets "written in a regional language". For true regional originals, search
  district courts in the Hindi-speaking states, Maharashtra or Gujarat by hand on
  services.ecourts.gov.in (CAPTCHA, so by hand).
- `source_url` points to the public S3 mirror PDF. Replace it with the court's own page if you prefer.
- Summaries are AI-generated (the system labels them so). For five very long
  judgments the subagent read the facts, the reasoning and the operative order but
  skimmed quoted case law: SC-2019-0006, SC-2020-0014, SC-2021-0006, SC-2022-0001,
  HC-DEL-2023-0010.
- Outcomes that are judgment calls, all explained in `_notes.check`:
  - split benches referred to the Chief Justice (SC-2022-0004, SC-2023-0014): `other`;
  - interim orders where the matter is still pending (SC-2020-0001, SC-2021-0005,
    SC-2024-0008): `other`;
  - SC-2019-0017: a split two-judge bench, recorded as `allowed` per the law report.
- SC-2019-0019 is a custody case in which the mother alleged sexual abuse of the
  child by the father. The Court found no support for it. The parties are
  anonymised ("G H DSG v. AKG") and the child is not named, so it stays in with
  `sensitive_screen: false`. The RAG screen does not flag it.
- Footnotes stay inline where the PDF puts them; the guide prefers them as
  numbered paragraphs at the end.
