"""Speech driver registry: built-in drivers plus user plug-ins.

Built-in: ``sapi5`` (all Windows SAPI5 and OneCore voices), ``eloquence`` (ECI.DLL via a 32-bit
helper), ``espeak-ng`` (Linux development), ``console`` (always available, no audio).

Plug-ins: any ``*.py`` file in ``<config dir>/drivers/`` that defines ``DRIVER_NAME`` (str) and
``Driver`` (a ``SpeechBackend`` subclass whose constructor takes no arguments). This is how new
engines are added without rebuilding Kasa. Plug-ins run with Kasa's permissions, so only install
plug-ins you trust. See docs/WRITING_SPEECH_DRIVERS.md.
"""

from __future__ import annotations

import importlib.util
import shutil
import sys
from pathlib import Path
from typing import Callable, Dict, List, Optional

from .backends import ConsoleBackend, EspeakBackend, Sapi5Backend, SpeechBackend
from .eloquence import (EloquenceBackend, ELOQUENCE_WORKER_STARTUP_S, ELOQUENCE_VOICES,
                        bundled_eci_dll, find_eci_dll, missing_bundled_runtime_files)

ELOQUENT_LABEL = "Eloquent"
ELOQUENT_SETTINGS_LABEL = "Eloquent (Eloquence)"
ELOQUENT_CREDIT = "Eloquent uses the third-party ETI Eloquence speech engine; its rights remain with the respective owners."
NATURAL_LABEL = "Natural voices (on this computer)"

Factory = Callable[[], SpeechBackend]


def plugin_dir() -> Path:
    from ..core.settings import default_config_dir
    return default_config_dir() / "drivers"


def load_plugins(directory: Optional[Path] = None) -> Dict[str, type]:
    directory = directory or plugin_dir()
    found: Dict[str, type] = {}
    if not directory.is_dir():
        return found
    for path in sorted(directory.glob("*.py")):
        try:
            spec = importlib.util.spec_from_file_location(f"kasa_driver_{path.stem}", path)
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)  # type: ignore[union-attr]
            name, cls = getattr(mod, "DRIVER_NAME", None), getattr(mod, "Driver", None)
            if isinstance(name, str) and isinstance(cls, type) and issubclass(cls, SpeechBackend):
                found[name] = cls
        except Exception:
            continue  # a broken plug-in must never stop Kasa from speaking
    return found


def available_driver_names(settings, plugins: Optional[Dict[str, type]] = None) -> List[str]:
    names: List[str] = []
    if sys.platform == "win32":
        names.append("sapi5")
        if find_eci_dll(getattr(settings, "eloquence_dll", None)):
            names.append("eloquence")
        from .natural_voices import unsupported_reason
        if not unsupported_reason():
            names.append("natural")  # listed even before download: choosing it offers the download
            names.append("africa_tts")  # Twi and other Ghanaian voices via the Africa-TTS Server the user runs
        names.append("abena")  # Abena AI: online Twi and other Ghanaian voices (internet, credits)
    elif shutil.which("espeak-ng") or shutil.which("espeak"):
        names.append("espeak-ng")
    names.extend(sorted((plugins if plugins is not None else load_plugins()).keys()))
    if sys.platform != "win32":
        names.append("console")  # text only, no sound: for test machines, never offered on Windows
    return names


def eloquence_installation_status(settings) -> dict:
    """Actual installed runtime availability, independent of the chosen/active voice."""
    missing = missing_bundled_runtime_files()
    bundled = bundled_eci_dll()
    found = bundled or find_eci_dll(getattr(settings, "eloquence_dll", None))
    return {"available": bool(found), "source": "bundled" if bundled else "external" if found else "missing",
            "missing_bundled_files": list(missing) if missing is not None else None}


def eloquence_repair_notice(settings) -> str:
    status = eloquence_installation_status(settings)
    if status["available"]:
        return ""
    return ("Eloquent (Eloquence) engine files are missing or inaccessible. "
            "Repair Kasa with the official installer. If Windows Security blocked a file, report the warning. "
            "Your current voice is unchanged.")


