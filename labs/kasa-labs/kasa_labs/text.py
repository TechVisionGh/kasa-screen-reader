"""English text to phrases of words, and words to phonemes with stress."""
import re
from functools import lru_cache
from typing import List, Tuple

ONES = "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen " \
       "seventeen eighteen nineteen".split()
TENS = "_ _ twenty thirty forty fifty sixty seventy eighty ninety".split()
SCALES = [(10 ** 12, "trillion"), (10 ** 9, "billion"), (10 ** 6, "million"), (1000, "thousand"), (100, "hundred")]
LETTERS = {"a": "ey", "b": "bee", "c": "see", "d": "dee", "e": "ee", "f": "eff", "g": "jee", "h": "aitch", "i": "eye",
           "j": "jay", "k": "kay", "l": "el", "m": "em", "n": "en", "o": "oh", "p": "pee", "q": "cue", "r": "ar",
           "s": "ess", "t": "tee", "u": "you", "v": "vee", "w": "double you", "x": "ex", "y": "why", "z": "zee"}
SYMBOLS = {"&": "and", "%": "percent", "@": "at", "+": "plus", "=": "equals", "$": "dollars", "#": "number"}


def number_words(n: int) -> str:
    if n < 20:
        return ONES[n]
    if n < 100:
        return TENS[n // 10] + ("" if n % 10 == 0 else " " + ONES[n % 10])
    for value, name in SCALES:
        if n >= value:
            head, rest = divmod(n, value)
            return number_words(head) + " " + name + ("" if rest == 0 else " " + number_words(rest))
    return str(n)


def normalize(text: str) -> str:
    text = text.replace("\u2019", "'").replace("\u2018", "'")
    for sym, word in SYMBOLS.items():
        text = text.replace(sym, f" {word} ")
    def digits(m):
        s = m.group(0).replace(",", "")
        if "." in s:
            whole, frac = s.split(".", 1)
            return number_words(int(whole or 0)) + " point " + " ".join(ONES[int(d)] for d in frac)
        if len(s) > 15:
            return " ".join(ONES[int(d)] for d in s)
        return number_words(int(s))
    return re.sub(r"\d[\d,]*(?:\.\d+)?", lambda m: " " + digits(m) + " ", text)


def phrases(text: str) -> List[Tuple[List[str], str]]:
    """Split into phrases: (words, ending) where ending is ',', '.', '?' or '!'."""
    out, words = [], []
    for tok in re.findall(r"[A-Za-z']+|[.,;:!?]", normalize(text)):
        if tok in ".,;:!?":
            if words:
                out.append((words, "," if tok in ",;:" else tok))
                words = []
        else:
            words.append(tok.lower().strip("'"))
    if words:
        out.append((words, "."))
    return out


@lru_cache(maxsize=1)
def _lexicon():
    """The CMU Pronouncing Dictionary (BSD licence, data/CMUDICT_LICENSE.txt), first pronunciation of each word.
    Returns word -> [[phonemes]] like the cmudict package did."""
    import gzip, os
    path = os.path.join(os.path.dirname(__file__), "data", "lexicon.txt.gz")
    lex = {}
    with gzip.open(path, "rt", encoding="utf-8") as f:
        for line in f:
            w, _, ph = line.rstrip("\n").partition(" ")
            lex[w] = [ph.split()]
    return lex


@lru_cache(maxsize=20000)
def pronounce(word: str) -> Tuple[str, ...]:
    """Phonemes with stress digits on vowels, e.g. ('HH', 'AH0', 'L', 'OW1')."""
    lex = _lexicon()
    if word in lex:
        return tuple(lex[word][0])
    from .lts import letter_to_sound
    return tuple(letter_to_sound(word))
