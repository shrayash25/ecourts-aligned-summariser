from ecourts_rag.etl.chunker import chunk_id, make_chunks
from ecourts_rag.ingest.loader import ParagraphData


def para(n: int, words: int, orig: bool = False) -> ParagraphData:
    text = " ".join(f"w{n}_{i}" for i in range(words))
    return ParagraphData(n, text, f"o{n}" if orig else None, [], [])


def test_short_paragraphs_merge_until_min():
    chunks = make_chunks(
        "C", [para(1, 10), para(2, 10), para(3, 30), para(4, 50)], min_words=40, max_words=350
    )
    assert [(c.para_from, c.para_to) for c in chunks] == [(1, 3), (4, 4)]


def test_max_words_is_respected_when_merging():
    chunks = make_chunks("C", [para(1, 30), para(2, 30)], min_words=40, max_words=50)
    assert [(c.para_from, c.para_to) for c in chunks] == [(1, 1), (2, 2)]


def test_long_paragraph_is_never_split():
    chunks = make_chunks("C", [para(1, 500)], min_words=40, max_words=350)
    assert [(c.para_from, c.para_to) for c in chunks] == [(1, 1)]


def test_text_keeps_paragraph_markers_and_original():
    (c,) = make_chunks(
        "C", [para(1, 5, orig=True), para(2, 5, orig=True)], min_words=40, max_words=350
    )
    assert c.text_en.startswith("[1] ") and "\n\n[2] " in c.text_en
    assert c.text_orig == "[1] o1\n\n[2] o2"


def test_english_only_chunk_has_no_original():
    (c,) = make_chunks("C", [para(1, 5)], min_words=40, max_words=350)
    assert c.text_orig is None


def test_chunk_ids():
    assert chunk_id("C-1", 4, 4) == "C-1#p4"
    assert chunk_id("C-1", 2, 5) == "C-1#p2-5"
