"""Word tokens that work for Indian scripts.

Python's `\\w` does not match combining marks, so it splits "वॉशिंग" into fragments. Indian
scripts write most vowels as combining marks. Here a word is a run of letters, digits and
combining marks, which matches how Postgres's 'simple' parser splits the same text.
"""

import unicodedata


def _is_word_char(ch: str) -> bool:
    return ch.isalnum() or unicodedata.category(ch).startswith("M")


def word_tokens(text: str) -> list[str]:
    tokens: list[str] = []
    current: list[str] = []
    for ch in text:
        if _is_word_char(ch):
            current.append(ch)
        elif current:
            tokens.append("".join(current))
            current = []
    if current:
        tokens.append("".join(current))
    return tokens
