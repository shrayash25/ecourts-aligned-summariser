import pytest

from ecourts_rag.ingest.citations import citation_found_in, extract_references


def norms(text: str) -> set[str]:
    return {r.normalised for r in extract_references(text)}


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


def test_key_drops_act_name():
    (ref,) = [r for r in extract_references("Section 420 IPC") if r.kind == "section"]
    assert ref.key == "section 420"


@pytest.mark.parametrize(
    ("listed", "paragraph"),
    [
        ("Section 439 CrPC", "bail under Section 439 of the Code of Criminal Procedure"),
        ("s. 439 Cr.P.C.", "bail under Section 439 CrPC"),
        ("AIR 1978 SC 597", "relied on Maneka Gandhi, A.I.R. 1978 SC 597, which"),
        ("Article 21", "the right under Article 21 of the Constitution"),
        ("Sections 302 and 34 IPC", "convicted under Section 302 IPC read with Section 34 IPC"),
        ("Order XXXIX Rule 1 CPC", "an application under order xxxix rule 1 cpc was filed"),
    ],
)
def test_listed_citation_found(listed: str, paragraph: str):
    assert citation_found_in(listed, paragraph)


@pytest.mark.parametrize(
    ("listed", "paragraph"),
    [
        ("Section 420 IPC", "charged under Section 42 IPC"),  # digit lost in translation
        ("AIR 1978 SC 597", "AIR 1978 SC 59"),
        ("Sections 302 and 34 IPC", "convicted under Section 302 IPC"),  # one of two missing
        ("Order XXXIX Rule 1 CPC", "an application for injunction"),
    ],
)
def test_listed_citation_missing(listed: str, paragraph: str):
    assert not citation_found_in(listed, paragraph)
