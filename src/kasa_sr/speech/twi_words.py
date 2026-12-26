"""How the Twi voice says words, like an Eloquence dictionary: each entry replaces a word with a spelling the
Twi voice says right ("desktop" -> "dɛskitɔp"). You add or change entries yourself (Kasa+K, Speech, Twi voice
words), and, if you allow it, Kasa learns new ones from Gemini: English words and names the Twi voice meets are
sent to Gemini (single words only, never sentences, never from a password box or in private mode), which
answers how a Ghanaian says them, written in Twi letters. Entries you made yourself are never overwritten.

Kept in twi_words.json in Kasa's settings folder. Pure logic, tested everywhere."""
from __future__ import annotations

import json
import re
import threading
from pathlib import Path
from typing import Callable, Dict, Iterable, List, Optional

WORD = re.compile(r"[A-Za-zƐƆɛɔŊŋ][A-Za-zƐƆɛɔŊŋ'’-]*")
TWI_LETTERS = set("ɛɔƐƆŋŊ")
# Common Twi words: never sent to Gemini (they are already Twi).
COMMON_TWI = set("""
a aane abien abiesa adwuma afe agoro aha ahoɔden akwaaba amanneɛ ampa ani anɔpa anwummerɛ apɔ asɛm aseda
ayeyi ba bɛ bi bio biribi biribiara bra da daa de dɛn dwuma ɛ ɛha ɛhɔ ɛna ɛnnɛ ɛno ɛyɛ fa fi firi
gye hɔ hu hwɛ kɔ kakra kasa kɔkɔɔ kyerɛ kyɛw me medaase mepa mo mu na ne nea nim nkɔmmɔ nkyɛn no nso nti
nyinaa nyame nnipa ɔ ɔbaa ɔbarima ɔdɔ ɔkwan ɔno pa papa paa pɛ saa se sɛ so ta tie wo wɔ wiase yɛ yi yie
akyi anim ase atifi anafo bɔ didi gyina hia kan kyɛ ma nom nya pue sua ti to tumi twɛn yɛn mmom
""".split())


def words_in(text: str) -> List[str]:
    return WORD.findall(text or "")


def looks_twi(word: str) -> bool:
    w = word.lower()
    return bool(TWI_LETTERS & set(w)) or w in COMMON_TWI


