"""Local Windows desktop speech recognition, with a bounded microphone session."""
from __future__ import annotations

import base64
import json
import os
from pathlib import Path
import subprocess
import time
from typing import Callable


_SCRIPT = r"""
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = New-Object System.Text.UTF8Encoding($false)
[Console]::InputEncoding = New-Object System.Text.UTF8Encoding($false)
$request = [Console]::In.ReadToEnd() | ConvertFrom-Json
$stage = 'speech-runtime'
$recognizer = $null
$voice = $null
try {
    Add-Type -AssemblyName System.Speech
    if ($request.speak_only) {
        # Only say the prompt (the accurate recognizer listens afterwards, in Kasa itself).
        $stage = 'speech-output'
        $voice = [System.Speech.Synthesis.SpeechSynthesizer]::new()
        try { $voice.SelectVoiceByHints([System.Speech.Synthesis.VoiceGender]::Female) } catch { }
        $voice.Speak([string] $request.prompt)
        [Console]::WriteLine('""')
        return
    }
    $stage = 'recognizer'
    $english = @([System.Speech.Recognition.SpeechRecognitionEngine]::InstalledRecognizers() |
                 Where-Object { $_.Culture.TwoLetterISOLanguageName -eq 'en' })
    if ($english.Count -eq 0) { throw 'An English desktop speech recognizer is required.' }
    $preferred = @($english | Where-Object { $_.Culture.Name -eq [Globalization.CultureInfo]::CurrentUICulture.Name })
    $engine = if ($preferred.Count) { $preferred[0] } else { $english[0] }
    $recognizer = [System.Speech.Recognition.SpeechRecognitionEngine]::new($engine)
    $stage = 'grammar'
    $shortTurn = $request.commands -or $request.confirm -or $request.activate
    $recognizer.InitialSilenceTimeout = [TimeSpan]::FromSeconds($(if ($request.commands) { 9 } elseif ($shortTurn) { 6 } else { 8 }))
    $recognizer.BabbleTimeout = [TimeSpan]::FromSeconds($(if ($request.commands) { 10 } elseif ($shortTurn) { 7 } else { 9 }))
    $recognizer.EndSilenceTimeout = [TimeSpan]::FromMilliseconds(900)
    if ($request.confirm -or $request.wake -or $request.activate -or $request.commands) {
        $phrases = if ($request.wake) { @('hello assistant', 'hello kasa', 'hey assistant', 'hey kasa', 'hi assistant', 'hi kasa') }
                   elseif ($request.activate) { @('activate control', 'cancel') }
                   elseif ($request.confirm -and $request.confirmation -eq 'send_message') { @('send message', 'cancel') }
                   elseif ($request.confirm -and $request.confirmation -eq 'yes_no') { @('yes', 'no', 'cancel') }
                   elseif ($request.confirm) { @('copy draft', 'cancel') }
                   else { $request.commands }
        $choices = [System.Speech.Recognition.Choices]::new([string[]] $phrases)
        $builder = [System.Speech.Recognition.GrammarBuilder]::new()
        $builder.Culture = $recognizer.RecognizerInfo.Culture
        $builder.Append($choices)
        $grammar = [System.Speech.Recognition.Grammar]::new($builder)
        $grammar.Name = 'Kasa phrases'
        $recognizer.LoadGrammar($grammar)
        if ($request.commands) {
            # Some desktop recognizers expose command grammars but do not support dictation.
            try {
                $dictation = [System.Speech.Recognition.DictationGrammar]::new()
                $dictation.Weight = 0.65
                $recognizer.LoadGrammar($dictation)
            } catch {
                # Fixed commands remain available on this recognizer.
            }
        }
    } else {
        $recognizer.LoadGrammar([System.Speech.Recognition.DictationGrammar]::new())
    }
    if ($request.emulate) {
        $stage = 'recognition'
        $result = $recognizer.EmulateRecognize([string] $request.emulate)
    } else {
        # Resolve the recording endpoint before announcing that it is ready.
        $stage = 'microphone'
        $recognizer.SetInputToDefaultAudioDevice()
        if ($request.prompt) {
            $stage = 'speech-output'
            $voice = [System.Speech.Synthesis.SpeechSynthesizer]::new()
            # The assistant has a female voice when Windows has one (Zira, or a natural voice).
            try { $voice.SelectVoiceByHints([System.Speech.Synthesis.VoiceGender]::Female) } catch { }
            $voice.Speak([string] $request.prompt)
        } elseif ($request.ready_tone) {
            # Kasa already said the prompt in its own voice: a short tone says the microphone is now open.
            try { [Console]::Beep(880, 90) } catch { }
        }
        $stage = 'recognition'
        # Wake words need a sure match. Free dictation is confirmed by the member afterwards ("copy draft") and
        # commands are matched loosely, so a lower bar keeps Windows from throwing away what it half heard.
        $threshold = if ($request.wake) { 0.60 } elseif ($request.confirm -or $request.activate) { 0.50 } else { 0.40 }
        $best = 0.0
        $wakeDeadline = [DateTime]::UtcNow.AddSeconds(25)
        do {
            $result = $recognizer.Recognize([TimeSpan]::FromSeconds($(if ($request.commands) { 12 } elseif ($shortTurn) { 7 } elseif ($request.wake) { 9 } else { 25 })))
            if ($result -and $result.Confidence -gt $best) { $best = [double] $result.Confidence }
        } while ($request.wake -and [DateTime]::UtcNow -lt $wakeDeadline -and
                 (-not $result -or $result.Confidence -lt $threshold))
        if ($result -and $result.Confidence -lt $threshold) { $result = $null }
    }
    # The answer carries how sure Windows was, never any audio; "unsure" means words were heard but not clearly.
    if ($result) {
        [Console]::WriteLine((@{text = [string] $result.Text; conf = [math]::Round([double] $result.Confidence, 2)} | ConvertTo-Json -Compress))
    } elseif ($best -gt 0) {
        [Console]::WriteLine((@{text = ''; conf = [math]::Round($best, 2); unsure = $true} | ConvertTo-Json -Compress))
    } else {
        [Console]::WriteLine('""')
    }
} catch {
    [Console]::WriteLine((@{error = $stage} | ConvertTo-Json -Compress))
} finally {
    if ($recognizer) { $recognizer.Dispose() }
    if ($voice) { $voice.Dispose() }
}
"""


