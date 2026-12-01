from ecourts_rag.retrieval.search import keyword_query


def test_stopwords_dropped_and_ored():
    assert keyword_query("What did the court say about bail?") == "say | bail"


def test_no_content_words():
    assert keyword_query("what is the") is None


def test_only_word_characters_reach_tsquery():
    q = keyword_query("bail' & (drop) | table; --")
    assert q == "bail | drop | table"


def test_word_tokens_match_postgres_parser():
    from ecourts_rag.text import word_tokens

    assert word_tokens("Rs. 25,000 under Section 35(1)(a)") == [
        "Rs",
        "25",
        "000",
        "under",
        "Section",
        "35",
        "1",
        "a",
    ]


def test_question_filler_dropped_so_party_names_count():
    assert (
        keyword_query("Can you tell me about the Sugirtha vs Gowtham case?") == "sugirtha | gowtham"
    )
    assert keyword_query("summarise this judgment") is None