def eloquence_settings_entry(settings) -> dict:
    available = eloquence_installation_status(settings)["available"]
    return {"id": "eloquence", "label": ELOQUENT_SETTINGS_LABEL +
            ("" if available else " - repair required"),
            "voices": list(ELOQUENCE_VOICES) if available else [],
            "selected": settings.system_voice if available and settings.speech_driver == "eloquence" else ""}


def audible_driver(name: Optional[str], settings) -> str:
    """The driver to really use. On Windows the silent console driver is never kept: choosing it in settings
    left a blind user with no speech at all (owner, 20 December). Eloquence when present, else Windows voices."""
    if sys.platform == "win32" and (not name or name == "console"):
        return "eloquence" if find_eci_dll(getattr(settings, "eloquence_dll", None)) else "sapi5"
    return name or "sapi5"


def eloquence_startup_notice(settings, active: str) -> str:
    """Explain a Windows fallback without changing the user's preferred synthesizer."""
    if sys.platform != "win32" or getattr(settings, "speech_driver", "") != "eloquence" or active != "sapi5":
        return ""
    if not find_eci_dll(getattr(settings, "eloquence_dll", None)):
        return ("Eloquent is Kasa's preferred voice, but its licensed engine was not found. "
                "Using Windows voices temporarily. Repair Kasa or reinstall the official package.")
    return ("Eloquent could not start. Using Windows voices temporarily. "
            "Your Eloquent preference is kept.")


def eloquence_shape(settings) -> dict:
    return {name: int(getattr(settings, f"eloquence_{name}", -1)) for name in
            ("head_size", "inflection", "roughness", "breathiness")}


def factory_for(name: str, settings, plugins: Optional[Dict[str, type]] = None) -> Optional[Factory]:
    if name == "sapi5":
        return Sapi5Backend
    if name == "eloquence":
        def make_eloquence():
            return EloquenceBackend(getattr(settings, "eloquence_dll", None),
                                    int(getattr(settings, "eloquence_language", 65536)),
                                    sample_rate=int(getattr(settings, "eloquence_sample_rate", 22050) or 22050),
                                    shape=eloquence_shape(settings))
        # First startup compiles the x86 helper and initializes the dictionaries.
        # Keep its bounded native deadline rather than the generic five-second one.
        make_eloquence.startup_timeout_s = ELOQUENCE_WORKER_STARTUP_S
        return make_eloquence
    if name == "espeak-ng":
        return EspeakBackend
    if name == "natural":
        from .natural_voices import voices_installed
        if not voices_installed():
            return None  # not downloaded yet: the next driver in line speaks
        from .natural_backend import NaturalVoiceBackend
        return NaturalVoiceBackend
    if name == "africa_tts":
        from .africa_tts_backend import AfricaTTSBackend
        return lambda: AfricaTTSBackend(getattr(settings, "africa_tts_url", "") or "",
                                        getattr(settings, "africa_tts_token", "") or "",
                                        getattr(settings, "africa_tts_lang", "twi") or "twi",
                                        getattr(settings, "system_voice", "") or "")
    if name == "abena":
        from .abena_backend import AbenaBackend

        def make():
            key = ""
            try:
                from ..ai.providers import load_key
                key = load_key("abena") or ""
            except Exception:
                key = ""
            return AbenaBackend(key, getattr(settings, "abena_voice", "") or "")
        return make
    if name == "console":
        return ConsoleBackend
    cls = (plugins if plugins is not None else load_plugins()).get(name)
    return cls if cls is not None else None


def factories_for(settings, name: Optional[str] = None, plugins: Optional[Dict[str, type]] = None) -> List[Factory]:
    """The chosen driver first, then safe fallbacks, ending with the console driver."""
    from ..core.settings import default_speech_driver
    chosen = audible_driver(name or getattr(settings, "speech_driver", None) or default_speech_driver(), settings)
    order = [chosen]
    if chosen in ("abena", "africa_tts") and sys.platform == "win32" and find_eci_dll(getattr(settings, "eloquence_dll", None)):
        order.append("eloquence")  # an online or server voice that cannot start falls back to Eloquence first
    for fallback in (["sapi5"] if sys.platform == "win32" else ["espeak-ng"]) + ["console"]:
        if fallback not in order:
            order.append(fallback)
    out: List[Factory] = []
    for n in order:
        f = factory_for(n, settings, plugins)
        if f is not None:
            out.append(f)
    return out