# The assistant's natural voice (a Kasa setting, set by the runtime), or None for the Windows voice.
NATURAL_VOICE: str | None = None
# Set by the runtime: say a prompt in Kasa's own voice and wait until it is finished. With it the assistant has
# one voice, the one you chose, and speaks at once (19 December: a second Windows voice in a separate program,
# or a natural voice made first, kept the assistant silent for seconds before it talked).
SPEAK_PROMPT: "Callable[[str, Callable[[], bool]], bool] | None" = None
# The opening prompt: a tone instead of words, so the microphone opens at once. On 15 December the spoken
# "Yes. How may I help you?" took seconds to start and people spoke before Kasa was listening (0 words heard).
ATTENTION = "I'm here. How may I help you?"


def listening_tone(first: bool = False) -> None:
    """A short rising tone that means "talk now". Played only after the microphone opens."""
    try:
        import winsound
        if first:
            winsound.Beep(880, 70)
        winsound.Beep(1320, 90)
    except Exception:
        pass
# Requests and dictation are recognized by the downloaded accurate recognizer (natural_listen.py) when True.
NATURAL_LISTEN: bool = False
# Kasa's log (set by the runtime): why the accurate recognizer could not use the microphone, never any audio.
LOG: Callable[[str], None] | None = None
# Retry the accurate recognizer promptly after a device change, without hot-looping a broken device.
MIC_FAILED_AT = 0.0
MIC_RETRY_SECONDS = 15.0


def accurate_mic_usable() -> bool:
    # 0 means it never failed. (Windows' monotonic clock starts at boot, so "now - 0" is under ten minutes just
    # after the PC starts: comparing without this check called a fresh microphone broken.)
    return not MIC_FAILED_AT or time.monotonic() - MIC_FAILED_AT >= MIC_RETRY_SECONDS


def reset_mic_failure() -> None:
    global MIC_FAILED_AT, MIC_PROBLEM
    MIC_FAILED_AT, MIC_PROBLEM = 0.0, ""


