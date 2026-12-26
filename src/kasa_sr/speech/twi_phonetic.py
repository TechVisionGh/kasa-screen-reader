"""KTPE, the Kasa Twi Phonetic Engine: turns written Twi (with English words mixed in) into the IPA symbols the
AfriSpeech Africa-TTS voice speaks from.

Why Kasa has its own: the voice reads pronunciation symbols, not spelling, and the pronunciation step that came
with it reads Twi letter by letter and sends English words through the Twi rules ("Microsoft" became
"mit͡ʃɾosoft"). See docs/TWI_PRONUNCIATION_AUDIT.md. AfriSpeech's own text frontend is proprietary, so this is
Kasa's own code. Its symbol conventions follow africa-g2p 0.4.2 (Apache-2.0, AfriSpeech), because the voice
learned Twi from symbols written that way: straying far from them gives the voice sequences it never heard.

What KTPE does, in order, for each piece of text:

1. Cleans the text: NFC, curly quotes, the open-o and open-e look-alikes people type (3 for ɛ, c for ɔ are NOT
   guessed: too risky), numbers and short capitals (PDF, USB) to English words.
2. Decides, word by word, whether a word is Twi or English. ɛ and ɔ always mean Twi; c, j, q, v, x and z
   always mean English; a common Twi word (or one of Kasa's own Twi words) is Twi unless it is also English
   ("me", "no", "to"), and such words, like short English-looking ones, take the language of the words
   around them, Twi when it is a tie.
3. Twi words: longest-match spelling (ky, gy, hy, ny, kw, hw, tw, dw, nw, ng), r as a tap, a nasal before p, b
   or m said as m and before k, g or w said as ŋ, tone marks taken off (the voice was trained without tone).
4. English words: the CMU Pronouncing Dictionary (BSD licence) in the same IPA style the voice learned
   English from; a word not in it is read with the Twi rules, as before.
5. Every symbol is checked against the voice's own list; anything it does not know is left out instead of
   being sent as noise.

Speed: a sentence takes well under a millisecond, so this costs nothing next to building the speech.
"""

from __future__ import annotations

import gzip
import re
import unicodedata
from functools import lru_cache
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

# ----------------------------------------------------------------------------------------------- Twi spelling
#: Longest first. The values follow africa-g2p's Twi table (Apache-2.0), so the voice hears what it learned.
TWI_GRAPHEMES: Dict[str, str] = {
    "dw": "d͡ʑʷ", "gy": "d͡ʑ", "hw": "hʷ", "hy": "ç", "kw": "kʷ", "ky": "t͡ɕ", "nw": "ɲʷ", "ny": "ɲ",
    "tw": "t͡ɕʷ", "ng": "ŋ",
    "a": "a", "b": "b", "d": "d", "e": "e", "ɛ": "ɛ", "f": "f", "g": "ɡ", "h": "h", "i": "i", "k": "k",
    "l": "l", "m": "m", "n": "n", "o": "o", "ɔ": "ɔ", "p": "p", "r": "ɾ", "s": "s", "t": "t", "u": "u",
    "w": "w", "y": "j",
}
_LONGEST = max(len(key) for key in TWI_GRAPHEMES)
TWI_VOWELS = frozenset("aeɛioɔu")
#: Letters Twi spelling never uses: a word with one is English (or a name) for certain.
NOT_TWI = frozenset("cjqvxz")
#: Tone marks people may type (á, à, â, ǎ, ā): the voice has no Twi tone, so they are taken off for now.
_TONE_MARKS = frozenset("\u0301\u0300\u0302\u030c\u0304")

