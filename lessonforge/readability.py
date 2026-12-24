"""Flesch-Kincaid grade level with a small rule-based syllable counter (no external deps)."""
from __future__ import annotations

import re

_WORD_RE = re.compile(r"[A-Za-z]+(?:'[A-Za-z]+)?")
_SENT_RE = re.compile(r"[.!?]+")


def count_syllables(word: str) -> int:
    w = word.lower()
    if len(w) <= 3:
        return 1
    w = re.sub(r"(?:[^laeiouy]es|ed|[^laeiouy]e)$", "", w)
    w = re.sub(r"^y", "", w)
    groups = re.findall(r"[aeiouy]{1,2}", w)
    return max(1, len(groups))


def text_stats(text: str) -> dict[str, float]:
    words = _WORD_RE.findall(text)
    sentences = [s for s in _SENT_RE.split(text) if _WORD_RE.search(s)]
    n_words = len(words)
    n_sent = max(1, len(sentences))
    syll = sum(count_syllables(w) for w in words)
    return {"words": n_words, "sentences": n_sent, "syllables": syll}


def fk_grade(text: str) -> float:
    s = text_stats(text)
    if s["words"] == 0:
        return 0.0
    grade = 0.39 * (s["words"] / s["sentences"]) + 11.8 * (s["syllables"] / s["words"]) - 15.59
    return round(grade, 2)
