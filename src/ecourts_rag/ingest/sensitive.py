"""Sensitive-content screen (R9).

Indian law bars publishing the identity of victims of sexual offences (IPC 228A / BNS 72,
POCSO s.23) and of children in conflict with the law (JJ Act s.74). Public judgments are
meant to mask these names, but not all do. This screen flags cases that look like they fall
under those laws. A flagged case loads only if its metadata says `sensitive_screen: true`,
meaning the documents workstream checked that names are masked.

This is a safety net based on keywords. It does not prove that a case is safe.
"""

import re

from ecourts_rag.ingest.citations import extract_references

_TEXT_MARKERS = re.compile(
    r"\b(?:POCSO|Protection of Children from Sexual Offences|Juvenile Justice|"
    r"child(?:ren)? in conflict with (?:the )?law|juvenile in conflict|prosecutrix|"
    r"victim girl|minor victim|rape[ds]?)\b|"
    r"पॉक्सो|लैंगिक अपराधों से बालकों|पीड़िता|किशोर न्याय|बलात्कार",
    re.IGNORECASE,
)

_IPC_SEXUAL = re.compile(r"^section (376[a-e]{0,2}|354[a-d]?|228a)(\(|$| )")
_BNS_SEXUAL = re.compile(r"^section (6[3-9]|7[0-2]|7[4-9])(\(|$| )")


def sensitive_markers(texts: list[str]) -> list[str]:
    """Return the markers found (empty if none)."""
    found: list[str] = []
    for text in texts:
        found.extend(m.group(0) for m in _TEXT_MARKERS.finditer(text))
        for ref in extract_references(text, regional=True):
            if ref.kind != "section":
                continue
            n = ref.normalised
            if (_IPC_SEXUAL.match(n) and not n.endswith((" bns", " crpc", " cpc"))) or (
                _BNS_SEXUAL.match(n) and n.endswith(" bns")
            ):
                found.append(n)
    return sorted(set(found), key=str.lower)