def note_recognizer_failure(exc: BaseException) -> None:
    global MIC_FAILED_AT, MIC_PROBLEM
    MIC_FAILED_AT, MIC_PROBLEM = time.monotonic(), ""
    if LOG is not None:
        LOG(f"accurate recognizer failed, Windows recognition used instead: {type(exc).__name__}")


# Words saying why the microphone gives no sound (Windows privacy, no device, a silent device), or "".
MIC_PROBLEM = ""


def note_mic_failure(exc: BaseException) -> None:
    global MIC_FAILED_AT, MIC_PROBLEM
    MIC_FAILED_AT = time.monotonic()
    try:
        from .microphone_check import diagnose
        MIC_PROBLEM = diagnose()
    except Exception:
        MIC_PROBLEM = ""
    if LOG is not None:
        LOG(f"accurate recognizer could not use the microphone, Windows recognition used instead: {type(exc).__name__}")

# What the last listen heard, for the log and for a helpful answer: never the words or any audio.
last: dict = {"heard": False, "words": 0, "conf": None, "unsure": False}

_CONSENT = r"Software\Microsoft\Windows\CurrentVersion\CapabilityAccessManager\ConsentStore\microphone"


def microphone_block() -> str | None:
    """Why Windows will not give Kasa the microphone, read from its privacy settings, or None.

    When the switch is off, the microphone opens without any error and only hears silence, so Kasa waited for
    "Hello Kasa" forever and never said why (14 December 2026). These are the same switches as Settings, Privacy
    and security, Microphone."""
    if os.name != "nt":
        return None
    import winreg

    def denied(root, path: str) -> bool:
        try:
            with winreg.OpenKey(root, path) as key:
                return str(winreg.QueryValueEx(key, "Value")[0]).casefold() == "deny"
        except OSError:
            return False

    if denied(winreg.HKEY_LOCAL_MACHINE, _CONSENT) or denied(winreg.HKEY_CURRENT_USER, _CONSENT):
        return "microphone-off"
    if denied(winreg.HKEY_CURRENT_USER, _CONSENT + r"\NonPackaged") or \
            denied(winreg.HKEY_LOCAL_MACHINE, _CONSENT + r"\NonPackaged"):
        return "microphone-desktop-apps"
    return None


class RecognitionUnavailable(OSError):
    """An assistant-specific failure stage, without microphone audio or transcript."""

    def __init__(self, stage: str) -> None:
        super().__init__(stage)
        self.stage = stage

    @property
    def spoken(self) -> str:
        return {
            "recognizer": "Install an English desktop speech recognition language in Windows.",
            "microphone": "Check the default microphone and allow desktop apps to access it in Windows settings.",
            "microphone-off": "Windows has the microphone turned off. Open Settings, Privacy and security, "
                              "Microphone, and turn on Microphone access.",
            "microphone-desktop-apps": "Windows does not let desktop apps use the microphone. Open Settings, "
                                       "Privacy and security, Microphone, and turn on Let desktop apps access "
                                       "your microphone.",
            "speech-output": "Check that a Windows system voice can speak.",
            "recognizer-response": "The speech recognizer did not return a valid response. Try Kasa Assistant again.",
        }.get(self.stage, "Windows speech recognition could not start. Try opening Kasa Assistant again.")


