# Documents guide

This guide says exactly what the RAG system needs from the documents workstream, and in what form. Follow it, and each case loads without manual fixes. Every rule here is checked automatically when the cases are loaded. Section 8 lists what each check does.

## 1. What to deliver

- **200 judgments** in total:
  - **140** written in English;
  - **60** written in a regional language, each delivered as an **English translation**.
- Only **public, non-sensitive** judgments. No confidential or sealed files. See section 6 for cases to leave out.
- A spread of **case types** (criminal, civil, family, constitutional, labour, tax, consumer, service, other). Suggested: no single type above about 30% of the corpus. This gives the statistics view something to show.

The RAG system reads **English text only**. For a regional-language case, deliver only the English translation. Do not include the original-language text.

## 2. Folder layout

Put every case in its own folder. Put all case folders in one top-level folder called `cases/`.

```
cases/
  SC-2019-0001/
    metadata.json
    text.en.md
    source.pdf
  HC-DEL-2021-0042/
    metadata.json
    text.en.md
    source.pdf
  ...
```

| File | Required | What it is |
|---|---|---|
| `metadata.json` | yes | Facts about the case, the summary, and the citation list (section 4) |
| `text.en.md` | yes | The full judgment text in English, split into numbered paragraphs (section 3). For a regional case, this is the translation |
| `source.pdf` | yes | The judgment exactly as downloaded from the public source, in the original language |

### The case ID

- The folder name **is** the case ID. It must be the same as `case_id` in `metadata.json`.
- Use 1–64 characters: letters, digits, `-` and `_` only. No spaces.
- An ID must never change once it is delivered. Answers cite it, for example `SC-2019-0001#p17`.
- Suggested pattern: `<court code>-<year>-<4-digit number>`, for example `SC-2019-0001` or `HC-BOM-2022-0007`.

## 3. `text.en.md`: the judgment text

This is the most important file. Every answer the system gives points to a paragraph in this file.

### Format

- Plain UTF-8 text. No Word files and no HTML.
- Each paragraph starts with its number in square brackets **at the start of a line**: `[1]`, `[2]`, `[3]` …
- Text before `[1]` is allowed: the court name, case number, parties and bench. It becomes paragraph 0.
- Leave a blank line between paragraphs.

```
IN THE SUPREME COURT OF INDIA
Criminal Appeal No. 123 of 2019
A v. State of B

[1] This appeal is directed against the judgment of the High Court ...

[2] The facts, in brief, are as follows. On 3 March 2015 ...

[3] Learned counsel for the appellant submitted that ...
```

### Numbering rules

1. **Use the court's own paragraph numbers** when the judgment has them. If paragraph 14 in the PDF is "14.", write `[14]`.
2. If the judgment has no numbers, number the paragraphs yourself from `[1]`.
3. Numbers must go up and must not repeat. A repeated number rejects the case.
4. A gap (for example `[5]` then `[7]`) is allowed but gives a warning. Use it only if the court's own numbering has a gap.
5. Do not leave a paragraph empty, for example `[8]` with no text after it.
6. Do not start a line with `[n]` for anything that is not a paragraph number.

### Cleaning

- Remove page headers, page footers, page numbers, watermarks and "Signature Not Verified" stamps.
- Join lines that the PDF or OCR broke in the middle of a sentence.
- Keep headings (for example "ANALYSIS") inside the next paragraph, or as paragraph 0 if they come before `[1]`.
- Put footnotes as their own numbered paragraphs at the end.
- Check OCR output for misread numbers in citations, for example "AIR 1978 SC 597" read as "AIR 1978 SC 59?".

### Translations (the 60 regional cases)

1. **Translate paragraph by paragraph.** English paragraph `[n]` must be the translation of original paragraph `n`. Do not merge or split paragraphs.
2. **Keep the original paragraph numbers.**
3. **Never translate or rewrite citations.** Write them in standard English legal form:
   - case citations exactly as reported: `AIR 1978 SC 597`, `(2012) 1 SCC 656`, `2023 INSC 512`;
   - sections with their act: `Section 420 IPC`, `Section 439 CrPC`, `Section 35 of the Consumer Protection Act, 2019`;
   - articles: `Article 21`.

   Translation, and machine translation most of all, often breaks these. Check every one against the original.
4. Write each party's name the same way every time it appears.
5. Set `translation_method` in `metadata.json` (section 4).

## 4. `metadata.json`

