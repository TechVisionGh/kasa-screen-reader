"""On-device Windows desktop speech recognition for an explicit Kasa session."""

from __future__ import annotations

import base64
import json
import os
import queue
import subprocess
import threading
from contextlib import suppress

_SCRIPT = r'''
$ErrorActionPreference = 'Stop'
[Console]::InputEncoding = [Text.Encoding]::UTF8
[Console]::OutputEncoding = [Text.Encoding]::UTF8
function Reply($object) {
    [Console]::Out.WriteLine(($object | ConvertTo-Json -Compress))
    [Console]::Out.Flush()
}
$engine = $null
try {
    Add-Type -AssemblyName System.Speech
    $recognizers = @([System.Speech.Recognition.SpeechRecognitionEngine]::InstalledRecognizers())
    if ($recognizers.Count -eq 0) { throw 'No offline desktop speech recognition language is installed.' }
    $culture = [Globalization.CultureInfo]::CurrentUICulture.Name
    $info = $recognizers | Where-Object { $_.Culture.Name -eq $culture } | Select-Object -First 1
    if ($null -eq $info) {
        $info = $recognizers | Where-Object { $_.Culture.TwoLetterISOLanguageName -eq 'en' } | Select-Object -First 1
    }
    if ($null -eq $info) { $info = $recognizers[0] }
    $engine = New-Object System.Speech.Recognition.SpeechRecognitionEngine -ArgumentList $info
    $engine.SetInputToDefaultAudioDevice()
    $engine.InitialSilenceTimeout = [TimeSpan]::FromSeconds(6)
    $engine.EndSilenceTimeout = [TimeSpan]::FromMilliseconds(650)
    $engine.EndSilenceTimeoutAmbiguous = [TimeSpan]::FromMilliseconds(950)
    $engine.BabbleTimeout = [TimeSpan]::FromSeconds(8)
    Reply @{ready = $true}
    while ($null -ne ($mode = [Console]::ReadLine())) {
        if ($mode -eq 'quit') { break }
        $engine.UnloadAllGrammars()
        if ($mode -eq 'confirm') {
            $choices = New-Object System.Speech.Recognition.Choices
            $choices.Add([string[]]@('yes', 'no', 'cancel'))
            $builder = New-Object System.Speech.Recognition.GrammarBuilder
            $builder.Culture = $info.Culture
            $builder.Append($choices)
            $grammar = New-Object System.Speech.Recognition.Grammar -ArgumentList $builder
        } else {
            $grammar = New-Object System.Speech.Recognition.DictationGrammar
        }
        $engine.LoadGrammar($grammar)
        $result = $engine.Recognize([TimeSpan]::FromSeconds(12))
        if ($null -eq $result) { Reply @{text = ''; confidence = 0} }
        else { Reply @{text = $result.Text; confidence = $result.Confidence} }
    }
} catch {
    Reply @{error = $_.Exception.Message}
} finally {
    if ($null -ne $engine) { $engine.Dispose() }
}
'''


class LocalVoice:
    def __init__(self, canceled: threading.Event):
        self._canceled = canceled
        self._messages: queue.Queue = queue.Queue()
        ps = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "System32", "WindowsPowerShell", "v1.0", "powershell.exe")
        script = base64.b64encode(_SCRIPT.encode("utf-16-le")).decode("ascii")
        self._proc = subprocess.Popen([ps, "-NoProfile", "-NonInteractive", "-EncodedCommand", script],
                                      stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                      creationflags=0x08000000)
        threading.Thread(target=self._read, daemon=True, name="kasa-local-microphone").start()

    def _read(self):
        try:
            for line in self._proc.stdout:
                self._messages.put(json.loads(line.decode("utf-8-sig")))
        except (OSError, ValueError):
            pass
        finally:
            self._messages.put({"error": "The Windows speech recognition session closed."})

    def _receive(self, timeout):
        import time
        deadline = time.monotonic() + timeout
        while not self._canceled.is_set() and time.monotonic() < deadline:
            try:
                result = self._messages.get(timeout=0.1)
            except queue.Empty:
                continue
            if "error" in result:
                raise RuntimeError(result["error"])
            return result
        return {}

    def ready(self):
        return self._receive(12).get("ready", False)

    def listen(self, mode):
        if self._canceled.is_set():
            return "", 0.0
        self._proc.stdin.write((mode + "\n").encode("ascii"))
        self._proc.stdin.flush()
        result = self._receive(16)
        return result.get("text", ""), float(result.get("confidence", 0))

    def close(self):
        with suppress(OSError):
            self._proc.kill()
        with suppress(OSError, subprocess.TimeoutExpired):
            self._proc.wait(timeout=2)
        for pipe in (self._proc.stdin, self._proc.stdout):
            with suppress(OSError):
                pipe.close()