#: Common Twi words, and the Twi words in Kasa's own speech. They stay Twi even where the same spelling is an
#: English word ("me", "no", "to", "tie", "san"). Add to it freely: it only ever keeps a word in Twi.
TWI_COMMON = frozenset("""
a aa aane abɔ abofra adeɛ adwuma afe afei agye ahoɔden akwaaba akwan amanneɛ ampa ana anadwo anɔpa ansa ase
asɛm asɛnmmisa awiabere awo ba bae bata bɛ bɛba bi bio bisa biara bɔ bɔne bra bribi bu bue da daabi dabiara
dan de dɛ di didi dwene dwo dwom ɛ ɛha ɛhɔ ɛno ɛnnɛ ɛsɛ ɛyɛ fa fam fi firi fom fua gu gyae gye ha hɔ hu ho
hwɛ hwehwɛ kɔ kasa ka kakra kan kenkan kɛse ko krataa kyerɛ kyerɛw kyɛ kyɛw ma maadwo maaha maakye mɛ me
medaase meda mepa mfa mmienu mmiɛnsa mu na nanso nea nhyehyɛe nim nipa nkɔ nkra nkrataa nni no nso nsɛm nte
nti nyinaa nyɛ o obi ɔde ɔkwan ɔno pa pɛ pɛn sa saa san se sɛ sɛn so som sua ta tie te tena titiriw to tumi
twerɛ twɛn wɔ wo woa wobɛ wode wofi wohu wɔn wopɛ wu yɛ ye yi yie yɛn
""".split())

# ------------------------------------------------------------------------------------------------- English
#: CMU (ARPAbet) to IPA, in the espeak-like style the voice learned English from (ɚ, ɹ, eɪ, oʊ). Stress
#: matters only for AH and ER: unstressed AH is ə, stressed (1 or 2) AH is ʌ; unstressed ER is ɚ, stressed ER is ɜː.
_ARPABET = {
    "AA": "ɑː", "AE": "æ", "AO": "ɔː", "AW": "aʊ", "AY": "aɪ", "EH": "ɛ", "EY": "eɪ", "IH": "ɪ", "IY": "iː",
    "OW": "oʊ", "OY": "ɔɪ", "UH": "ʊ", "UW": "uː",
    "B": "b", "CH": "t͡ʃ", "D": "d", "DH": "ð", "F": "f", "G": "ɡ", "HH": "h", "JH": "d͡ʒ", "K": "k", "L": "l",
    "M": "m", "N": "n", "NG": "ŋ", "P": "p", "R": "ɹ", "S": "s", "SH": "ʃ", "T": "t", "TH": "θ", "V": "v",
    "W": "w", "Y": "j", "Z": "z", "ZH": "ʒ",
}
#: Letter names, for short capitals such as PDF or USB.
_LETTERS = {
    "a": "eɪ", "b": "biː", "c": "siː", "d": "diː", "e": "iː", "f": "ɛf", "g": "d͡ʒiː", "h": "eɪt͡ʃ", "i": "aɪ",
    "j": "d͡ʒeɪ", "k": "keɪ", "l": "ɛl", "m": "ɛm", "n": "ɛn", "o": "oʊ", "p": "piː", "q": "kjuː", "r": "ɑːɹ",
    "s": "ɛs", "t": "tiː", "u": "juː", "v": "viː", "w": "dʌbəljuː", "x": "ɛks", "y": "waɪ", "z": "ziː",
}
_ONES = ("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen "
         "seventeen eighteen nineteen").split()
_TENS = "_ _ twenty thirty forty fifty sixty seventy eighty ninety".split()


# Twi numbers, as taught by learnakan.com, Omniglot, Boston University's 200 Word Project, Harvard's ELIAS Akan
# course and Wikivoyage (they agree): 1 baako, 2 mmienu ... 25 aduonu num, 132 ɔha ne aduasa mmienu,
# 2000 mpem mmienu, a million ɔpepem. After a ten, a hundred or "ne", four and five are said nan and num.
_TWI_ONES = ("hwee baako mmienu mmiɛnsa ɛnan enum nsia nson nwɔtwe nkron").split()
_TWI_ONES_AFTER = ("hwee baako mmienu mmiɛnsa nan num nsia nson nwɔtwe nkron").split()
_TWI_TEENS = ("edu dubaako dumienu dumiɛnsa dunan dunum dunsia dunson dunwɔtwe dunkron").split()
_TWI_TENS = ("_ _ aduonu aduasa aduanan aduonum aduosia aduɔson aduɔwɔtwe aduɔkron").split()
_TWI_HUNDREDS = ("_ ɔha ahanu ahasa ahanan ahanum ahansia ahanson ahanwɔtwe ahankron").split()


