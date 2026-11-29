"""Paragraph-bounded chunks (R5).

A chunk is one paragraph, or a run of adjacent short paragraphs, never more than one case.
Short paragraphs (under min_words) are merged with the next one until the chunk reaches
min_words, as long as it stays under max_words. A long paragraph is never split, so a
citation always points at whole paragraphs.
"""

from dataclasses import dataclass

from ecourts_rag.ingest.loader import ParagraphData

CHUNKER_VERSION = "v1"


@dataclass(frozen=True)
class ChunkData:
    chunk_id: str
    case_id: str
    para_from: int
    para_to: int
    text_en: str
    text_orig: str | None


def chunk_id(case_id: str, para_from: int, para_to: int) -> str:
    rng = f"{para_from}" if para_from == para_to else f"{para_from}-{para_to}"
    return f"{case_id}#p{rng}"


def _words(text: str) -> int:
    return len(text.split())


def _render(paras: list[ParagraphData], attr: str) -> str | None:
    parts = [getattr(p, attr) for p in paras]
    if all(t is None for t in parts):
        return None
    return "\n\n".join(f"[{p.n}] {t}" for p, t in zip(paras, parts, strict=True) if t)


def make_chunks(
    case_id: str, paragraphs: list[ParagraphData], *, min_words: int, max_words: int
) -> list[ChunkData]:
    groups: list[list[ParagraphData]] = []
    current: list[ParagraphData] = []
    size = 0
    for p in paragraphs:
        w = _words(p.text_en)
        if current and (size >= min_words or size + w > max_words):
            groups.append(current)
            current, size = [], 0
        current.append(p)
        size += w
    if current:
        groups.append(current)

    return [
        ChunkData(
            chunk_id=chunk_id(case_id, g[0].n, g[-1].n),
            case_id=case_id,
            para_from=g[0].n,
            para_to=g[-1].n,
            text_en=_render(g, "text_en") or "",
            text_orig=_render(g, "text_orig"),
        )
        for g in groups
    ]
