"""Normal user entry point for Kasa Screen Reader."""

from __future__ import annotations

import argparse
import json
import os
import sys
import traceback
from typing import Optional

from . import __app_name__, __version__
from .braille_mag.braille import BrailleManager
from .braille_mag.magnifier import MagnifierManager
from .core.barrier_log import BarrierLog
from .core.event_pipeline import EventPipeline
from .core.input_manager import InputManager
from .core.models import AccessibleNode, CursorKind, Role, TextRange
from .core.place_tracker import PlaceTracker
from .core.security import EnterprisePolicy, SecurityManager
from .core.settings import UserSettings, default_config_dir, load_settings, save_settings
from .core.settings_ring import SettingsRing
from .speech import drivers
from .enterprise.access_db import AccessDatabaseNavigator
from .enterprise.terminal_ide import TerminalReviewBuffer
from .enterprise.workflows import EnterpriseWorkflowEngine
from .platform_win.uia_adapter import WindowsAccessibilityAdapter
from .reading.navigator import DocumentNavigator
from .speech.amount_verify import verify_amount
from .speech.ghana_lexicon import PunctuationLevel
from .speech.speech_engine import SpeechEngine, SpeechPriority
from .vision_comm.chat_media import ChatMediaMonitor
from .vision_comm.ocr_describe import OCRAndDescriptionEngine
from .vision_comm.read_paper import ReadPaperSession