def twi_number_words(number: int, after: bool = False) -> str:
    """A whole number in Twi words. ``after``: it follows a ten, a hundred or "ne" (4 is nan, 5 is num)."""
    if number < 0:
        return "mmeae " + twi_number_words(-number)
    if number < 10:
        return (_TWI_ONES_AFTER if after else _TWI_ONES)[number]
    if number < 20:
        return "du" if number == 10 and after else _TWI_TEENS[number - 10]
    if number < 100:
        tens, ones = divmod(number, 10)
        return _TWI_TENS[tens] + (" " + twi_number_words(ones, True) if ones else "")
    if number < 1000:
        hundreds, rest = divmod(number, 100)
        return _TWI_HUNDREDS[hundreds] + (" ne " + twi_number_words(rest, True) if rest else "")
    for size, one, many in ((10 ** 9, "ɔpepepem", "ɔpepepem"), (10 ** 6, "ɔpepem", "ɔpepem"),
                            (1000, "apem", "mpem")):
        if number >= size:
            high, rest = divmod(number, size)
            head = one if high == 1 else f"{many} {twi_number_words(high, True)}"  # mpem nan, mpem du
            return head + (" ne " + twi_number_words(rest, True) if rest else "")
    return str(number)


def arpabet_to_ipa(phones: Sequence[str]) -> str:
    out = []
    for phone in phones:
        base, stress = phone.rstrip("012"), phone[len(phone.rstrip("012")):]
        if base == "AH":
            out.append("ə" if stress == "0" else "ʌ")
        elif base == "ER":
            out.append("ɜː" if stress == "1" else "ɚ")
        else:
            out.append(_ARPABET.get(base, ""))
    return "".join(out)


def number_words(number: int) -> str:
    """An English number in words (Ghanaians say numbers in English in most Twi speech)."""
    if number < 0:
        return "minus " + number_words(-number)
    if number < 20:
        return _ONES[number]
    if number < 100:
        tens, ones = divmod(number, 10)
        return _TENS[tens] + (" " + _ONES[ones] if ones else "")
    for size, name in ((10 ** 9, "billion"), (10 ** 6, "million"), (1000, "thousand"), (100, "hundred")):
        if number >= size:
            high, rest = divmod(number, size)
            joiner = " and " if size == 100 and rest else " "
            return number_words(high) + " " + name + (joiner + number_words(rest) if rest else "")
    return str(number)


class EnglishLexicon:
    """English words to IPA, from a tab-separated file (word, ARPAbet), plain or gzip."""

    def __init__(self, entries: Optional[Dict[str, str]] = None) -> None:
        self._ipa: Dict[str, str] = dict(entries or {})

    @classmethod
    def load(cls, path: Path) -> "EnglishLexicon":
        opener = gzip.open if str(path).endswith(".gz") else open
        table: Dict[str, str] = {}
        with opener(path, "rt", encoding="utf-8") as source:
            for line in source:
                word, _, phones = line.rstrip("\n").partition("\t")
                if word and phones:
                    table[word] = arpabet_to_ipa(phones.split())
        return cls(table)

    def __contains__(self, word: str) -> bool:
        return word in self._ipa

    def ipa(self, word: str) -> Optional[str]:
        return self._ipa.get(word)


# -------------------------------------------------------------------------------------------------- engine
_WORD = re.compile(r"[^\W\d_]+(?:['’][^\W\d_]+)*|\d+(?:[.,]\d+)*|[.,!?;:]", re.UNICODE)


def strip_tone(text: str) -> str:
    """Tone marks off, ɛ and ɔ kept (they are letters, not marks)."""
    decomposed = unicodedata.normalize("NFD", text)
    return unicodedata.normalize("NFC", "".join(ch for ch in decomposed if ch not in _TONE_MARKS))