class TwiWords:
    def __init__(self, path: Optional[Path] = None) -> None:
        self.path = path
        self.mine: Dict[str, str] = {}      # entries you made: never replaced by learning
        self.learned: Dict[str, str] = {}   # entries from Gemini
        self.checked: set = set()           # words Gemini said are fine as they are
        self._lock = threading.Lock()
        self.load()

    # ------------------------------------------------------------------ storage
    def load(self) -> None:
        if self.path is None or not self.path.is_file():
            return
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return
        self.mine = {str(k).lower(): str(v) for k, v in (data.get("mine") or {}).items()}
        self.learned = {str(k).lower(): str(v) for k, v in (data.get("learned") or {}).items()}
        self.checked = {str(w).lower() for w in data.get("checked") or []}

    def save(self) -> None:
        if self.path is None:
            return
        with self._lock:
            data = {"mine": self.mine, "learned": self.learned, "checked": sorted(self.checked)[-20000:]}
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
            tmp.replace(self.path)
        except OSError:
            pass

    # ------------------------------------------------------------------ entries
    def set_word(self, word: str, said_as: str) -> None:
        word, said_as = word.strip().lower(), " ".join(said_as.split())
        if not word or not said_as:
            return
        with self._lock:
            self.mine[word] = said_as
        self.save()

    def remove(self, word: str) -> bool:
        word = word.strip().lower()
        with self._lock:
            found = self.mine.pop(word, None) is not None or self.learned.pop(word, None) is not None
            self.checked.discard(word)
        if found:
            self.save()
        return found

    def entries(self) -> Dict[str, str]:
        with self._lock:
            out = dict(self.learned)
            out.update(self.mine)
            return out

    def learn(self, answers: Dict[str, str]) -> int:
        """Gemini's answers: word -> how to say it (the same word when it is fine as it is)."""
        added = 0
        with self._lock:
            for word, said in answers.items():
                word = str(word).strip().lower()
                said = " ".join(str(said).split())[:60]
                if not word or word in self.mine:
                    continue
                if not said or said.lower() == word:
                    self.checked.add(word)
                elif said.isprintable() and not any(c in said for c in "{}[]<>\"\\"):
                    self.learned[word] = said
                    added += 1
        self.save()
        return added

    # ------------------------------------------------------------------ speaking
    def apply(self, text: str, mine_only: bool = False) -> str:
        """``mine_only``: only the words you set yourself (the Africa-TTS voices say English words in English, so
        Gemini's Twi spellings of English words would make them worse)."""
        if mine_only:
            with self._lock:
                table = dict(self.mine)
        else:
            table = self.entries()
        if not table:
            return text

        def swap(match):
            w = match.group(0)
            said = table.get(w.lower())
            return said if said else w
        return WORD.sub(swap, text)

    def unknown(self, text: str, limit: int = 40) -> List[str]:
        """Words in ``text`` the dictionary has never seen, that do not look Twi: the ones to ask about."""
        table = self.entries()
        out: List[str] = []
        for w in words_in(text):
            low = w.lower()
            if (len(low) < 3 or low in table or low in self.checked or looks_twi(low) or low in out
                    or not low.isascii()):
                continue
            out.append(low)
            if len(out) >= limit:
                break
        return out


PROMPT = ("You help a Twi (Asante Twi) text-to-speech voice say words correctly. For each word below, give how a "
          "Ghanaian would say it, written with Twi spelling (using ɛ and ɔ where they belong) so that a Twi voice "
          "reading the spelling sounds right. Keep English words recognisable (desktop -> dɛskitɔp, computer -> "
          "kɔmputa, Google -> Gugu). If a word is already Twi or already said right as written, give it unchanged. "
          "Answer with only a JSON object mapping each word to its spelling.\nWords: ")


def parse_answer(reply: str, asked: Iterable[str]) -> Dict[str, str]:
    """The JSON object in Gemini's reply, only for the words that were asked about."""
    asked = {w.lower() for w in asked}
    match = re.search(r"\{.*\}", reply or "", re.S)
    if not match:
        return {}
    try:
        data = json.loads(match.group(0))
    except ValueError:
        return {}
    if not isinstance(data, dict):
        return {}
    return {str(k).lower(): str(v) for k, v in data.items() if str(k).lower() in asked and isinstance(v, str)}


class Learner:
    """Asks Gemini about new words in the background, a batch at a time, never blocking speech."""

    def __init__(self, words: TwiWords, ask: Callable[[str], str], allowed: Callable[[], bool]) -> None:
        self.words, self.ask, self.allowed = words, ask, allowed
        self._pending: List[str] = []
        self._lock = threading.Lock()
        self._busy = False

    def offer(self, text: str) -> None:
        if not self.allowed():
            return
        new = self.words.unknown(text)
        if not new:
            return
        with self._lock:
            for w in new:
                if w not in self._pending:
                    self._pending.append(w)
            if self._busy or len(self._pending) < 1:
                return
            self._busy = True
        threading.Thread(target=self._run, name="kasa-twi-learn", daemon=True).start()

    def _run(self) -> None:
        try:
            while True:
                with self._lock:
                    batch, self._pending = self._pending[:40], self._pending[40:]
                if not batch or not self.allowed():
                    return
                try:
                    answers = parse_answer(self.ask(PROMPT + ", ".join(batch)), batch)
                except Exception:
                    return
                self.words.learn(answers)
        finally:
            with self._lock:
                self._busy = False
