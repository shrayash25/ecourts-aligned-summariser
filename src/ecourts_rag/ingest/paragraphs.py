"""Paragraph parsing (R2).

A text file holds one paragraph per block, each starting with "[n]". Text before the first
marker (the cause title, court header) becomes paragraph 0. If a file has no markers at all,
blank-line-separated blocks are numbered from 1 and a warning is reported.
"""

import re
from dataclasses import dataclass

MARKER_RE = re.compile(r"^\s*\[(\d{1,5})\]\s?", re.MULTILINE)


@dataclass(frozen=True)
class ParsedText:
    paragraphs: dict[int, str]
    errors: list[str]
    warnings: list[str]


def _clean(text: str) -> str:
    return re.sub(r"[ \t]+", " ", re.sub(r"\s*\n\s*", "\n", text)).strip()


def parse_paragraphs(text: str) -> ParsedText:
    errors: list[str] = []
    warnings: list[str] = []
    paragraphs: dict[int, str] = {}

    matches = list(MARKER_RE.finditer(text))
    if not matches:
        blocks = [b for b in re.split(r"\n\s*\n", text) if b.strip()]
        warnings.append("no [n] paragraph markers; numbered blank-line blocks from 1")
        return ParsedText({i + 1: _clean(b) for i, b in enumerate(blocks)}, errors, warnings)

    preamble = _clean(text[: matches[0].start()])
    if preamble:
        paragraphs[0] = preamble

    last = 0
    for i, m in enumerate(matches):
        n = int(m.group(1))
        end = matches[i + 1].start() if i + 1 < len(matches) else len(text)
        body = _clean(text[m.end() : end])
        if n in paragraphs:
            errors.append(f"duplicate paragraph number [{n}]")
            continue
        if n <= last:
            errors.append(f"paragraph [{n}] is out of order (after [{last}])")
        if n > last + 1 and last > 0:
            warnings.append(f"gap in numbering: [{last}] is followed by [{n}]")
        if not body:
            errors.append(f"paragraph [{n}] is empty")
        paragraphs[n] = body
        last = max(last, n)

    return ParsedText(paragraphs, errors, warnings)
