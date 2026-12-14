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
    $stage = 'recognizer'
    $english = @([System.Speech.Recognition.SpeechRecognitionEngine]::InstalledRecognizers() |
                 Where-Object { $_.Culture.TwoLetterISOLanguageName -eq 'en' })
    if ($english.Count -eq 0) { throw 'An English desktop speech recognizer is required.' }
    $preferred = @($english | Where-Object { $_.Culture.Name -eq [Globalization.CultureInfo]::CurrentUICulture.Name })
    $engine = if ($preferred.Count) { $preferred[0] } else { $english[0] }
    $recognizer = [System.Speech.Recognition.SpeechRecognitionEngine]::new($engine)
    $stage = 'grammar'
    $recognizer.InitialSilenceTimeout = [TimeSpan]::FromSeconds(6)
    $recognizer.BabbleTimeout = [TimeSpan]::FromSeconds(9)
    $recognizer.EndSilenceTimeout = [TimeSpan]::FromMilliseconds(900)
    if ($request.confirm -or $request.wake -or $request.activate) {
        $phrases = if ($request.wake) { @('hello assistant', 'hello kasa') }
                   elseif ($request.activate) { @('activate control', 'cancel') }
                   else { @('copy draft', 'cancel') }
        $choices = [System.Speech.Recognition.Choices]::new([string[]] $phrases)
        $builder = [System.Speech.Recognition.GrammarBuilder]::new()
        $builder.Culture = $recognizer.RecognizerInfo.Culture
        $builder.Append($choices)
        $recognizer.LoadGrammar([System.Speech.Recognition.Grammar]::new($builder))
    } else {
        $recognizer.LoadGrammar([System.Speech.Recognition.DictationGrammar]::new())
    }
    if ($request.emulate) {
        $stage = 'recognition'
        $result = $recognizer.EmulateRecognize([string] $request.emulate)
    } else {
        $stage = 'microphone'
        $recognizer.SetInputToDefaultAudioDevice()
        if ($request.prompt) {
            $stage = 'speech-output'
            $voice = [System.Speech.Synthesis.SpeechSynthesizer]::new()
            $voice.Speak([string] $request.prompt)
        }
        $stage = 'recognition'
        $threshold = if ($request.wake) { 0.60 } else { 0.55 }
        do {
            $result = $recognizer.Recognize([TimeSpan]::FromSeconds(7))
        } while ($request.wake -and (-not $result -or $result.Confidence -lt $threshold))
        if ($result -and $result.Confidence -lt $threshold) { $result = $null }
    }
    if ($result) {
        [Console]::WriteLine(([string] $result.Text | ConvertTo-Json -Compress))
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
            "speech-output": "Check that a Windows system voice can speak.",
        }.get(self.stage, "Windows speech recognition could not start. Try opening Kasa Assistant again.")


def listen(prompt: str, *, confirm: bool = False, wake: bool = False, activate: bool = False,
           emulate: str | None = None, canceled: Callable[[], bool] | None = None) -> str:
    """Speak before listening. Wake mode waits silently until recognized or canceled."""
    powershell = Path(os.environ.get("SystemRoot", r"C:\Windows")) / (
        "System32/WindowsPowerShell/v1.0/powershell.exe"
    )
    script = base64.b64encode(_SCRIPT.encode("utf-16-le")).decode("ascii")
    args = [str(powershell), "-NoProfile", "-NonInteractive", "-EncodedCommand", script]
    request = {"prompt": prompt, "confirm": confirm}
    if wake:
        request["wake"] = True
    if activate:
        request["activate"] = True
    if emulate is not None:
        request["emulate"] = emulate
    payload = json.dumps(request)
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    if canceled is None:
        result = subprocess.run(args, input=payload, capture_output=True, encoding="utf-8",
                                timeout=35, creationflags=flags, check=True)
        output = result.stdout
    else:
        if canceled():
            return ""
        output = _listen_cancellable(args, payload, flags, canceled, wake)
        if output is None:
            return ""
    text = json.loads(output.strip())
    if isinstance(text, dict) and isinstance(text.get("error"), str):
        raise RecognitionUnavailable(text["error"])
    return " ".join(text.split()) if isinstance(text, str) else ""


def _listen_cancellable(args, payload, flags, canceled, wake) -> str | None:
    deadline = None if wake else time.monotonic() + 35
    with subprocess.Popen(args, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                          encoding="utf-8", creationflags=flags) as process:
        first_input = payload
        try:
            while not canceled():
                if deadline is not None and time.monotonic() >= deadline:
                    raise subprocess.TimeoutExpired(args, 35)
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