def listen(prompt: str, *, confirm: bool = False, wake: bool = False, activate: bool = False,
           command: bool = False, emulate: str | None = None, canceled: Callable[[], bool] | None = None,
           confirmation: str = "draft") -> str:
    """Speak before listening. Wake mode waits silently until recognized or canceled."""
    last.update(heard=False, words=0, conf=None, unsure=False)
    stop = canceled or (lambda: False)
    if stop():
        return ""
    if emulate is None:
        blocked = microphone_block()
        if blocked:
            raise RecognitionUnavailable(blocked)
    accurate = NATURAL_LISTEN and accurate_mic_usable() and emulate is None and not (wake or confirm or activate)
    original_prompt = prompt
    if accurate:
        from ..speech import natural_listen
        try:
            if not natural_listen.ready():
                accurate = False
            else:
                natural_listen._load(natural_listen.LANGUAGE)
        except Exception as exc:
            note_recognizer_failure(exc)
            accurate = False
    prompt_spoken = False
    kasa_voice = SPEAK_PROMPT is not None and emulate is None
    if prompt and kasa_voice:
        try:
            prompt_spoken = bool(SPEAK_PROMPT(prompt, stop))
        except Exception:
            prompt_spoken = False
        if stop():
            return ""
        if prompt_spoken:
            prompt = ""
    if prompt and emulate is None and NATURAL_VOICE and not kasa_voice:
        from ..speech.natural_backend import say_and_wait
        try:
            prompt_spoken = say_and_wait(prompt, stop, NATURAL_VOICE)
        except Exception:
            prompt_spoken = False
        if stop():
            return ""
        if prompt_spoken:
            prompt = ""
            time.sleep(0.15)
    if accurate:
        # Kasa's prompt has already been attempted above. If it was interrupted or
        # failed, use the Windows voice once instead of repeating a stuck synth.
        if prompt:
            prompt_spoken = _say_with_windows(prompt, canceled)
            if stop():
                return ""
            if prompt_spoken:
                prompt = ""
            else:
                accurate = False
        if accurate:
            heard = _listen_natural("", command, canceled)
            if heard is not None:
                return heard
        # A failed model/device must never silently drop the answer/prompt.
        prompt = "I'm listening." if prompt_spoken else original_prompt
        if kasa_voice and prompt_spoken:
            prompt = ""  # Kasa already spoke: the tone below says when Windows is listening
    # Any unsaid prompt is now carried into the Windows recognizer request.
    # Do not retry an interrupted or failed Kasa prompt on the same driver.
    if not accurate and prompt_spoken and not prompt and not wake and not kasa_voice:
        prompt = "I'm listening."  # Windows speaks this after its endpoint is configured
    if stop():
        return ""
    powershell = Path(os.environ.get("SystemRoot", r"C:\Windows")) / (
        "System32/WindowsPowerShell/v1.0/powershell.exe"
    )
    script = base64.b64encode(_SCRIPT.encode("utf-16-le")).decode("ascii")
    args = [str(powershell), "-NoProfile", "-NonInteractive", "-EncodedCommand", script]
    request = {"prompt": prompt, "confirm": confirm}
    if kasa_voice and prompt_spoken and not prompt and not wake:
        request["ready_tone"] = True
    if confirm and confirmation in ("yes_no", "send_message"):
        request["confirmation"] = confirmation
    if wake:
        request["wake"] = True
    if activate:
        request["activate"] = True
    if command:
        from ..speech.assistant_actions import KASA_COMMANDS, all_phrases
        from ..speech.assistant_commands import COMMAND_PHRASES
        request["commands"] = all_phrases([COMMAND_PHRASES, KASA_COMMANDS])
    if emulate is not None:
        request["emulate"] = emulate
    payload = json.dumps(request)
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    if canceled is None:
        try:
            result = subprocess.run(args, input=payload, capture_output=True, encoding="utf-8",
                                    timeout=_session_timeout(payload), creationflags=flags, check=True)
        except subprocess.TimeoutExpired:
            return ""  # silence or an expired turn
        except (OSError, subprocess.CalledProcessError):
            raise RecognitionUnavailable("recognizer-response") from None
        output = result.stdout
    else:
        if canceled():
            return ""
        try:
            output = _listen_cancellable(args, payload, flags, canceled, wake)
        except (OSError, subprocess.CalledProcessError):
            raise RecognitionUnavailable("recognizer-response") from None
        if output is None:
            return ""
    if stop():
        return ""
    try:
        text = json.loads(output.strip())
    except (ValueError, AttributeError):
        raise RecognitionUnavailable("recognizer-response") from None
    if isinstance(text, dict) and isinstance(text.get("error"), str):
        raise RecognitionUnavailable(text["error"])
    if isinstance(text, dict):   # {"text": ..., "conf": ..., "unsure": ...}
        conf = text.get("conf")
        last.update(conf=conf if isinstance(conf, (int, float)) else None, unsure=bool(text.get("unsure")))
        text = text.get("text") if isinstance(text.get("text"), str) else ""
    if not isinstance(text, str):
        raise RecognitionUnavailable("recognizer-response")
    heard = " ".join(text.split())
    last.update(heard=bool(heard), words=len(heard.split()))
    return heard


