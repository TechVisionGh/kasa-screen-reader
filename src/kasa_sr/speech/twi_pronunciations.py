"""The Twi pronunciation database and benchmark behind the Africa-TTS voices (Batch 2 of the Twi plan,
docs/TWI_PRONUNCIATION_AUDIT.md).

Every word or phrase a native speaker checks is kept with its verification status:

* ``approved``: a native speaker heard it and said it is right, or typed how it should sound. Only approved
  entries change how the voice speaks.
* ``unverified``: suggested (by Gemini, a rule experiment, or a reviewer who is not yet trusted). Kept, never
  used, and it can never replace an approved entry.
* ``wrong``: heard and marked wrong, with no fix yet. It stays in the review list.

A fix is a respelling in Twi letters ("Mepa" said as "Mmepa"), read by KTPE's rules, or, for experts, symbols
written as ``ipa:...``. A recording of the reviewer saying it may be kept beside it, for AfriSpeech or for
training later. Nothing is sent anywhere: "export" writes a folder the reviewer can send by choice.

The benchmark is the owner's 17 phrases plus everyday Kasa words and mixed sentences. The voice counts as ready
for production only when every benchmark item is approved (owner's report: greetings, everyday words and mixed
sentences must pass native review first).

Stored in twi_pronunciations.json in Kasa's settings folder. Pure logic, tested everywhere."""
from __future__ import annotations

import json
import re
import shutil
import threading
import time
from pathlib import Path
from typing import Dict, Iterable, List, Optional

APPROVED, UNVERIFIED, WRONG = "approved", "unverified", "wrong"

#: What a native speaker should check first: the owner's 17 phrases, then words and sentences Kasa says daily.
BENCHMARK = (
    # the owner's validation phrases
    "Akwaaba", "Mepa wo kyɛw", "Meda wo ase", "Maakye", "Maaha", "Maadwo", "Wo ho te sɛn?", "Me ho yɛ",
    "Bra ha", "Kasa", "Tie", "Kenkan", "Kyerɛw", "Bue", "To mu", "San yɛ", "Gyae",
    # everyday words
    "Aane", "Daabi", "Ɛyɛ", "Krataa", "Nkrataa", "Asɛm", "Nsɛm", "Adwuma", "Ɔkwan", "Ɛnnɛ", "Ɔkyena",
    "Nnipa", "Sika", "Fie", "Abofra", "Nhyehyɛe", "Twerɛ", "Hwehwɛ", "Kɔ", "Ba", "Hwɛ",
    # mixed Twi and English, as Kasa reads them
    "Mepa wo kyɛw, bue Microsoft Word.", "Kenkan document no.", "Bue WhatsApp.", "Wowɔ nkrataa 5 a wonkenkanee.",
    "Akwaaba ba Kasa Screen Reader.", "Kyerɛw wo din wɔ ha.", "Fa krataa no sie wɔ desktop so.",
    # numbers, said in Twi by the Africa-TTS voices
    "5", "12", "25", "132", "2026",
)

_WORD_KEY = re.compile(r"\s+")


def key_of(text: str) -> str:
    return _WORD_KEY.sub(" ", (text or "").strip().casefold())


