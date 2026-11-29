import numpy as np

from ecourts_rag.config import EMBEDDING_DIM
from ecourts_rag.etl.embedder import HashingEmbedder


def test_shape_norm_and_determinism():
    e = HashingEmbedder()
    a = e.embed_documents(["bail granted to the appellant", "bail granted to the appellant"])
    assert a.shape == (2, EMBEDDING_DIM)
    assert np.allclose(np.linalg.norm(a, axis=1), 1.0)
    assert np.array_equal(a[0], a[1])


def test_shared_words_are_closer():
    e = HashingEmbedder()
    q, near, far = e.embed_documents(
        ["bail for the accused", "the accused was granted bail", "registered sale deed of property"]
    )
    assert float(q @ near) > float(q @ far)


def test_empty_text_is_zero_vector():
    assert not HashingEmbedder().embed_documents([""]).any()


def test_query_matches_document_embedding():
    e = HashingEmbedder()
    assert np.array_equal(e.embed_query("bail"), e.embed_documents(["bail"])[0])