class KasaScreenReader:
    """Unified screen reader runtime wiring all subsystems."""

    def __init__(
        self,
        safe_mode: bool = False,
        policy: Optional[EnterprisePolicy] = None,
        settings: Optional[UserSettings] = None,
        barrier_log: Optional[BarrierLog] = None,
    ) -> None:
        self.settings = settings or UserSettings()
        self.security = SecurityManager(policy=policy, safe_mode=safe_mode)
        self.place_tracker = PlaceTracker()
        self.event_pipeline = EventPipeline()
        self.input_manager = InputManager()
        self.platform = WindowsAccessibilityAdapter()
        self.speech = SpeechEngine(history_retention=self.security.policy.retain_speech_history_items)
        self.navigator = DocumentNavigator(self.place_tracker)
        self.braille = BrailleManager()
        self.magnifier = MagnifierManager(self.place_tracker)
        self.terminal = TerminalReviewBuffer(self.security)
        self.access_db = AccessDatabaseNavigator()
        self.workflows = EnterpriseWorkflowEngine()
        self.read_paper = ReadPaperSession(self.security)
        self.ocr = OCRAndDescriptionEngine(self.security)
        self.chat_media = ChatMediaMonitor(self.security)
        self.barriers = barrier_log or BarrierLog(record_control_names=self.settings.record_control_names_in_barrier_log)
        self.settings_ring = SettingsRing(self.speech, lambda: drivers.available_driver_names(self.settings),
                                          self.switch_driver)
        self._apply_settings()
        self._bind_core_commands()
        self.load_generic_dictionary()

    def _apply_settings(self) -> None:
        s = self.settings
        try:
            self.speech.studio.select_voice(s.voice_preset)
        except KeyError:
            pass
        self.speech.rate_multiplier = s.rate_multiplier
        self.__dict__.pop("_classic_temp_rate_base", None)
        try:
            self.speech.punctuation = PunctuationLevel(s.punctuation)
        except ValueError:
            pass
        self.speech.lower_priority_policy = s.lower_priority_policy
        self.speech.system_voice_override = s.system_voice
        self.speech.user_pitch = max(-10, min(10, int(s.pitch)))
        self.speech.volume = max(0, min(100, int(s.volume)))

    def capture_settings(self) -> UserSettings:
        s = self.settings
        s.voice_preset = self.speech.studio.active_voice_id
        base = getattr(self, "_speech_profile_base", None)
        s.rate_multiplier, punctuation = base if base is not None else (
            self.speech.rate_multiplier, self.speech.punctuation
        )
        if hasattr(self, "_classic_temp_rate_base"):
            s.rate_multiplier = self._classic_temp_rate_base
        s.punctuation = punctuation.value
        if self.speech.worker is not None and self.speech.backend_name == s.speech_driver:
            s.system_voice = self.speech.system_voice_override
        s.pitch = self.speech.user_pitch
        s.volume = self.speech.volume
        return s

    def start_speech(self, driver: Optional[str] = None) -> str:
        """Start the chosen speech driver (settings.speech_driver), falling back to Windows voices."""
        voice = self.settings.system_voice
        healed = drivers.audible_driver(driver or self.settings.speech_driver, self.settings)
        if healed != (driver or self.settings.speech_driver):
            self.settings.speech_driver, driver = healed, healed  # a silent driver is replaced and saved
        started = self.speech.attach_backends(drivers.factories_for(self.settings, driver))
        if voice and voice in self.speech.installed_voice_names():
            self.speech.system_voice_override = voice
            self.speech._apply_voice_to_backend()
        return started

    def switch_driver(self, name: str) -> str:
        name = drivers.audible_driver(name, self.settings)
        voice = self.settings.system_voice if name == self.settings.speech_driver else None
        started = self.speech.switch_backends(drivers.factories_for(self.settings, name))
        self.settings.speech_driver = name
        self.settings.system_voice = voice
        if started == name and voice in self.speech.installed_voice_names():
            self.speech.system_voice_override = voice
            self.speech._apply_voice_to_backend()
        return started

    def _bind_core_commands(self) -> None:
        from .core import status
        im, sp = self.input_manager, self.speech
        im.register_handler("where_am_i", self.place_tracker.where_am_i)
        im.register_handler("what_changed", self.place_tracker.what_changed)
        im.register_handler("return_to_last_place", self.place_tracker.return_to_last_place)
        im.register_handler("stop_speech", lambda: (sp.stop(), "")[1])
        im.register_handler("pause_resume_speech", sp.pause_or_resume)
        im.register_handler("repeat_last_spoken",
                            lambda: (r := sp.last_spoken) and r.original_text or "No previous utterance.")
        im.register_handler("repeat_interrupted",
                            lambda: (r := sp.last_interrupted) and r.original_text or "No interrupted utterance.")
        im.register_handler("time_and_battery", status.time_and_battery)
        im.register_handler("say_time", status.current_time)
        im.register_handler("reset_speech", lambda: (sp.reset_speech(), "")[1])
        im.register_handler("cycle_studio_voice", lambda: f"Voice switched to {sp.cycle_preset()}")
        im.register_handler("speech_rate_up", lambda: sp.adjust_rate(+0.1))
        im.register_handler("speech_rate_down", lambda: sp.adjust_rate(-0.1))
        im.register_handler("speech_history_older", lambda: (sp.review_history(-1), "")[1])
        im.register_handler("speech_history_newer", lambda: (sp.review_history(+1), "")[1])
        im.register_handler("cycle_punctuation", self._cycle_punctuation)
        im.register_handler("cycle_system_voice", sp.cycle_system_voice)
        im.register_handler("open_dictionary", self.open_dictionary)
        im.register_handler("terminal_review_previous", lambda: self._terminal_review(-1))
        im.register_handler("terminal_review_next", lambda: self._terminal_review(+1))
        im.register_handler("terminal_review_last", lambda: self._terminal_review(0))
        im.register_handler("settings_ring_next", lambda: self.settings_ring.move(+1))
        im.register_handler("settings_ring_previous", lambda: self.settings_ring.move(-1))
        im.register_handler("settings_ring_increase", lambda: self.settings_ring.change(+1))
        im.register_handler("settings_ring_decrease", lambda: self.settings_ring.change(-1))
        im.register_handler("toggle_echo_characters", lambda: self._toggle_echo("echo_characters", "Character echo"))
        im.register_handler("toggle_echo_words", lambda: self._toggle_echo("echo_words", "Word echo"))
        im.register_handler("say_focus", self._say_focus)
        im.register_handler("verify_amount", self._verify_amount)
        im.register_handler("log_barrier", lambda: self._log_barrier(False))
        im.register_handler("log_barrier_sighted_help", lambda: self._log_barrier(True))
        im.register_handler("open_help_search", lambda: (
            f"{len(im.bindings)} commands. Press Kasa plus 1 for keyboard help, then press any key to hear "
            f"what it does. The full list is in the user guide."))
        im.register_handler("sync_view_braille_speech", self.magnifier.sync_view_braille_speech)
        im.register_handler("toggle_screen_curtain", self.magnifier.toggle_screen_curtain)
        im.register_handler(
            "toggle_private_mode",
            lambda: f"Private mode {'on' if self.security.toggle_private_mode() else 'off'}.",
        )
        im.register_handler("read_paper", self.read_paper.start_one_command)

    # ------------------------------------------------------------ dictionaries
    GENERIC_DICT_HEADER = (
        "# Kasa speech dictionary for Windows voices and other synthesizers.\n"
        "# One entry per line:   word = how to say it\n"
        "# Example:              Kwabenya = Kwahbenyah\n"
        "# Save the file: Kasa reloads it within a few seconds.\n"
        "# (For Eloquence, Kasa+Shift+D opens Eloquence's own dictionary instead.)\n"
    )

    def generic_dictionary_path(self):
        return default_config_dir() / "speech-dictionary.txt"

    def eloquence_dictionary_folder(self):
        return default_config_dir() / "eloquence"

    def load_generic_dictionary(self) -> int:
        path = self.generic_dictionary_path()
        count = 0
        try:
            for line in path.read_text(encoding="utf-8").splitlines():
                if line.strip().startswith("#") or "=" not in line:
                    continue
                word, say = (part.strip() for part in line.split("=", 1))
                if word and say:
                    self.speech.lexicon.add_user_entry(word, say)
                    count += 1
        except OSError:
            pass
        return count

    def open_dictionary(self) -> str:
        import subprocess
        if self.speech.backend_name == "eloquence":
            from .speech.eloquence_dict import ensure_user_files
            path, _ = ensure_user_files(self.eloquence_dictionary_folder())
            label = "Eloquent dictionary"
        else:
            path = self.generic_dictionary_path()
            if not path.exists():
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(self.GENERIC_DICT_HEADER, encoding="utf-8")
            label = "Speech dictionary"
        try:
            subprocess.Popen(["notepad.exe", str(path)])
        except OSError as exc:
            return f"Could not open Notepad: {exc}"
        return f"{label} opened in Notepad."

    def _dictionary_stamps(self):
        from .speech.eloquence_dict import user_files_mtime
        try:
            generic = self.generic_dictionary_path().stat().st_mtime
        except OSError:
            generic = 0.0
        return generic, user_files_mtime(self.eloquence_dictionary_folder())

    def check_dictionaries(self) -> Optional[str]:
        """Called about once a second by the runtime: reload dictionaries the user has saved."""
        stamps = self._dictionary_stamps()
        previous = getattr(self, "_dict_stamps", None)
        self._dict_stamps = stamps
        if previous is None or stamps == previous:
            return None
        if stamps[0] != previous[0]:
            self.load_generic_dictionary()
        if stamps[1] != previous[1] and self.speech.backend_name == "eloquence":
            self.start_speech("eloquence")
        return "Dictionary reloaded."

    def _terminal_review(self, step: int, *, scope=None) -> str:
        from bisect import bisect_left

        if scope != getattr(self, "_term_review_scope", None):
            self._term_line = None
            self._term_review_scope = scope
        start, history = self.terminal.history_snapshot(scope=scope)
        positions = [start + offset for offset, line in enumerate(history) if line.strip()]
        if not positions:
            return "No terminal output yet."
        anchor = getattr(self, "_term_line", None)
        if step == 0 or anchor is None:
            idx = len(positions) - 1
        else:
            idx = bisect_left(positions, anchor)
            if idx < len(positions) and positions[idx] == anchor:
                idx += step
            elif step < 0:
                idx -= 1
            idx = max(0, min(len(positions) - 1, idx))
        self._term_line = positions[idx]
        edge = " Top." if idx == 0 and step < 0 else ""
        return f"{history[self._term_line - start]}.{edge}"

    def _toggle_echo(self, attr: str, label: str) -> str:
        value = not getattr(self.settings, attr)
        setattr(self.settings, attr, value)
        echo = getattr(self, "typing_echo", None)
        if echo is not None:
            setattr(echo, attr, value)
        return f"{label} {'on' if value else 'off'}."

    def _cycle_punctuation(self) -> str:
        levels = list(PunctuationLevel)
        nxt = levels[(levels.index(self.speech.punctuation) + 1) % len(levels)]
        self.speech.punctuation = nxt
        return f"Punctuation {nxt.value}."

    def _say_focus(self) -> str:
        node = self.place_tracker.get_cursor(CursorKind.FOCUS)
        return node.to_summary() if node else "No focused control."

    def _verify_amount(self) -> str:
        node = self.place_tracker.get_cursor(CursorKind.FOCUS)
        if node is None:
            return "No focused field to verify."
        if node.is_protected:
            return "Protected field; amount not read."
        return verify_amount(node.value if node.value else node.name).announce()

    def _log_barrier(self, sighted_help: bool) -> str:
        entry = self.barriers.log(self.place_tracker.get_cursor(CursorKind.FOCUS), sighted_help)
        return f"Barrier logged at {entry.step_reached}. {self.barriers.summary()}"

    def startup(self) -> str:
        mode = "Safe Mode" if self.security.safe_mode else "Standard Mode"
        voice = self.speech.studio.get_active_voice()
        rec = self.speech.speak(
            f"{__app_name__} {__version__} started in {mode}. Active voice: {voice.display_name}.",
            priority=SpeechPriority.URGENT_ALERT,
        )
        return rec.spoken_text

    def shutdown(self) -> None:
        self.event_pipeline.shutdown()
        if self.speech.worker is not None:
            self.speech.worker.close()