def twi_graphemes(word: str) -> List[str]:
    """Longest-match spelling units: "kyerɛw" is ky, e, r, ɛ, w."""
    units, i = [], 0
    while i < len(word):
        for size in range(min(_LONGEST, len(word) - i), 0, -1):
            piece = word[i:i + size]
            if piece in TWI_GRAPHEMES:
                units.append(piece)
                i += size
                break
        else:
            i += 1  # a letter Twi does not use (an apostrophe, a stray mark): skipped
    return units


def twi_word_ipa(word: str) -> str:
    """One Twi word to IPA (lower case, tone marks already off)."""
    units = twi_graphemes(word)
    out: List[str] = []
    for index, unit in enumerate(units):
        after = units[index + 1] if index + 1 < len(units) else ""
        sound = TWI_GRAPHEMES[unit]
        if unit == "n" and after[:1] in ("p", "b", "m"):
            sound = "m"                          # nnipa is fine, but mpɔtam: n before p, b, m is said m
        elif unit == "n" and (after[:1] in ("k", "g") or after == "w"):
            sound = "ŋ"                          # nkɔ, nkwa: n before k, g, w is said ŋ
        elif unit == "ng" and after[:1] in TWI_VOWELS:
            sound = "ŋɡ"                         # ngo (oil): a g is still heard before a vowel
        out.append(sound)
    return "".join(out)


