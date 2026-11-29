from ecourts_rag.ingest.paragraphs import parse_paragraphs


def test_markers_and_preamble():
    p = parse_paragraphs("HEADER LINE\nSecond line\n\n[1] First.\n\n[2] Second\ncontinues.\n")
    assert p.paragraphs == {0: "HEADER LINE\nSecond line", 1: "First.", 2: "Second\ncontinues."}
    assert p.errors == [] and p.warnings == []


def test_duplicate_number_is_an_error():
    p = parse_paragraphs("[1] a\n[2] b\n[2] c\n")
    assert "duplicate paragraph number [2]" in p.errors
    assert p.paragraphs[2] == "b"


def test_out_of_order_is_an_error():
    p = parse_paragraphs("[1] a\n[3] b\n[2] c\n")
    assert any("out of order" in e for e in p.errors)


def test_gap_is_a_warning_not_an_error():
    p = parse_paragraphs("[1] a\n[4] b\n")
    assert p.errors == []
    assert any("gap" in w for w in p.warnings)


def test_empty_paragraph_is_an_error():
    p = parse_paragraphs("[1] a\n[2]\n[3] c\n")
    assert "paragraph [2] is empty" in p.errors


def test_no_markers_numbers_blocks_with_warning():
    p = parse_paragraphs("First block.\n\nSecond block.\n")
    assert p.paragraphs == {1: "First block.", 2: "Second block."}
    assert p.warnings


def test_marker_must_start_a_line():
    p = parse_paragraphs("[1] See note [2] in the text.\n")
    assert list(p.paragraphs) == [1]
