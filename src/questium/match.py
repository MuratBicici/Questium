"""How well a text answers what was typed. Turkish letters fold to plain ones, so "gunes" finds "Güneş"."""

import re

_FOLD = str.maketrans({"ı": "i", "İ": "i", "ş": "s", "Ş": "s", "ğ": "g", "Ğ": "g", "ç": "c", "Ç": "c", "ö": "o", "Ö": "o",
                       "ü": "u", "Ü": "u", "â": "a", "î": "i", "û": "u", "̇": None})
_WORDS = re.compile(r"[\s\-_.()&+/\\:]+")


def fold(text: str) -> str:
    return text.translate(_FOLD).lower()


def score(typed: str, text: str) -> float:
    """Both folded. 0: no match, 100: the same."""
    if not typed or not text:
        return 0
    if text == typed:
        return 100
    if text.startswith(typed):
        return 92 - min(10, (len(text) - len(typed)) * 0.25)
    words = _WORDS.split(text)
    if any(w.startswith(typed) for w in words):
        return 80 - min(10, len(text) * 0.1)
    if f" {typed}" in text:
        return 78
    if len(typed) >= 2 and "".join(w[0] for w in words if w).startswith(typed):  # vsc -> visual studio code
        return 72
    if typed in text:
        return 60 - min(10, text.index(typed) * 0.3)
    parts = typed.split()
    if len(parts) > 1:
        each = [score(p, text) for p in parts]
        return min(each) * 0.92 if all(each) else 0
    if len(typed) >= 3:  # the letters in order, with gaps
        i = start = text.find(typed[0])
        if i < 0:
            return 0
        for letter in typed[1:]:
            i = text.find(letter, i + 1)
            if i < 0:
                return 0
        gaps = i - start + 1 - len(typed)
        return max(0, 40 - gaps * 2.5)
    return 0