def _log_path():
    return default_config_dir() / "kasa.log"


_LOG = None


def _write_log(msg: str) -> None:
    """Diagnostics only: errors and timings, never screen content. Written on its own thread (core.logwriter)."""
    global _LOG
    if _LOG is None:
        import atexit
        from .core.logwriter import LogWriter
        _LOG = LogWriter(_log_path())
        atexit.register(_close_log)  # every way out, not only the screen reader loop, saves what is queued
    _LOG.write(msg)


def _close_log() -> None:
    if _LOG is not None:
        _LOG.close()


def _single_instance(secure: bool = False) -> bool:
    if sys.platform != "win32":
        return True
    if secure:
        import ctypes
        k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        k32.CreateMutexW.restype = ctypes.c_void_p
        # Its own lock: your own Kasa keeps running in your session while the prompt is up.
        _single_instance.handle = k32.CreateMutexW(None, False, "Local\\KasaScreenReaderSecureScreen")
        return ctypes.get_last_error() != 183
    if os.environ.get("KASA_INSTANCE_HELD") == "1":
        return True  # the launcher already took the lock before loading anything (packaging/kasa_launcher.py)
    import ctypes
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.CreateMutexW.restype = ctypes.c_void_p
    _single_instance.handle = k32.CreateMutexW(None, False, "Local\\KasaScreenReaderScreenReader")
    return ctypes.get_last_error() != 183  # ERROR_ALREADY_EXISTS