One JSON object. Every field below is required. Use `null` only where the table says so. **Do not add other fields:** unknown fields reject the case.

| Field | Type | Rules |
|---|---|---|
| `case_id` | string | Same as the folder name (section 2) |
| `title` | string | Cause title, for example `"Maneka Gandhi v. Union of India"` |
| `court` | string | Full court name, for example `"Supreme Court of India"`, `"High Court of Delhi"` |
| `bench` | list of strings | Judges' names as written in the judgment. `[]` if not stated |
| `decision_date` | string | Date of the judgment, `YYYY-MM-DD` |
| `case_number` | string | As written, for example `"Criminal Appeal No. 123 of 2019"` |
| `neutral_citation` | string or `null` | For example `"2023 INSC 512"`. `null` if the judgment has none |
| `case_type` | string | One of: `criminal`, `civil`, `family`, `constitutional`, `labour`, `tax`, `consumer`, `service`, `other` |
| `category` | string | Finer category for statistics, for example `"bail"`, `"property"`, `"divorce"`, `"cheque bounce"`. Use lowercase, and reuse the same words for the same thing (keep one shared list) |
| `outcome` | string | One of: `allowed`, `dismissed`, `partly_allowed`, `remanded`, `convicted`, `acquitted`, `disposed`, `other`. See the guidance below |
| `statutes` | list of strings | Main acts and sections the case is about, for example `["Section 439 CrPC"]`. `[]` if none |
| `language_original` | string | Language of the original judgment as an ISO 639-1 code: `en`, `hi`, `mr`, `ta`, `bn`, `te`, `kn`, `ml`, `gu`, `pa`, `or`, `ur`, … |
| `translation_method` | string or `null` | `null` for English judgments. For translated cases one of: `machine`, `machine_post_edited`, `human` |
| `source_url` | string | Public web page or PDF link of the judgment (must start with `http://` or `https://`) |
| `summary` | string | The case summary (see below) |
| `summary_method` | string | How the summary was made, for example `"gemini-2.0-flash, summary prompt v2"` or `"written by hand"` |
| `sensitive_screen` | true / false | See section 6 |
| `citations` | list | Every citation in the judgment (section 5). `[]` only if the judgment cites nothing |

### Choosing `outcome`

- **Appeal, revision or writ:**
  - `allowed`: the petitioner or appellant wins;
  - `dismissed`: they lose;
  - `partly_allowed`: they win in part;
  - `remanded`: the case is sent back to a lower court.
- **Criminal trial:**
  - `convicted` or `acquitted`. If there are several accused with different results, use `other`.
- **Other:**
  - `disposed`: closed without a decision on the merits, for example withdrawn or settled;
  - `other`: anything that does not fit the values above.

### The summary

- Plain English, about 100–250 words.
- Use only what the judgment says. Do not add outside knowledge or citations that are not in the judgment.
- State the outcome, and make sure it agrees with the `outcome` field.
- The system shows the summary to users with an "AI-generated" label. Summaries will also be checked sentence by sentence against the judgment text.

## 5. The `citations` list

List every legal citation in the judgment. The system uses this list to check that no citation was lost or changed in translation. It also decides which citations an answer is allowed to quote.

```json
"citations": [
  { "text": "AIR 1978 SC 597",  "kind": "case_citation", "paragraph": 3 },
  { "text": "Article 21",       "kind": "constitution",  "paragraph": 3 },
  { "text": "Section 420 IPC",  "kind": "statute",       "paragraph": 2 },
  { "text": "Section 406 IPC",  "kind": "statute",       "paragraph": 2 },
  { "text": "Section 439 CrPC", "kind": "statute",       "paragraph": 5 }
]
```

| Field | Rules |
|---|---|
| `text` | The citation as it is written in `text.en.md` |
| `kind` | `case_citation` (AIR, SCC, SCR, SCC OnLine, neutral citations), `statute` (sections of acts), `constitution` (articles), or `other` |
| `paragraph` | The `[n]` paragraph number in `text.en.md` where it appears |

Rules:

1. **For translated cases, make the list from the original-language judgment,** not from the translation. This is what lets the system catch citations that the translation dropped or changed.
2. **One entry per section or article.** "Sections 302 and 34 IPC" becomes two entries, `Section 302 IPC` and `Section 34 IPC`.
3. **One entry per paragraph it appears in.** If `Article 21` is cited in paragraphs 3 and 9, add two entries.
4. Case names on their own ("Maneka Gandhi v. Union of India") are not needed. List the reported citation (`AIR 1978 SC 597`).
5. Small differences in form are fine. `s. 439 Cr.P.C.` matches `Section 439 of the Code of Criminal Procedure`.

