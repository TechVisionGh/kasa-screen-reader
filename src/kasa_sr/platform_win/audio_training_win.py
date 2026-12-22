"""Accessible native Kasa audio training dialog and speech event dispatch."""
from __future__ import annotations

import json
import os
import subprocess
import threading

from ..core.audio_training import render_lessons, start_index
from ..speech.speech_engine import SpeechPriority

TITLE = "Kasa audio training"
_OPEN = threading.Lock()

_SCRIPT = r"""
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Windows.Forms
[Console]::OutputEncoding = [Text.Encoding]::UTF8
$d = [Console]::ReadLine() | ConvertFrom-Json
$f = New-Object Windows.Forms.Form
$f.Text = 'Kasa audio training'
$f.StartPosition = 'CenterScreen'
$f.AutoScaleMode = 'Dpi'
$f.ClientSize = New-Object Drawing.Size(900, 615)
$f.MinimumSize = New-Object Drawing.Size(720, 560)
$f.KeyPreview = $true

function Send-Event($action) {
    $msg = @{ action = $action; index = $list.SelectedIndex }
    [Console]::WriteLine((ConvertTo-Json -InputObject $msg -Compress))
    [Console]::Out.Flush()
}
function Add-Label($text, $x, $y, $w) {
    $l = New-Object Windows.Forms.Label
    $l.Text = $text
    $l.SetBounds($x, $y, $w, 23)
    $f.Controls.Add($l)
}
function Add-Button($text, $name, $x, $y, $w, $index) {
    $b = New-Object Windows.Forms.Button
    $b.Text = $text
    $b.AccessibleName = $name
    $b.SetBounds($x, $y, $w, 32)
    $b.Anchor = 'Bottom, Left'
    $b.TabIndex = $index
    $f.Controls.Add($b)
    return $b
}
Add-Label 'Choose a lesson, then press Enter or Alt+L to listen.' 12 12 870
$list = New-Object Windows.Forms.ListBox
$list.AccessibleName = 'Training lessons'
$list.SetBounds(12, 40, 330, 390)
$list.Anchor = 'Top, Bottom, Left'
$list.TabIndex = 0
foreach ($lesson in $d.lessons) { [void] $list.Items.Add([string] $lesson.title) }
$f.Controls.Add($list)
$transcript = New-Object Windows.Forms.TextBox
$transcript.AccessibleName = 'Lesson transcript, read only'
$transcript.Multiline = $true
$transcript.ReadOnly = $true
$transcript.ScrollBars = 'Vertical'
$transcript.SetBounds(354, 40, 534, 390)
$transcript.Anchor = 'Top, Bottom, Left, Right'
$transcript.TabIndex = 1
$f.Controls.Add($transcript)
$play = Add-Button '&Listen or repeat' 'Listen or repeat lesson' 12 443 160 2
$stop = Add-Button '&Stop audio' 'Stop lesson audio' 180 443 145 3
$previous = Add-Button '&Previous lesson' 'Previous lesson' 333 443 155 4
$next = Add-Button '&Next lesson' 'Next lesson' 496 443 145 5
$close = Add-Button '&Close' 'Close audio training' 649 443 130 9
$practiceLabel = New-Object Windows.Forms.Label
$practiceLabel.Text = 'Practice here: type, move between controls, use Space or Enter.'
$practiceLabel.SetBounds(12, 493, 870, 24)
$practiceLabel.Anchor = 'Bottom, Left'
$f.Controls.Add($practiceLabel)
$practice = New-Object Windows.Forms.TextBox
$practice.AccessibleName = 'Training practice text box'
$practice.SetBounds(12, 522, 600, 27)
$practice.Anchor = 'Bottom, Left, Right'
$practice.TabIndex = 6
$f.Controls.Add($practice)
$check = New-Object Windows.Forms.CheckBox
$check.Text = 'Practice check box'
$check.AccessibleName = 'Practice check box'
$check.SetBounds(12, 563, 195, 27)
$check.Anchor = 'Bottom, Left'
$check.TabIndex = 7
$f.Controls.Add($check)
$exercise = Add-Button 'Practice button' 'Practice button' 225 558 170 8
$list.Add_SelectedIndexChanged({
    if ($list.SelectedIndex -ge 0) {
        $transcript.Text = [string] $d.lessons[$list.SelectedIndex].text
        Send-Event 'select'
    }
})
$play.Add_Click({ Send-Event 'play' })
$stop.Add_Click({ Send-Event 'stop' })
$previous.Add_Click({ if ($list.SelectedIndex -gt 0) { $list.SelectedIndex-- }; $list.Focus() })
$next.Add_Click({ if ($list.SelectedIndex -lt ($list.Items.Count - 1)) { $list.SelectedIndex++ }; $list.Focus() })
$exercise.Add_Click({ Send-Event 'practice' })
$close.Add_Click({ $f.Close() })
$f.Add_KeyDown({
    param($sender, $e)
    if ($e.KeyCode -eq 'Escape') { $e.Handled = $true; $e.SuppressKeyPress = $true; $f.Close() }
    elseif ($e.KeyCode -eq 'Enter' -and $list.Focused) {
        $e.Handled = $true; $e.SuppressKeyPress = $true; Send-Event 'play'
    }
})
$f.Add_Deactivate({ Send-Event 'stop' })
$f.Add_FormClosing({ Send-Event 'stop' })
# A trainer must not outlive the screen reader when Kasa is shut down.
$timer = New-Object Windows.Forms.Timer
$timer.Interval = 1000
$timer.Add_Tick({ if (-not (Get-Process -Id $d.parent -ErrorAction SilentlyContinue)) { $f.Close() } })
$f.Add_Shown({
    $f.Activate(); $list.Focus(); $timer.Start()
    if ($d.selftest) {
        [Windows.Forms.Application]::DoEvents()
        if ($list.AccessibleName -ne 'Training lessons' -or -not $transcript.ReadOnly -or
            $practice.AccessibleName -ne 'Training practice text box') { throw 'Training controls missing' }
        $play.PerformClick()
        $next.PerformClick()
        $exercise.PerformClick()
        $stop.PerformClick()
        $f.Close()
    }
})
$list.SelectedIndex = [Math]::Max(0, [Math]::Min($list.Items.Count - 1, [int] $d.selected))
[void] $f.ShowDialog()
$timer.Stop()
$timer.Dispose()
$f.Dispose()
"""


