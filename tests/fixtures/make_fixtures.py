"""Generate synthetic case packages for tests.

All parties, courts and URLs are fictional. Reporter citations to real, public judgments are
used only so the citation extractor sees realistic formats.

Run: uv run python tests/fixtures/make_fixtures.py
"""

import json
import shutil
from pathlib import Path

HERE = Path(__file__).parent
PDF = b"%PDF-1.4\n% synthetic placeholder\n%%EOF\n"

BASE_META = {
    "bench": ["Justice A. Example"],
    "neutral_citation": None,
    "statutes": [],
    "language_original": "en",
    "translation_method": None,
    "summary_method": "synthetic fixture",
    "sensitive_screen": False,
}

GOOD: dict[str, dict[str, object]] = {
    "FX-001": {
        "meta": {
            "title": "Arjun Mehta v. State of Fictionland",
            "court": "High Court of Fictionland (synthetic)",
            "decision_date": "2024-11-20",
            "case_number": "Criminal Appeal No. 12 of 2024",
            "case_type": "criminal",
            "category": "bail",
            "outcome": "allowed",
            "statutes": ["Section 439 CrPC", "Sections 420, 406 IPC"],
            "source_url": "https://example.org/judgments/FX-001",
            "summary": "The court granted bail to an accused held for nine months in a "
            "cheating case, because the investigation was complete and trial was far off.",
            "citations": [
                {"text": "Section 420 IPC", "kind": "statute", "paragraph": 2},
                {"text": "Section 406 IPC", "kind": "statute", "paragraph": 2},
                {"text": "Article 21", "kind": "constitution", "paragraph": 3},
                {"text": "AIR 1978 SC 597", "kind": "case_citation", "paragraph": 3},
                {"text": "Section 439 CrPC", "kind": "statute", "paragraph": 5},
            ],
        },
        "en": """IN THE HIGH COURT OF FICTIONLAND (SYNTHETIC)
Criminal Appeal No. 12 of 2024
Arjun Mehta v. State of Fictionland

[1] This appeal challenges the order of the Sessions Court that refused bail to the appellant.

[2] The appellant was arrested on 3 March 2024 under Sections 420 and 406 IPC on the allegation that he cheated a buyer in the sale of agricultural land. He has been in custody for nine months. The investigation is complete and the chargesheet has been filed before the trial court.

[3] Counsel for the appellant argued that continued custody without trial violates the right to personal liberty under Article 21 of the Constitution. He relied on Maneka Gandhi v. Union of India, AIR 1978 SC 597, which holds that any procedure that deprives a person of liberty must be fair, just and reasonable.

[4] The learned Public Prosecutor opposed bail. He argued that the appellant is an influential person in the village and may tamper with the witnesses if released.

[5] We have considered the submissions. The investigation is over, the chargesheet is filed, and the trial is not likely to finish within the next year. The prosecution has not shown any specific attempt by the appellant to contact witnesses. The discretion under Section 439 of the Code of Criminal Procedure must be used with regard to personal liberty, and bail is the rule while jail is the exception.

[6] The appeal is allowed. The appellant shall be released on bail on furnishing a personal bond of Rs. 50,000 with two sureties of the like amount. He shall appear before the police station every Monday and shall not contact any prosecution witness.
""",
    },
    "FX-002": {
        "meta": {
            "title": "Leela Varma v. Kiran Desai",
            "court": "District Court of Testnagar (synthetic)",
            "decision_date": "2023-06-14",
            "case_number": "Civil Suit No. 88 of 2021",
            "case_type": "civil",
            "category": "property",
            "outcome": "dismissed",
            "statutes": ["Section 54 Transfer of Property Act"],
            "source_url": "https://example.org/judgments/FX-002",
            "summary": "The suit for declaration of ownership was dismissed because the "
            "plaintiff relied only on an unregistered agreement to sell.",
            "citations": [
                {
                    "text": "Section 54 of the Transfer of Property Act",
                    "kind": "statute",
                    "paragraph": 4,
                },
                {"text": "(2012) 1 SCC 656", "kind": "case_citation", "paragraph": 4},
            ],
        },
        "en": """DISTRICT COURT OF TESTNAGAR (SYNTHETIC)
Civil Suit No. 88 of 2021

[1] The plaintiff seeks a declaration that she is the owner of a house at Plot 7, Testnagar, and an injunction against the defendant.

[2] The plaintiff claims that the defendant agreed to sell the house to her in 2015 for Rs. 12,00,000 and that she paid the full price in cash. She produced an unstamped and unregistered agreement to sell. No sale deed was ever executed.

[3] The defendant denies receiving any payment and says that the signature on the agreement is not his.

[4] Under Section 54 of the Transfer of Property Act, a sale of immovable property of value one hundred rupees or more can be made only by a registered instrument. An agreement to sell does not by itself create any interest in the property. The Supreme Court in Suraj Lamp and Industries v. State of Haryana, (2012) 1 SCC 656, held that ownership of immovable property cannot pass through such agreements.

[5] The plaintiff has not proved payment of the price either. No bank record or receipt was produced.

[6] The suit is dismissed. The parties shall bear their own costs.
""",
    },
    "FX-003": {
        "meta": {
            "title": "Sunita Rao v. Bright Appliances Ltd.",
            "court": "District Consumer Commission, Testnagar (synthetic)",
            "decision_date": "2024-02-09",
            "case_number": "Consumer Complaint No. 45 of 2023",
            "case_type": "consumer",
            "category": "defective goods",
            "outcome": "allowed",
            "statutes": ["Section 35 Consumer Protection Act, 2019"],
            "language_original": "hi",
            "translation_method": "machine",
            "source_url": "https://example.org/judgments/FX-003",
            "summary": "The commission ordered a refund and compensation for a washing "
            "machine that failed within the warranty period.",
            # Listed from the Hindi original (धारा ३५); the English text must still carry it.
            "citations": [
                {
                    "text": "Section 35 of the Consumer Protection Act, 2019",
                    "kind": "statute",
                    "paragraph": 1,
                },
            ],
        },
        "en": """DISTRICT CONSUMER COMMISSION, TESTNAGAR (SYNTHETIC)
Consumer Complaint No. 45/2023

[1] The complainant has filed this complaint under Section 35 of the Consumer Protection Act, 2019.

[2] The complainant bought a washing machine from the opposite party in January 2023 for Rs. 25,000. Within three months the machine began to stop repeatedly. Even after complaints within the warranty period, the opposite party did not repair the machine.

[3] The opposite party says that the machine was misused, but no technical report was produced in support.

[4] The commission finds that the machine has a manufacturing defect and that the opposite party is guilty of deficiency in service.

[5] The complaint is allowed. The opposite party shall refund Rs. 25,000 to the complainant within 30 days and pay Rs. 5,000 as compensation.
""",
    },
}