## 6. Cases to leave out (`sensitive_screen`)

Indian law forbids publishing the identity of:

- victims of rape and other sexual offences (IPC 228A / BNS 72);
- children in POCSO cases (POCSO Act, section 23);
- children in conflict with the law (Juvenile Justice Act, section 74).

Some public judgments still contain these names.

- **Best:** do not include such cases at all. These are rape cases (IPC 376, BNS 63–70), POCSO cases and juvenile cases.
- **If you must include one:** first check that every protected name is masked (for example "the victim", "X"), then set `"sensitive_screen": true`.
- **For all other cases** set `"sensitive_screen": false`.

The system scans every case for these laws and key words. A case that matches is **rejected** unless `sensitive_screen` is `true`.

## 7. Full example

`cases/FX-001/metadata.json`:

```json
{
  "case_id": "FX-001",
  "title": "Arjun Mehta v. State of Fictionland",
  "court": "High Court of Fictionland",
  "bench": ["Justice A. Example"],
  "decision_date": "2024-11-20",
  "case_number": "Criminal Appeal No. 12 of 2024",
  "neutral_citation": null,
  "case_type": "criminal",
  "category": "bail",
  "outcome": "allowed",
  "statutes": ["Section 439 CrPC", "Sections 420, 406 IPC"],
  "language_original": "en",
  "translation_method": null,
  "source_url": "https://example.org/judgments/FX-001",
  "summary": "The court granted bail to an accused held for nine months in a cheating case, because the investigation was complete and the trial was far off.",
  "summary_method": "written by hand",
  "sensitive_screen": false,
  "citations": [
    { "text": "Section 420 IPC", "kind": "statute", "paragraph": 2 },
    { "text": "Section 406 IPC", "kind": "statute", "paragraph": 2 },
    { "text": "Article 21", "kind": "constitution", "paragraph": 3 },
    { "text": "AIR 1978 SC 597", "kind": "case_citation", "paragraph": 3 },
    { "text": "Section 439 CrPC", "kind": "statute", "paragraph": 5 }
  ]
}
```

A translated case is the same, except for these fields:

```json
  "language_original": "hi",
  "translation_method": "machine",
```

## 8. What the system checks

When the cases are loaded, the system writes a report with one line per problem: case ID, field and message.

- An **error** means the case is **not loaded** until it is fixed.
- A **warning** means the case **is loaded**, but something should be checked.

| Check | Result |
|---|---|
| `metadata.json` missing, not valid JSON, a field missing, a wrong value, or an extra field | error |
| `case_id` differs from the folder name | error |
| `source.pdf` missing or not a PDF | error |
| `text.en.md` missing, empty or not UTF-8 | error |
| Paragraph number repeated or out of order, or an empty paragraph | error |
| `translation_method` is set for an English case, or missing for a translated case | error |
| Sensitive law or key word found and `sensitive_screen` is `false` | error |
| No `[n]` markers at all (the system numbers blank-line blocks itself) | warning |
| Gap in paragraph numbers | warning |
| A listed citation is not found in its paragraph (often a translation problem) | warning |
| A listed citation points to a paragraph that does not exist | warning |
| A citation in the text is not in the `citations` list | warning |
| Sensitive markers found, loaded because `sensitive_screen` is `true` | warning |

## 9. Checklist before you deliver

- [ ] 200 case folders in `cases/`: 140 English, 60 translated.
- [ ] Each folder name equals its `case_id`, and holds exactly `metadata.json`, `text.en.md` and `source.pdf`.
- [ ] `text.en.md` uses `[n]` markers that follow the court's numbering. Translations keep the original paragraph numbers.
- [ ] Citations in translations are in standard English form and checked against the original.
- [ ] Every `metadata.json` has all 18 fields with allowed values, and no extra fields.
- [ ] `citations` lists every citation, one entry per section and per paragraph. For translated cases it is taken from the original.
- [ ] Each summary uses only the judgment, and agrees with `outcome`.
- [ ] No rape, POCSO or juvenile cases with unmasked names. `sensitive_screen` is set honestly.
- [ ] Every `source_url` opens the public judgment.