class TwiPhonetic:
    """Text to the voice's symbols. ``vocab`` is the voice's token list (vocab.json keys); ``english`` the
    English lexicon. Both are optional, so the rules can be tested on their own."""

    def __init__(self, english: Optional[EnglishLexicon] = None, vocab: Optional[Iterable[str]] = None,
                 extra_twi: Iterable[str] = (), twi_numbers: bool = False) -> None:
        #: Say numbers in Twi (baako, mmienu...) instead of English (the Africa-TTS voices: owner, 26 December).
        self.twi_numbers = twi_numbers
        self.english = english or EnglishLexicon()
        self.symbols = frozenset("".join(vocab)) if vocab is not None else None
        self.twi_words = set(TWI_COMMON) | {strip_tone(w.casefold()) for w in extra_twi}
        #: Approved fixes from native speakers (twi_pronunciations.py): a phrase or word, lower case, to a Twi
        #: respelling or "ipa:" and symbols. They win over every rule.
        self.fixes: Dict[str, str] = {}

    # ---------------------------------------------------------------- deciding the language of each word
    def word_language(self, word: str) -> str:
        """"twi", "eng" or "?" (could be either: decided by its neighbours)."""
        low = strip_tone(word.casefold())
        if any(ch in "ɛɔ" for ch in low):
            return "twi"
        if any(ch in NOT_TWI for ch in low):
            return "eng"
        if low in self.twi_words:
            return "?" if low in self.english else "twi"   # "to", "me", "no": the neighbours decide
        if low in self.english:
            return "eng" if len(low) > 3 else "?"
        return "twi"

    def languages(self, words: Sequence[str]) -> List[str]:
        kinds = [self.word_language(w) for w in words]
        for i, kind in enumerate(kinds):
            if kind != "?":
                continue
            near = [k for k in kinds[max(0, i - 2):i] + kinds[i + 1:i + 3] if k != "?"]
            kinds[i] = "eng" if near and near.count("eng") > near.count("twi") else "twi"
        return kinds

    # ---------------------------------------------------------------------------------- the whole text
    def words(self, text: str) -> List[str]:
        """Text cut into words and punctuation, with numbers and short capitals written out in English."""
        text = unicodedata.normalize("NFC", text or "").replace("’", "'").replace("‘", "'")
        out: List[str] = []
        for match in _WORD.finditer(text):
            token = match.group(0)
            if token[0].isdigit() and self.twi_numbers:
                out.extend("\x01" + w for w in self._twi_number(token))
            elif token[0].isdigit():
                digits = token.replace(",", "")
                if re.fullmatch(r"\d{1,12}", digits):
                    out.extend(number_words(int(digits)).split())
                else:  # 2.5, 1.2.3: each part, with "point"
                    for n, part in enumerate(re.split(r"[.,]", token)):
                        if n:
                            out.append("point")
                        if part:
                            out.extend(number_words(int(part)).split() if len(part) < 13 else list(part))
            elif 2 <= len(token) <= 5 and token.isupper() and token.isascii():
                out.append("\x00" + token.casefold())  # spelled letter by letter, in English
            else:
                out.append(token)
        return out

    @staticmethod
    def _twi_number(token: str) -> List[str]:
        """Twi words for a number as written: 1,250 as a whole number; 2.5 with "pɔint"; a phone number or code
        (a leading 0, or 7 digits or more with no commas) digit by digit."""
        digits = token.replace(",", "")
        if re.fullmatch(r"\d+", digits):
            if (token.startswith("0") and len(token) > 1) or ("," not in token and len(digits) >= 7):
                return [_TWI_ONES[int(d)] if d != "0" else "hwee" for d in digits]
            return twi_number_words(int(digits)).split()
        words: List[str] = []
        for n, part in enumerate(re.split(r"[.,]", token)):
            if n:
                words.append("pɔint")
            if part:
                words.extend(TwiPhonetic._twi_number(part))
        return words

    def to_ipa(self, text: str) -> str:
        whole = " ".join((text or "").split()).casefold()
        fix = self.fixes.get(whole) or self.fixes.get(whole.rstrip(".?!"))
        if fix:
            if fix.startswith("ipa:"):
                result = self._known(fix[4:].strip())
                return result if not result or result[-1] in ".!?" else result + "."
            text = fix + (text.rstrip()[-1] if text.rstrip()[-1:] in ".?!" else "")
        tokens = self.words(text)
        words = [t for t in tokens if t[:1] not in ".,!?;:"]
        kinds_list = self.languages([w.lstrip("\x00\x01") for w in words])
        kinds_list = ["twi" if w.startswith("\x01") else k for w, k in zip(words, kinds_list)]
        kinds = iter(kinds_list)
        pieces: List[str] = []
        for token in tokens:
            if token[:1] in ".,!?;:":
                if pieces:
                    pieces[-1] += token
                continue
            kind = next(kinds)
            if token.startswith("\x00"):
                sound = "".join(_LETTERS.get(ch, "") for ch in token[1:])
            elif token.startswith("\x01"):
                sound = twi_word_ipa(token[1:])
            elif token.casefold() in self.fixes:
                fix = self.fixes[token.casefold()]
                sound = fix[4:].strip() if fix.startswith("ipa:") else " ".join(
                    twi_word_ipa(strip_tone(w.casefold())) for w in fix.split())
            else:
                low = strip_tone(token.casefold())
                sound = (self.english.ipa(low) if kind == "eng" else None) or twi_word_ipa(low)
            sound = self._known(sound)
            if sound:
                pieces.append(sound)
        result = " ".join(pieces).strip()
        if result and result[-1] not in ".!?":
            result += "."
        return result

    def _known(self, sound: str) -> str:
        if self.symbols is None:
            return sound
        return "".join(ch for ch in sound if ch in self.symbols)


@lru_cache(maxsize=1)
def _vocab_symbols(path: str) -> Tuple[str, ...]:
    import json
    with open(path, encoding="utf-8") as source:
        data = json.load(source)
    return tuple(data.keys() if isinstance(data, dict) else data)


def for_voice_folder(folder: Path, english: Optional[Path] = None, extra_twi: Iterable[str] = (),
                     twi_numbers: bool = True) -> TwiPhonetic:
    """KTPE set up for a downloaded voice folder (its vocab.json) and an English word file."""
    english_file = english or Path(__file__).with_name("english_ipa.tsv.gz")
    english = EnglishLexicon.load(english_file) if english_file.exists() else EnglishLexicon()
    vocab_file = folder / "vocab.json"
    vocab = _vocab_symbols(str(vocab_file)) if vocab_file.exists() else None
    return TwiPhonetic(english, vocab, extra_twi, twi_numbers)