def _say_with_windows(prompt: str, canceled=None) -> bool:
    powershell = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32/WindowsPowerShell/v1.0/powershell.exe"
    script = base64.b64encode(_SCRIPT.encode("utf-16-le")).decode("ascii")
    args = [str(powershell), "-NoProfile", "-NonInteractive", "-EncodedCommand", script]
    payload = json.dumps({"prompt": prompt, "speak_only": True})
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    try:
        if canceled is not None:
            output = _listen_cancellable(args, payload, flags, canceled, False)
            return output is not None and json.loads(output.strip()) == ""
        result = subprocess.run(args, input=payload, capture_output=True, encoding="utf-8",
                                timeout=_session_timeout(payload), creationflags=flags, check=True)
        return json.loads(result.stdout.strip()) == ""
    except (OSError, ValueError, subprocess.SubprocessError):
        return False


def _listen_natural(prompt: str, command: bool, canceled: Callable[[], bool] | None) -> str | None:
    """Say the prompt (if not said yet), then recognize with the accurate recognizer. None means it could not
    run, so Windows recognition is used instead; a microphone problem is reported like Windows'."""
    from ..speech import natural_listen
    if not natural_listen.ready():
        return None
    stop = canceled or (lambda: False)
    try:
        natural_listen._load(natural_listen.LANGUAGE)  # loaded before the prompt, so nothing said right after it is lost
    except Exception:
        return None
    if prompt:
        if not _say_with_windows(prompt, canceled):
            return None
        time.sleep(0.15)
    if stop():
        return ""
    speech_detected = False

    def on_speech():
        nonlocal speech_detected
        speech_detected = True

    try:
        heard = natural_listen.listen(stop, dictation=not command, on_ready=listening_tone,
                                     on_speech=on_speech)
    except OSError as exc:
        note_mic_failure(exc)
        return None  # Windows recognition listens instead (the prompt has already been said)
    except Exception as exc:
        note_recognizer_failure(exc)
        return None
    if stop():
        return ""
    reset_mic_failure()
    heard = " ".join(heard.split())
    last.update(heard=bool(heard), words=len(heard.split()), conf=None,
                unsure=speech_detected and not heard)
    return heard


def _session_timeout(payload: str) -> float:
    # A follow-up answer can be much longer than the opening greeting. Give it time to finish
    # before the recognizer's own listen timeout, while still bounding stalled processes.
    try:
        request = json.loads(payload)
        prompt = request.get("prompt", "")
        if request.get("emulate"):
            # Test/emulation launches System.Speech and builds a large grammar
            # on shared CI hardware; this is not the live microphone deadline.
            return 60.0
        short = bool(request.get("confirm") or request.get("activate"))
        if request.get("commands"):
            return min(180.0, 20.0 + len(prompt or "") / 8.0)
    except (ValueError, AttributeError):
        prompt, short = "", False
    # Bound command and confirmation stalls without truncating long spoken prompts or dictation.
    return min(180.0, (15.0 if short else 35.0) + len(prompt or "") / 8.0)


def _listen_cancellable(args, payload, flags, canceled, wake) -> str | None:
    deadline = time.monotonic() + _session_timeout(payload)
    with subprocess.Popen(args, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                          encoding="utf-8", creationflags=flags) as process:
        first_input = payload
        try:
            while not canceled():
                if deadline is not None and time.monotonic() >= deadline:
                    # Windows recognition waited 35 seconds without a result: that is silence (or only noise), not a
                    # broken recognizer. Raising here ended the conversation after one answer (15 December, 08:09).
                    last.update(heard=False, words=0, conf=None, unsure=False)
                    return None
                try:
                    output, _ = process.communicate(input=first_input, timeout=0.2)
                except subprocess.TimeoutExpired:
                    first_input = None
                    continue
                if process.returncode:
                    raise subprocess.CalledProcessError(process.returncode, args)
                return output
            return None
        finally:
            if process.poll() is None:
                process.kill()
                process.wait()

