"""Local Windows desktop speech recognition, with a bounded microphone session."""
from __future__ import annotations

import base64
import json
import os
from pathlib import Path
import subprocess


_SCRIPT = r"""
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = New-Object System.Text.UTF8Encoding($false)
[Console]::InputEncoding = New-Object System.Text.UTF8Encoding($false)
$request = [Console]::In.ReadToEnd() | ConvertFrom-Json
Add-Type -AssemblyName System.Speech
$voice = [System.Speech.Synthesis.SpeechSynthesizer]::new()
try {
    $voice.Speak([string] $request.prompt)
    $recognizer = [System.Speech.Recognition.SpeechRecognitionEngine]::new()
    try {
        $recognizer.SetInputToDefaultAudioDevice()
        $recognizer.InitialSilenceTimeout = [TimeSpan]::FromSeconds(6)
        $recognizer.EndSilenceTimeout = [TimeSpan]::FromMilliseconds(900)
        if ($request.confirm) {
            $choices = [System.Speech.Recognition.Choices]::new([string[]] @('copy draft', 'cancel'))
            $builder = [System.Speech.Recognition.GrammarBuilder]::new($choices)
            $builder.Culture = $recognizer.RecognizerInfo.Culture
            $recognizer.LoadGrammar([System.Speech.Recognition.Grammar]::new($builder))
        } else {
            $recognizer.LoadGrammar([System.Speech.Recognition.DictationGrammar]::new())
        }
        $result = $recognizer.Recognize([TimeSpan]::FromSeconds(7))
        if ($result -and $result.Confidence -ge 0.55) {
            [Console]::WriteLine(([string] $result.Text | ConvertTo-Json -Compress))
        } else {
            [Console]::WriteLine('""')
        }
    } finally {
        $recognizer.Dispose()
    }
} finally {
    $voice.Dispose()
}
"""


def listen(prompt: str, *, confirm: bool = False) -> str:
    """Speak the prompt before opening the mic, then return local recognition output."""
    powershell = Path(os.environ.get("SystemRoot", r"C:\Windows")) / (
        "System32/WindowsPowerShell/v1.0/powershell.exe"
    )
    script = base64.b64encode(_SCRIPT.encode("utf-16-le")).decode("ascii")
    result = subprocess.run(
        [str(powershell), "-NoProfile", "-NonInteractive", "-EncodedCommand", script],
        input=json.dumps({"prompt": prompt, "confirm": confirm}),
        capture_output=True,
        encoding="utf-8",
        timeout=35,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        check=True,
    )
    text = json.loads(result.stdout.strip())
    return " ".join(text.split()) if isinstance(text, str) else ""
