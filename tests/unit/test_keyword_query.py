from ecourts_rag.retrieval.search import keyword_query


def test_stopwords_dropped_and_ored():
    assert keyword_query("What did the court say about bail?") == "say | bail"


def test_no_content_words():
    assert keyword_query("what is the") is None


def test_only_word_characters_reach_tsquery():
    q = keyword_query("bail' & (drop) | table; --")
    assert q == "bail | drop | table"


def test_unicode_words_kept():
    assert keyword_query("वॉशिंग मशीन की क्षतिपूर्ति") is not None


def test_hindi_words_stay_whole():
    # Regression: Python's \w splits on vowel signs; Postgres does not.
    assert keyword_query("वॉशिंग मशीन की क्षतिपूर्ति") == "वॉशिंग | मशीन | क्षतिपूर्ति"


def test_word_tokens_match_postgres_simple_parser():
    from ecourts_rag.text import word_tokens

    assert word_tokens("वॉशिंग मशीन, Rs. 25,000") == ["वॉशिंग", "मशीन", "Rs", "25", "000"]