def events(data):
    """Only action and lesson position cross the pipe. No practice text is transmitted."""
    import base64
    encoded = base64.b64encode(_SCRIPT.encode("utf-16-le")).decode("ascii")
    proc = subprocess.Popen(["powershell.exe", "-NoProfile", "-STA", "-EncodedCommand", encoded],
                            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    try:
        proc.stdin.write((json.dumps(data, ensure_ascii=True) + "\n").encode("ascii"))
        proc.stdin.close()
        for line in proc.stdout:
            try:
                event = json.loads(line.decode("utf-8-sig"))
            except (UnicodeError, ValueError):
                continue
            if isinstance(event, dict):
                yield event
        if proc.wait() != 0:
            raise OSError("Audio training dialog failed")
    finally:
        if proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=2)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()
        proc.stdout.close()


class Narration:
    """Stop only the tutorial utterance, never unrelated focus speech."""
    def __init__(self, speech):
        self.speech = speech
        self.record = None

    def stop(self):
        if self.record is not None:
            self.speech.cancel_utterance(self.record)
            self.record = None

    def play(self, words):
        self.stop()
        self.record = self.speech.speak(words, priority=SpeechPriority.DIRECT_REQUEST,
                                        app_name="Kasa audio training")


def run_audio_training(runtime, event_source=events):
    if getattr(runtime, "secure", False) or runtime._stop.is_set():
        return
    if getattr(runtime, "_box_title", "") or not _OPEN.acquire(blocking=False):
        runtime.say("Close the current Kasa dialog or return to the open audio training window.")
        return
    narration = Narration(runtime.sr.speech)
    try:
        profile, _, modifier = runtime._profile_choice()
        lessons = render_lessons(runtime.sr.input_manager.bindings, profile, modifier)
        st = runtime.sr.settings
        saved = getattr(st, "audio_training_lesson", "")
        selected = start_index(lessons, saved)
        data = {"lessons": lessons, "selected": selected, "parent": os.getpid()}
        with_event_source = event_source(data)
        try:
            for event in with_event_source:
                if runtime._stop.is_set():
                    break
                action = event.get("action")
                i = event.get("index")
                if action == "stop":
                    narration.stop()
                elif type(i) is int and 0 <= i < len(lessons):
                    if action in ("select", "play"):
                        st.audio_training_lesson = lessons[i]["id"]
                        narration.stop()
                        if action == "play":
                            lesson = lessons[i]
                            narration.play(lesson["title"] + ". " + lesson["text"])
                    elif action == "practice":
                        narration.play("Well done. You activated the practice button. Nothing outside training was changed.")
        finally:
            close = getattr(with_event_source, "close", None)
            if close:
                close()
        if getattr(st, "audio_training_lesson", "") != saved:
            runtime._save_settings_soon()
    except (OSError, ValueError, RuntimeError):
        runtime.say("Kasa could not open audio training. Try again from the Help page.")
    finally:
        try:
            narration.stop()
        finally:
            _OPEN.release()
