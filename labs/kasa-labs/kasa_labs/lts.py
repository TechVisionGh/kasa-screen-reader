"""Pronunciation of words that are not in the dictionary.

First choice: split the word into dictionary words (names and joined words are common on screens). Otherwise the
letter rules below, a compact rule set in the spirit of the Naval Research Laboratory rules (Elovitz et al. 1976):
each rule is (left context, letters, right context, phonemes), tried in order, longest letters first.
"""
import re
from functools import lru_cache
from typing import List

# Context classes: '#' one or more vowels, ':' zero or more consonants, '^' one consonant, '+' front vowel (e,i,y),
# ' ' word edge. Kept small; the dictionary covers most words.
_V = "aeiouy"
RULES = {
    "a": [("", "a", " ", "AX0"), (" ", "are", " ", "AA1 R"), ("", "ar", "", "AA1 R"), ("", "air", "", "EH1 R"),
          ("", "ai", "", "EY1"), ("", "ay", "", "EY1"), ("", "au", "", "AO1"), ("", "aw", "", "AO1"),
          ("", "al", "l", "AO1 L"), ("", "a", "^e ", "EY1"), ("", "a", "", "AE1")],
    "b": [("", "bb", "", "B"), ("", "b", "", "B")],
    "c": [("", "ch", "", "CH"), ("", "ck", "", "K"), ("", "c", "+", "S"), ("", "cc", "", "K"), ("", "c", "", "K")],
    "d": [("", "dd", "", "D"), ("", "d", "", "D")],
    "e": [("#:", "e", " ", ""), ("", "ee", "", "IY1"), ("", "ea", "", "IY1"), ("", "er", "", "ER0"),
          ("", "ew", "", "UW1"), ("", "ei", "", "EY1"), ("", "ey", " ", "IY0"), ("", "e", "^e ", "IY1"),
          ("", "e", "", "EH1")],
    "f": [("", "ff", "", "F"), ("", "f", "", "F")],
    "g": [("", "gh", "", ""), ("", "gg", "", "G"), ("", "g", "+", "JH"), ("", "g", "", "G")],
    "h": [("", "h", "", "HH")],
    "i": [("", "igh", "", "AY1"), ("", "ie", " ", "AY1"), ("", "ing", " ", "IH0 NG"), ("", "ir", "", "ER1"),
          ("", "i", "^e ", "AY1"), ("", "i", "", "IH1")],
    "j": [("", "j", "", "JH")],
    "k": [(" ", "kn", "", "N"), ("", "k", "", "K")],
    "l": [("", "ll", "", "L"), ("", "l", "", "L")],
    "m": [("", "mm", "", "M"), ("", "m", "", "M")],
    "n": [("", "ng", "", "NG"), ("", "nn", "", "N"), ("", "n", "", "N")],
    "o": [("", "oo", "", "UW1"), ("", "ou", "", "AW1"), ("", "ow", " ", "OW1"), ("", "ow", "", "AW1"),
          ("", "oi", "", "OY1"), ("", "oy", "", "OY1"), ("", "oa", "", "OW1"), ("", "or", "", "AO1 R"),
          ("", "o", " ", "OW1"), ("", "o", "^e ", "OW1"), ("", "o", "", "AA1")],
    "p": [("", "ph", "", "F"), ("", "pp", "", "P"), ("", "p", "", "P")],
    "q": [("", "qu", "", "K W"), ("", "q", "", "K")],
    "r": [("", "rr", "", "R"), ("", "r", "", "R")],
    "s": [("", "sh", "", "SH"), ("", "ss", "", "S"), ("#", "s", "#", "Z"), ("", "s", "", "S")],
    "t": [("", "tion", "", "SH AX0 N"), ("", "th", "", "TH"), ("", "tt", "", "T"), ("", "t", "", "T")],
    "u": [("", "ur", "", "ER1"), ("", "u", "^e ", "UW1"), ("", "u", "", "AH1")],
    "v": [("", "v", "", "V")],
    "w": [("", "wh", "", "W"), (" ", "wr", "", "R"), ("", "w", "", "W")],
    "x": [(" ", "x", "", "Z"), ("", "x", "", "K S")],
    "y": [(" ", "y", "", "Y"), ("", "y", " ", "IY0"), ("", "y", "", "IH1")],
    "z": [("", "zz", "", "Z"), ("", "z", "", "Z")],
}


def _matches(ctx: str, text: str, pos: int, left: bool) -> bool:
    """Context patterns read away from the letters: left contexts right-to-left."""
    i = pos
    for ch in (reversed(ctx) if left else ctx):
        step = -1 if left else 1
        if ch == " ":
            if 0 <= i < len(text) and text[i] != " ":
                return False
        elif ch == "#":
            if not (0 <= i < len(text) and text[i] in _V):
                return False
            while 0 <= i + step < len(text) and text[i + step] in _V:
                i += step
        elif ch == ":":
            while 0 <= i < len(text) and text[i].isalpha() and text[i] not in _V:
                i += step
            continue
        elif ch == "^":
            if not (0 <= i < len(text) and text[i].isalpha() and text[i] not in _V):
                return False
        elif ch == "+":
            if not (0 <= i < len(text) and text[i] in "eiy"):
                return False
        else:
            if not (0 <= i < len(text) and text[i] == ch):
                return False
        i += step
    return True


def rules(word: str) -> List[str]:
    text = " " + word + " "
    out, i, stressed = [], 1, False
    while i < len(text) - 1:
        ch = text[i]
        for left, letters, right, phones in RULES.get(ch, []):
            if text.startswith(letters, i) and _matches(left, text, i - 1, True) \
                    and _matches(right, text, i + len(letters), False):
                for p in phones.split():
                    if p[-1] == "1":  # one primary stress per word, on the first full vowel
                        p = p if not stressed else p[:-1] + "0"
                        stressed = True
                    out.append(p)
                i += len(letters)
                break
        else:
            i += 1
    return out


@lru_cache(maxsize=5000)
def letter_to_sound(word: str) -> List[str]:
    from .text import _lexicon, LETTERS
    lex = _lexicon()
    word = re.sub(r"[^a-z]", "", word.lower())
    if not word:
        return []
    if len(word) == 1:
        return lex[LETTERS[word].split()[0]][0] if LETTERS[word] in lex else rules(word)
    # Split into dictionary words, longest first (at least 3 letters each).
    best = None
    for cut in range(len(word) - 3, 2, -1):
        head, tail = word[:cut], word[cut:]
        if head in lex:
            rest = lex[tail][0] if tail in lex else (letter_to_sound(tail) if len(tail) >= 3 else None)
            if rest:
                best = list(lex[head][0]) + [p if p[-1] != "1" else p[:-1] + "2" for p in rest]
                break
    if best:
        return best
    if not re.search(f"[{_V}]", word):  # no vowels: an abbreviation, spell it
        out = []
        for ch in word:
            out += lex[LETTERS[ch].split()[-1]][0] if LETTERS[ch].split()[-1] in lex else []
        return out
    return rules(word)