class TwiPronunciations:
    def __init__(self, path: Optional[Path] = None) -> None:
        self.path = path
        self.entries: Dict[str, dict] = {}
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
        for k, v in (data.get("entries") or {}).items():
            if isinstance(v, dict) and v.get("status") in (APPROVED, UNVERIFIED, WRONG):
                self.entries[key_of(k)] = v

    def save(self) -> None:
        if self.path is None:
            return
        with self._lock:
            data = {"version": 1, "entries": self.entries}
            text = json.dumps(data, ensure_ascii=False, indent=1)
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text(text, encoding="utf-8")
            tmp.replace(self.path)
        except OSError:
            pass

    # ------------------------------------------------------------------ changes
    def _put(self, text: str, **fields) -> dict:
        k = key_of(text)
        with self._lock:
            entry = dict(self.entries.get(k) or {"text": text.strip()})
            entry.update({f: v for f, v in fields.items() if v is not None})
            entry["updated"] = time.strftime("%Y-%m-%dT%H:%M:%S")
            self.entries[k] = entry
        self.save()
        return entry

    def approve(self, text: str, said_as: str = "", reviewer: str = "owner") -> dict:
        """Heard and right (``said_as`` empty), or the reviewer's own fix, which is then what the voice says."""
        fix = " ".join((said_as or "").split())
        # Approving with no fix keeps an earlier approved fix: that fix is what made it sound right.
        return self._put(text, status=APPROVED, reviewer=reviewer, said_as=fix or None)

    def mark_wrong(self, text: str, note: str = "", reviewer: str = "owner") -> dict:
        current = self.entries.get(key_of(text))
        if current and current.get("status") == APPROVED and current.get("said_as"):
            # the approved fix itself was judged wrong: keep it on record but stop using it
            return self._put(text, status=WRONG, note=note or None, rejected_fix=current["said_as"],
                             said_as="", reviewer=reviewer)
        return self._put(text, status=WRONG, note=note or None, reviewer=reviewer)

    def suggest(self, text: str, said_as: str, source: str = "gemini") -> bool:
        """An unverified suggestion: kept for a reviewer, never used, never over an approved entry."""
        current = self.entries.get(key_of(text))
        if current and current.get("status") in (APPROVED, WRONG):
            if current.get("status") == WRONG and not current.get("suggested"):
                self._put(text, suggested=" ".join(said_as.split()), suggested_by=source)
                return True
            return False
        self._put(text, status=UNVERIFIED, said_as=" ".join(said_as.split()), source=source)
        return True

    def add_recording(self, text: str, file_name: str) -> None:
        self._put(text, recording=file_name)

    def remove(self, text: str) -> bool:
        with self._lock:
            found = self.entries.pop(key_of(text), None) is not None
        if found:
            self.save()
        return found

    # ------------------------------------------------------------------ reading
    def status(self, text: str) -> str:
        return (self.entries.get(key_of(text)) or {}).get("status", "")

    def fixes(self) -> Dict[str, str]:
        """What the voice should say instead, from approved entries only: text (lower case) -> respelling or
        ipa:symbols."""
        with self._lock:
            return {k: v["said_as"] for k, v in self.entries.items()
                    if v.get("status") == APPROVED and v.get("said_as")}

    def to_review(self, items: Iterable[str] = BENCHMARK) -> List[str]:
        """Benchmark items not yet approved, wrong ones first."""
        items = list(items)
        wrong = [t for t in items if self.status(t) == WRONG]
        rest = [t for t in items if self.status(t) not in (APPROVED, WRONG)]
        return wrong + rest

    def progress(self, items: Iterable[str] = BENCHMARK) -> Dict[str, int]:
        items = list(items)
        counts = {APPROVED: 0, WRONG: 0, "unchecked": 0}
        for t in items:
            s = self.status(t)
            counts[s if s in (APPROVED, WRONG) else "unchecked"] += 1
        counts["total"] = len(items)
        return counts

    def ready_for_release(self, items: Iterable[str] = BENCHMARK) -> bool:
        p = self.progress(items)
        return p[APPROVED] == p["total"]

    def summary(self) -> str:
        p = self.progress()
        line = (f"{p[APPROVED]} of {p['total']} test phrases approved, {p[WRONG]} marked wrong, "
                f"{p['unchecked']} not checked yet.")
        return line + (" The voice has passed the native-speaker test." if self.ready_for_release() else "")

    # ------------------------------------------------------------------ export
    def export(self, folder: Path, recordings: Optional[Path] = None) -> Path:
        """A folder to send to AfriSpeech or Tech Vision, by the reviewer's choice: the entries and recordings."""
        folder.mkdir(parents=True, exist_ok=True)
        with self._lock:
            entries = {k: dict(v) for k, v in self.entries.items()}
        (folder / "twi_pronunciations.json").write_text(
            json.dumps({"version": 1, "summary": self.summary(), "entries": entries}, ensure_ascii=False, indent=1),
            encoding="utf-8")
        if recordings is not None:
            for entry in entries.values():
                name = entry.get("recording")
                if name and (recordings / name).is_file():
                    (folder / "recordings").mkdir(exist_ok=True)
                    shutil.copyfile(recordings / name, folder / "recordings" / name)
        return folder


def recording_name(text: str) -> str:
    """A safe file name for a recording of ``text``."""
    base = re.sub(r"[^\w]+", "-", key_of(text), flags=re.UNICODE).strip("-")[:40] or "phrase"
    return f"{base}.wav"
