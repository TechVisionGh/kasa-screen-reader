"""Who made Kasa, and proof of which source a build came from.

Kasa is free and open source (MIT). That licence lets anyone reuse the code, as long as they keep the copyright
notice. This module does not lock the code or stop reverse engineering, and it does not try to: it makes the
*real* Kasa provable, so a copy can always be told from the genuine build.

Three honest things it provides:

* **Authorship.** The author, organisation and licence, baked into the program and read out by "About Kasa".
* **Build stamp.** The Git commit and build time written in at build time (``_build_info.json``), so a given
  installer can be traced to the exact public source it was built from.
* **Canaries and source check.** Unique marker strings that identify this code as Kasa's, and a check that the
  Python source has not been altered since the build. This is tamper-*evidence*, not tamper-proofing: someone
  can still change a copy, but the change shows up and the copy is no longer the genuine Kasa.
"""
from __future__ import annotations

import hashlib
import json
import os
import sys
from pathlib import Path
from typing import Dict, List, Optional, Tuple

AUTHOR = "Benjamin Ofori"
ORG = "Tech Vision GH Digital Solutions"
LOCATION = "Accra, Ghana"
COPYRIGHT_YEAR = "2026"
LICENSE_NAME = "MIT licence"
PROJECT_URL = "https://github.com/TechVisionGh/kasa-screen-reader"
WEBSITE = "https://techvisiongh.com"

#: Ownership canaries. These exact strings mark the code as Kasa's own. If they turn up in another program,
#: that program was built from Kasa's source. Keep them unusual and do not reuse them elsewhere.
CANARIES = (
    "kasa-sr::origin::techvisiongh::benofori::2026",
    "ananse-kasa-twi-speak-provenance-7f3a9c2e",
)


def copyright_line() -> str:
    return f"Copyright (c) {COPYRIGHT_YEAR} {AUTHOR}, {ORG} ({LOCATION}). {LICENSE_NAME}."


def _package_dir() -> Path:
    return Path(__file__).resolve().parent.parent  # the kasa_sr package


def load_build_info() -> Dict[str, object]:
    """The build stamp written at build time, or an empty dict for a source checkout."""
    path = _package_dir() / "_build_info.json"
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def build_stamp(info: Optional[Dict[str, object]] = None) -> str:
    """A short, human sentence about the build: its commit and when it was made."""
    info = load_build_info() if info is None else info
    commit = str(info.get("commit", "")).strip()
    built = str(info.get("built_at", "")).strip()
    if commit:
        short = commit[:7]
        when = f", built {built[:10]}" if built else ""
        return f"commit {short}{when}"
    return "built from source (no build stamp)"


def fingerprint(version: str, info: Optional[Dict[str, object]] = None) -> str:
    """A short code that is the same for the same version and source, for people to read back to you."""
    info = load_build_info() if info is None else info
    basis = f"{version}:{info.get('commit', 'src')}".encode("utf-8")
    return hashlib.sha256(basis).hexdigest()[:8].upper()


def about_text(version: str, info: Optional[Dict[str, object]] = None) -> str:
    """What "About Kasa" says, and what --about prints."""
    info = load_build_info() if info is None else info
    return (f"Kasa Screen Reader, version {version}. Made by {AUTHOR}, {ORG}, {LOCATION}. "
            f"Free and open source under the {LICENSE_NAME}. Build {fingerprint(version, info)}, "
            f"{build_stamp(info)}. Project page: {PROJECT_URL}. {VOICE_CREDITS}")


#: Attribution for the voice models Kasa can use. Africa-TTS is used under AfriSpeech's CC BY 4.0 licence,
#: which requires this credit; the Piper and LibriTTS natural voices are credited in the same spirit.
VOICE_CREDITS = ("Voices: Twi and other Ghanaian voices by Africa-TTS from AfriSpeech "
                 "(https://www.afrispeech.org), used under CC BY 4.0; natural English voices from the Piper "
                 "and LibriTTS R projects.")


# ---------------------------------------------------------------- source integrity

def _iter_source_files(package: Path) -> List[Path]:
    return sorted(p for p in package.rglob("*.py") if "__pycache__" not in p.parts)


def source_hash(package: Optional[Path] = None) -> str:
    """One SHA-256 over every Python file of the kasa_sr package, so a build can record what it shipped and a
    later run can tell whether the source was changed. Paths are relative, so it is the same on any computer."""
    package = _package_dir() if package is None else package
    digest = hashlib.sha256()
    for path in _iter_source_files(package):
        rel = path.relative_to(package).as_posix().encode("utf-8")
        digest.update(len(rel).to_bytes(2, "big"))
        digest.update(rel)
        digest.update(path.read_bytes())
    return digest.hexdigest()


def verify_source(info: Optional[Dict[str, object]] = None, package: Optional[Path] = None) -> str:
    """Compare the running Python source with what the build recorded.

    Returns "match" (genuine, unaltered source build), "modified" (the source was changed after the build, so
    this is no longer the genuine Kasa), or "unknown" (a packaged build with the .py files compiled away, or a
    build with no stamp, so there is nothing to compare)."""
    info = load_build_info() if info is None else info
    recorded = str(info.get("source_hash", "")).strip()
    # A frozen build (PyInstaller) has its .py compiled away, so there is nothing to recompute against.
    if not recorded or getattr(sys, "frozen", False) or os.environ.get("KASA_FROZEN") == "1":
        return "unknown"
    pkg = _package_dir() if package is None else package
    # A packaged build compiles some modules to .pyd/.so; if any recorded module has no .py, we cannot compare.
    if len(_iter_source_files(pkg)) < int(info.get("source_file_count", 0) or 0):
        return "unknown"
    return "match" if source_hash(pkg) == recorded else "modified"


def canaries_present(text: str) -> bool:
    """True if this looks like Kasa's own code (used in tests and when checking a suspected copy)."""
    return all(mark in text for mark in CANARIES)
