import pytest

from ecourts_rag.ingest.citations import (
    ascii_digits,
    extract_references,
    missing_in_translation,
)


def norms(text: str, regional: bool = False) -> set[str]:
    return {r.normalised for r in extract_references(text, regional=regional)}


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("AIR 1978 SC 597", "air 1978 sc 597"),
        ("A.I.R. 1978 SC 597", "air 1978 sc 597"),
        ("(2012) 1 SCC 656", "scc 2012 1 656"),
        ("2021 SCC OnLine SC 345", "scc online 2021 sc 345"),
        ("[1950] 1 SCR 88", "scr 1950 1 88"),
        ("2023 INSC 512", "neutral 2023 insc 512"),
        ("2022:DHC:1234", "neutral 2022 dhc 1234"),
        ("Article 21", "article 21"),
        ("Art. 14", "article 14"),
        ("Section 439 of the Code of Criminal Procedure", "section 439 crpc"),
        ("u/s 138 N.I. Act", "section 138 ni act"),
        ("s. 302 IPC", "section 302 ipc"),
        (
            "Section 35(1)(a) of the Consumer Protection Act, 2019",
            "section 35(1)(a) consumer protection act",
        ),
    ],
)
def test_single_reference(text: str, expected: str):
    assert expected in norms(text)


def test_section_list_shares_the_act():
    assert {"section 302 ipc", "section 34 ipc"} <= norms("under Sections 302 and 34 IPC")


def test_articles_list():
    assert {"article 19(1)(g)", "article 21"} <= norms("Articles 19(1)(g) and 21")


def test_case_name_drops_leading_sentence_word():
    assert "maneka gandhi v union of india" in norms("In Maneka Gandhi v. Union of India, it")


def test_scc_is_not_also_read_as_another_kind():
    refs = extract_references("(1978) 1 SCC 248")
    assert [r.kind for r in refs] == ["scc"]


def test_duplicates_collapse():
    refs = extract_references("Article 21 ... Article 21")
    assert len([r for r in refs if r.normalised == "article 21"]) == 1


def test_devanagari_digits():
    assert ascii_digits("धारा ३५") == "धारा 35"
    assert "section 35" in norms("धारा ३५ के अंतर्गत", regional=True)


def test_regional_words_only_in_regional_mode():
    assert "section 420" not in norms("धारा 420")
    assert "section 420" in norms("धारा 420", regional=True)


def test_key_drops_act_name():
    (ref,) = [r for r in extract_references("Section 420 IPC") if r.kind == "section"]
    assert ref.key == "section 420"


def test_missing_in_translation_finds_dropped_reference():
    missing = missing_in_translation("धारा 420 और धारा 406 के अंतर्गत", "under Section 406 IPC")
    assert [r.key for r in missing] == ["section 420"]


def test_missing_in_translation_ignores_case_names():
    assert missing_in_translation("Ram v. Shyam मामले में", "in the matter of Ram and Shyam") == []


def test_latin_citations_in_regional_text_are_checked():
    missing = missing_in_translation("AIR 1978 SC 597 के अनुसार", "according to the precedent")
    assert [r.key for r in missing] == ["air 1978 sc 597"]