def write_case(root: Path, case_id: str, spec: dict[str, object], *, pdf: bool = True) -> Path:
    """Write one package. The RAG workstream receives English text only."""
    folder = root / case_id
    folder.mkdir(parents=True)
    meta = {**BASE_META, "case_id": case_id, **spec["meta"]}  # type: ignore[dict-item]
    (folder / "metadata.json").write_text(
        json.dumps(meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    (folder / "text.en.md").write_text(str(spec["en"]), encoding="utf-8")
    if pdf:
        (folder / "source.pdf").write_bytes(PDF)
    return folder


def variant(base: str, **changes: object) -> dict[str, object]:
    spec = dict(GOOD[base])
    meta = dict(spec["meta"])  # type: ignore[arg-type]
    meta.update(changes.pop("meta", {}))  # type: ignore[arg-type]
    spec["meta"] = meta
    spec.update(changes)
    return spec


def main() -> None:
    cases, broken = HERE / "cases", HERE / "broken"
    for d in (cases, broken):
        shutil.rmtree(d, ignore_errors=True)
        d.mkdir()

    for case_id, spec in GOOD.items():
        write_case(cases, case_id, spec)

    write_case(broken, "BR-bad-enum", variant("FX-001", meta={"outcome": "won"}))
    write_case(broken, "BR-no-pdf", variant("FX-001"), pdf=False)
    write_case(
        broken,
        "BR-bad-citation",
        variant("FX-002", meta={"citations": [{"text": "(2012) 1 SCC 656", "kind": "case"}]}),
    )
    write_case(
        broken,
        "BR-sensitive",
        variant(
            "FX-001",
            en=str(GOOD["FX-001"]["en"]).replace(
                "Sections 420 and 406 IPC", "Section 376 IPC and the POCSO Act"
            ),
        ),
    )
    write_case(
        broken,
        "BR-duplicate-para",
        variant("FX-002", en=str(GOOD["FX-002"]["en"]).replace("[3]", "[2]")),
    )
    missing = broken / "BR-missing-meta"
    missing.mkdir()
    (missing / "text.en.md").write_text("[1] Text without metadata.\n", encoding="utf-8")
    (missing / "source.pdf").write_bytes(PDF)


if __name__ == "__main__":
    main()
