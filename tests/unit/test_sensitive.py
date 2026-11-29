from ecourts_rag.ingest.sensitive import sensitive_markers


def test_pocso_and_376_flagged():
    assert sensitive_markers(["charged under Section 376 IPC and the POCSO Act"]) == [
        "POCSO",
        "section 376 ipc",
    ]


def test_hindi_marker():
    assert sensitive_markers(["पीड़िता का बयान"]) == ["पीड़िता"]


def test_word_boundaries():
    assert sensitive_markers(["the grape harvest and the drapery shop"]) == []


def test_bns_section_only_with_bns_act():
    assert sensitive_markers(["Section 64 BNS"]) == ["section 64 bns"]
    assert sensitive_markers(["Section 64 of the Evidence Act"]) == []


def test_ordinary_case_not_flagged():
    assert sensitive_markers(["Sections 420 and 406 IPC; bail under Section 439 CrPC"]) == []