def _ms_since_launch() -> int:
    """How long Windows took from starting Kasa's program to this point (for the log: slow starts)."""
    try:
        import ctypes
        import time as _t
        from ctypes import wintypes
        k32 = ctypes.WinDLL("kernel32")
        k32.GetCurrentProcess.restype = wintypes.HANDLE
        k32.GetProcessTimes.argtypes = [wintypes.HANDLE] + [ctypes.POINTER(wintypes.FILETIME)] * 4
        made, a, b, c = (wintypes.FILETIME() for _ in range(4))
        if not k32.GetProcessTimes(k32.GetCurrentProcess(), ctypes.byref(made), ctypes.byref(a), ctypes.byref(b),
                                   ctypes.byref(c)):
            return -1
        ticks = (made.dwHighDateTime << 32) | made.dwLowDateTime
        started = ticks / 1e7 - 11644473600  # Windows FILETIME to Unix seconds
        return int((_t.time() - started) * 1000)
    except Exception:
        return -1


def _fallback_say(text: str) -> None:
    """Last-resort speech when the main runtime cannot start (safe startup still speaks)."""
    try:
        import win32com.client  # type: ignore
        win32com.client.Dispatch("SAPI.SpVoice").Speak(text)
    except Exception:
        pass


def main(argv: Optional[list[str]] = None) -> int:
    from .core import responsiveness
    responsiveness.apply()  # speech must stop within 30 ms even while a big page is being read
    parser = argparse.ArgumentParser(prog="kasa-sr", description=f"{__app_name__} CLI & Windows Runner")
    parser.add_argument("--safe-mode", action="store_true", help="Start without third-party integrations")
    parser.add_argument("--diag", action="store_true", help="Print startup & platform diagnostics JSON")
    parser.add_argument("--list-voices", action="store_true", help="List voice presets and installed system voices")
    parser.add_argument("--document-self-test", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--natural-voice-self-test", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--eloquence-self-test", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--startup-voice-check", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--eloquent-lab", metavar="NEW_FOLDER", help="Export offline Eloquent comparison WAVs and a report (Windows)")
    parser.add_argument("--natural-listen-self-test", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--install-vision-pack", action="store_true",
                        help="Download the optional camera and handwriting pack, then exit")
    parser.add_argument("--cli-demo", action="store_true", help="Run a scripted verification demo")
    parser.add_argument("--say", metavar="TEXT", help="Speak TEXT through the audio backend and exit (audio check)")
    parser.add_argument("--verify-amount", metavar="AMOUNT", help="Print the amount verification reading")
    parser.add_argument("--export-scorecard", action="store_true", help="Print logged barriers as the 9.1 scorecard")
    parser.add_argument("--no-run", action="store_true", help="Do not start the live screen reader")
    parser.add_argument("--driver", help="Speech driver for --say/--list-voices: sapi5, eloquence, or a plug-in")
    parser.add_argument("--recovery-restart", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--secure-desktop", action="store_true", help=argparse.SUPPRESS)  # started by Windows there
    parser.add_argument("--about", action="store_true", help="Print authorship, licence and build details, then exit")
    args = parser.parse_args(argv)

    if args.about:
        from .core.provenance import about_text, copyright_line, verify_source
        print(about_text(__version__))
        print(copyright_line())
        state = verify_source()
        if state == "modified":
            print("WARNING: the source was changed after this build; this is not the genuine Kasa.")
        return 0

    if args.eloquent_lab:
        from pathlib import Path
        from .speech.voice_lab import run
        return run(Path(args.eloquent_lab))

    if args.eloquence_self_test:
        # Verify the packaged engine itself, not a user's NVDA copy or a Windows voice.
        import time as _time
        import tempfile
        from pathlib import Path
        from .speech.eloquence import bundled_eci_dll, EloquenceBackend
        dll = bundled_eci_dll()
        if not dll:
            print("Bundled Eloquence runtime missing.")
            return 1
        with tempfile.TemporaryDirectory(prefix="kasa-eci-test-") as folder:
            for dialect in (65536, 65537):
                voice = EloquenceBackend(dll, dialect, Path(folder), sample_rate=22050, test_pcm=True, capture_pcm=True)
                try:
                    voice.select_voice(("Reed",))
                    voice.speak("Kasa speech quality check. The keyboard is ready.", 0, 0)
                    deadline = _time.monotonic() + 20
                    while voice.is_speaking() and _time.monotonic() < deadline:
                        _time.sleep(0.02)
                    result = voice.test_pcm_result
                    if voice.is_speaking() or not result or len(result) != 3 or not voice.captured_pcm:
                        print(f"Eloquence did not finish a PCM phrase for dialect {dialect}.")
                        return 1
                    samples, peak, hz = result
                    # The engine decides its rate (ETI-Eloquence 6.1 may refuse 22 kHz); what must hold is real,
                    # audible speech of a plausible length at the rate the engine reports, which is the rate the
                    # sound card is opened at. The phrase is about 3 seconds long.
                    if hz not in (8000, 11025, 22050) or not (hz * 1.5 <= samples <= hz * 12) or peak < 500 or len(voice.captured_pcm) != samples * 2:
                        print(f"Invalid PCM: {result} for dialect {dialect}.")
                        return 1
                    note = "" if hz == 22050 else " (22 kHz refused by this engine; played at its own rate)"
                    print(f"Eloquence {dialect}: {samples} samples at {hz} Hz, peak {peak}{note}.")
                finally:
                    voice.close()
        return 0

    if args.natural_voice_self_test:
        # Build check: download both natural voice parts like a user would, then make speech with each
        # model and through the speaker that Kasa uses (stop included). No sound device is needed.
        import time as _time
        from .platform_win.wave_out import SilentOut
        from .speech import natural_voices as nv
        from .speech.natural_backend import NaturalSpeaker
        for part in ("reading", "assistant"):
            nv.install(part, progress=print)
        for name in (nv.DEFAULT_READING, nv.DEFAULT_ASSISTANT, "Natural Emma, British female"):
            voice = nv.find_voice(name)
            started = _time.monotonic()
            audio = nv.engine(voice.model).generate("Kasa natural voice check.", sid=voice.speaker, speed=1.0)
            seconds = len(audio.samples) / max(1, audio.sample_rate)
            if seconds < 0.5:
                print(f"{name}: no speech was made")
                return 1
            print(f"{name}: {seconds:.1f} s of speech made in {_time.monotonic() - started:.1f} s")
        speaker = NaturalSpeaker(nv.find_voice(nv.DEFAULT_READING), output_factory=SilentOut)
        speaker.speak("One sentence. Another sentence. A third sentence.")
        _time.sleep(0.3)
        speaker.stop()
        if speaker.busy():
            print("Stopping speech did not take effect at once.")
            return 1
        speaker.speak("Ready.")
        ok = speaker.wait(timeout=30)
        speaker.close()
        print("Natural voice speaker verified." if ok else "The natural voice speaker did not finish.")
        from .vision_comm import vision_pack
        if ok and vision_pack.installed():
            # The voices' engine is loaded now. Read handwriting in the same program: both use ONNX Runtime,
            # and Windows keeps only the first onnxruntime.dll it loads.
            from .vision_comm.handwriting import smoke_handwriting
            print("Handwriting with the voices loaded:", " / ".join(smoke_handwriting()))
        return 0 if ok else 1

    if args.natural_listen_self_test:
        # Build check: download the recognizer, then say requests with a natural voice (silence around them,
        # as a microphone would send) and check each one is understood as the right Kasa command.
        from .speech import natural_listen as nl
        from .speech import natural_voices as nv
        from .speech.assistant_commands import interpret_request
        for part in ("listening", "assistant"):
            nv.install(part, progress=print)
        failures = 0
        for text, speaker, expected in (("Hey Kasa, what's the time now?", 5, "time"),
                                        ("Open my documents please.", 9, "documents"),
                                        ("Read the next line.", 1, "next_line")):
            audio = nv.engine("kokoro").generate(text, sid=speaker, speed=1.0)
            step = audio.sample_rate / nl.RATE
            samples = [audio.samples[int(i * step)] for i in range(int(len(audio.samples) / step))]
            stream = [0.0] * nl.RATE + samples + [0.0] * int(1.5 * nl.RATE)
            chunks = [stream[i:i + 1600] for i in range(0, len(stream), 1600)]
            heard = nl.listen_from(iter(chunks))
            intent = interpret_request(heard)
            print(f"{text!r} heard as {heard!r}: {intent}")
            failures += intent != expected
        if nl.listen_from(iter([[0.0] * 1600] * 40), wait_for_speech=2.0):
            print("Silence was heard as words.")
            failures += 1
        print("Speech recognition verified." if not failures else f"{failures} recognition checks failed.")
        return 0 if not failures else 1

    if args.install_vision_pack:
        from .vision_comm import vision_pack
        if vision_pack.installed():
            print("The vision pack is already installed.")
            return 0
        vision_pack.install(progress=print)
        return 0 if vision_pack.ready() else 1

    if args.document_self_test:
        from .vision_comm.handwriting import smoke_handwriting
        for line in smoke_handwriting():
            print(line)
        return 0

    secure = bool(args.secure_desktop and sys.platform == "win32" and getattr(sys, "frozen", False))
    if args.secure_desktop and sys.platform == "win32":
        from .core.secure_screens import on_secure_desktop
        from .platform_win.secure_screens import input_desktop_name
        if not on_secure_desktop(input_desktop_name()):
            return 0  # never a second voice on your own screen: your own Kasa is reading it
    if secure:
        # The copy in Program Files, started by Windows on the sign-in screen or an admin prompt: its own settings
        # (written there by setup, only administrators can change them), never your folder's.
        from pathlib import Path as _Path
        from .core.secure_screens import secure_driver
        settings = load_settings(_Path(sys.executable).parent / "systemConfig" / "settings.json")
        secure_driver(settings, str(_Path(sys.executable).parent))
    else:
        settings = load_settings()
    barrier_path = default_config_dir() / "barriers.csv"
    sr = KasaScreenReader(
        safe_mode=args.safe_mode or secure, settings=settings,
        barrier_log=BarrierLog(barrier_path, settings.record_control_names_in_barrier_log),
    )
    try:
        if args.startup_voice_check:
            # Use the actual installed settings, setup hand-off and regular speech worker.
            # Never force a driver in this check: it must expose an unexpected fallback.
            if sys.platform != "win32" or not getattr(sys, "frozen", False) or secure:
                print("Startup voice check requires an installed Windows Kasa.")
                return 1
            from pathlib import Path
            from .core.setup_choices import apply_from
            fresh = not (default_config_dir() / "settings.json").exists()
            applied = apply_from(Path(sys.executable).parent, sr.settings, fresh_profile=fresh)
            sr._apply_settings()
            active = sr.start_speech()
            print(json.dumps({"fresh_profile": fresh, "preferred_driver": sr.settings.speech_driver,
                              "active_driver": active, "preferred_voice": sr.settings.system_voice,
                              "setup_choices_present": applied is not None,
                              "eloquence_runtime": drivers.eloquence_installation_status(sr.settings),
                              "recovery": list(sr.speech.recovery_events)[-3:]}))
            worker = sr.speech.worker
            good = active == sr.settings.speech_driver and active not in ("none", "console")
            if worker is not None:
                worker.close()
                worker.wait_closed(4)
            return 0 if good else 1
        if args.verify_amount is not None:
            print(verify_amount(args.verify_amount).announce())
            return 0
        if args.export_scorecard:
            print(sr.barriers.to_markdown_scorecard())
            print()
            print(sr.barriers.summary())
            return 0
        if args.list_voices or args.say:
            backend = sr.start_speech(args.driver)
            if args.driver and backend != args.driver:
                print(f"Driver '{args.driver}' could not start: {'; '.join(list(sr.speech.recovery_events)[-2:])}")
            if args.list_voices:
                print("Voice presets:")
                for idx, v in enumerate(sr.speech.studio.list_voices(), start=1):
                    print(f"  {idx}. {v.display_name} [{v.voice_id}] rate x{v.default_rate}, pitch {v.pitch_offset:+d}")
                names = sr.speech.worker.voice_names if sr.speech.worker else []
                print(f"Speech drivers available: {', '.join(drivers.available_driver_names(sr.settings))}")
                print(f"Active driver: {backend}. Voices ({len(names)}):")
                for n in names:
                    print(f"  - {n}")
            if args.say:
                import time
                sr.speech.speak(args.say, priority=SpeechPriority.DIRECT_REQUEST)
                time.sleep(0.3)
                deadline = time.monotonic() + 30
                while sr.speech.current_utterance is not None and time.monotonic() < deadline:
                    time.sleep(0.1)
                print(f"Spoke via {backend}.")
            return 0

        if args.diag:
            boundary = sr.platform.check_security_boundary()
            print(json.dumps({
                "app": __app_name__,
                "version": __version__,
                "startup": sr.security.get_startup_mode_report(),
                "platform": {
                    "sys_platform": sys.platform,
                    "arch": sr.platform.arch,
                    "is_windows": boundary.is_windows,
                    "is_elevated": boundary.is_elevated,
                    "has_ui_access": boundary.has_ui_access,
                    "note": boundary.note,
                },
                "settings_file": str(default_config_dir() / "settings.json"),
                "voice_presets": len(sr.speech.studio.list_voices()),
                "active_voice": sr.speech.studio.get_active_voice().display_name,
                "preferred_synthesizer": sr.settings.speech_driver,
                "eloquence_runtime": drivers.eloquence_installation_status(sr.settings),
            }, indent=2))
            return 0

        if args.cli_demo:
            print(sr.startup())
            node = AccessibleNode(
                runtime_id="demo-btn-1",
                name="Submit Transfer GH₵ 1,250.50",
                role=Role.BUTTON,
                app_name="CoreBanking",
                window_title="Teller Workspace — Kwabenya Branch",
                text_range=TextRange(text="Submit Transfer", line=1, column=1),
            )
            sr.place_tracker.set_cursor(CursorKind.FOCUS, node)
            print("WhereAmI:", sr.place_tracker.where_am_i())
            sr.speech.finish_current()
            spoken = sr.speech.speak(node.to_summary(), app_name="CoreBanking")
            print("Spoken:", spoken.spoken_text)
            print("Braille:", sr.braille.render_node(node))
            print("Verify amount:", verify_amount("GH₵ 1,250.50").announce())
            print("Next Voice:", sr.input_manager.process_gesture("Kasa+V"))
            return 0

        if sys.platform == "win32" and not args.no_run:
            if not _single_instance(secure):
                _fallback_say("Kasa Screen Reader is already running.")
                return 0
            from .platform_win.runtime import WindowsRuntime
            from .core import run_marker
            previous = run_marker.begin(default_config_dir(), __version__)
            _write_log(f"start {__version__} safe_mode={args.safe_mode} launch_ms={_ms_since_launch()}"
                       + (f" (last run did not close: {previous})" if previous else ""))
            try:
                runtime = WindowsRuntime(sr, log=_write_log)
                runtime.secure = secure
                runtime.startup_notice = ("Kasa recovered from an unresponsive session. It is running again."
                                          if args.recovery_restart else run_marker.notice(previous))
                code = runtime.run()
                run_marker.end(default_config_dir())  # closed normally
                return code
            except Exception:
                _write_log("runtime crashed:\n" + traceback.format_exc())
                _fallback_say("Kasa Screen Reader stopped because of an error. Start Kasa Screen Reader Safe Mode "
                              "from the Start menu. Details are in the Kasa log file.")
                return 1
            finally:
                if not secure:
                    save_settings(sr.capture_settings())
                _close_log()

        print(sr.startup())
        if sys.platform != "win32":
            print("Live screen reading requires Windows 10/11. Use --cli-demo, --diag or --say on this host.")
        return 0
    finally:
        sr.shutdown()


if __name__ == "__main__":
    raise SystemExit(main())
