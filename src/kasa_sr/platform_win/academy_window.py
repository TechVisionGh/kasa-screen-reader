"""The Kasa Academy window and its typing-practice window, as PowerShell Windows Forms scripts.

Both windows talk to Kasa the same way: they write one word per line on their output (UNIT 2 3, PLAY, QUIZ,
TYPED ...), and Kasa writes a small state file that they read every 0.4 seconds, to tick off finished lessons,
move to the next lesson, or show the next line to type. Their text comes from a data file, so the course text
never meets Windows' command line limit.
"""
from __future__ import annotations

import base64
import json
import os
import tempfile
from typing import Optional

ACADEMY_SCRIPT = r"""
Add-Type -AssemblyName System.Windows.Forms; Add-Type -AssemblyName System.Drawing
[Console]::OutputEncoding = [Text.Encoding]::UTF8
$data = Get-Content -Raw -Encoding UTF8 $env:KASA_ACADEMY_DATA | ConvertFrom-Json
$statePath = $env:KASA_ACADEMY_STATE
function Send($s) { [Console]::Out.WriteLine($s); [Console]::Out.Flush() }
$script:busy = $false; $script:seen = 0; $script:selSeen = 0
$f = New-Object Windows.Forms.Form; $f.Text = $data.title; $f.StartPosition = 'CenterScreen'; $f.KeyPreview = $true
$f.ClientSize = New-Object Drawing.Size(680, 600); $f.AutoScaleMode = 'Dpi'; $f.MinimumSize = New-Object Drawing.Size(480, 420)
$hint = New-Object Windows.Forms.Label; $hint.SetBounds(12, 6, 656, 34); $hint.Anchor = 13
$hint.Text = 'Choose a course and a lesson. Tab to the text to read it, or press the Spacebar to listen. Alt R practises, Alt Q asks the questions, Alt N goes to the next lesson.'
$lc = New-Object Windows.Forms.Label; $lc.SetBounds(12, 42, 656, 18); $lc.Text = '&Courses:'; $lc.Anchor = 13
$c = New-Object Windows.Forms.ListBox; $c.SetBounds(12, 62, 656, 96); $c.Anchor = 13; $c.AccessibleName = 'Courses'
$lu = New-Object Windows.Forms.Label; $lu.SetBounds(12, 162, 656, 18); $lu.Text = '&Lessons:'; $lu.Anchor = 13
$u = New-Object Windows.Forms.ListBox; $u.SetBounds(12, 182, 656, 112); $u.Anchor = 13; $u.AccessibleName = 'Lessons'
$lt = New-Object Windows.Forms.Label; $lt.SetBounds(12, 298, 656, 18); $lt.Text = 'Lesson &text:'; $lt.Anchor = 13
$r = New-Object Windows.Forms.RichTextBox; $r.SetBounds(12, 318, 656, 226); $r.Anchor = 15
$r.ReadOnly = $true; $r.WordWrap = $true; $r.DetectUrls = $false; $r.HideSelection = $false
$r.BackColor = [Drawing.SystemColors]::Window; $r.AccessibleName = 'Lesson text'
$r.Font = New-Object Drawing.Font('Segoe UI', 12)
$c.Items.AddRange([object[]]$data.courses)
$c.Add_SelectedIndexChanged({
    if ($script:busy) { return }
    $i = $c.SelectedIndex; if ($i -lt 0) { return }
    $script:busy = $true; $u.Items.Clear(); $u.Items.AddRange([object[]]$data.units[$i]); $script:busy = $false
    Send "COURSE $i"; $u.SelectedIndex = 0
})
$u.Add_SelectedIndexChanged({
    if ($script:busy) { return }
    $i = $c.SelectedIndex; $j = $u.SelectedIndex; if ($i -lt 0 -or $j -lt 0) { return }
    $r.Lines = [string[]]$data.texts[$i][$j]; $r.Select(0, 0)
    $prac.Enabled = [bool]$data.practice[$i][$j]
    $quiz.Enabled = [bool]$data.quiz[$i][$j]
    Send "UNIT $i $j"
})
$r.Add_Enter({ Send 'READ' })
function Btn($text, $x, $word) {
    $b = New-Object Windows.Forms.Button; $b.SetBounds($x, 552, 104, 36); $b.Anchor = 6; $b.Text = $text
    $b.Tag = $word; $b.Add_Click({ param($s, $e) [Console]::Out.WriteLine([string]$s.Tag); [Console]::Out.Flush() })
    return $b
}
$play = Btn '&Play' 12 'TOGGLE'
$prac = Btn 'P&ractise' 122 'PRACTISE'
$quiz = Btn '&Questions' 232 'QUIZ'
$next = Btn '&Next lesson' 342 'NEXT'
$prog = Btn 'Progr&ess' 452 'PROGRESS'
$close = New-Object Windows.Forms.Button; $close.SetBounds(564, 552, 104, 36); $close.Anchor = 10; $close.Text = 'Close'
$close.Add_Click({ $f.Close() }); $f.CancelButton = $close
$f.Add_KeyDown({ param($s, $e)
    if ($e.KeyCode -eq 'Space' -and -not $e.Alt -and -not $e.Control -and -not ($f.ActiveControl -is [Windows.Forms.Button])) {
        Send 'TOGGLE'; $e.SuppressKeyPress = $true }
})
$f.Add_Deactivate({ Send 'BLUR' })
$f.Add_FormClosed({ Send 'CLOSED' })
$timer = New-Object Windows.Forms.Timer; $timer.Interval = 400
$timer.Add_Tick({
    try {
        if (-not (Test-Path $statePath)) { return }
        $st = Get-Content -Raw -Encoding UTF8 $statePath | ConvertFrom-Json
        if ($st.seq -eq $script:seen) { return }
        $script:seen = $st.seq; $script:busy = $true
        for ($k = 0; $k -lt $st.courses.Count; $k++) { if ($c.Items[$k] -ne $st.courses[$k]) { $c.Items[$k] = $st.courses[$k] } }
        $data.units = $st.units
        $i = $c.SelectedIndex
        if ($i -ge 0) { for ($k = 0; $k -lt $st.units[$i].Count; $k++) { if ($u.Items[$k] -ne $st.units[$i][$k]) { $u.Items[$k] = $st.units[$i][$k] } } }
        $script:busy = $false
        if ($st.selseq -ne $script:selSeen -and $st.select) {
            $script:selSeen = $st.selseq
            $ci = [int]$st.select[0]; $ui = [int]$st.select[1]
            if ($c.SelectedIndex -ne $ci) { $c.SelectedIndex = $ci }
            $u.SelectedIndex = $ui; $f.Activate(); $u.Focus()
        }
    } catch { $script:busy = $false }
})
$f.Controls.AddRange(@($hint, $lc, $c, $lu, $u, $lt, $r, $play, $prac, $quiz, $next, $prog, $close))
$tab = 0
foreach ($control in @($c, $u, $r, $play, $prac, $quiz, $next, $prog, $close)) {
    $control.TabIndex = $tab; $tab++
}
$play.AccessibleName = 'Play or pause lesson audio'
$prac.AccessibleName = 'Practise this lesson'
$quiz.AccessibleName = 'Answer lesson questions'
$next.AccessibleName = 'Next lesson'
$prog.AccessibleName = 'Report course progress'
$f.Add_Shown({
    $timer.Start(); $f.Activate()
    $ci = [int]$data.start[0]; $ui = [int]$data.start[1]
    $c.SelectedIndex = $ci; $u.SelectedIndex = $ui; $u.Focus()
})
[void]$f.ShowDialog()
"""

TYPING_TITLE = "Kasa Academy typing practice"

TYPING_SCRIPT = r"""
Add-Type -AssemblyName System.Windows.Forms; Add-Type -AssemblyName System.Drawing
[Console]::OutputEncoding = [Text.Encoding]::UTF8
$statePath = $env:KASA_ACADEMY_STATE
function Send($s) { [Console]::Out.WriteLine($s); [Console]::Out.Flush() }
$script:seen = -1; $script:watch = New-Object Diagnostics.Stopwatch
$f = New-Object Windows.Forms.Form; $f.Text = 'Kasa Academy typing practice'; $f.StartPosition = 'CenterScreen'
$f.ClientSize = New-Object Drawing.Size(640, 260); $f.KeyPreview = $true
$big = New-Object Drawing.Font('Segoe UI', 18)
$lp = New-Object Windows.Forms.Label; $lp.SetBounds(12, 10, 616, 22); $lp.Text = 'Type this line, then press Enter:'
$line = New-Object Windows.Forms.TextBox; $line.SetBounds(12, 34, 616, 40); $line.ReadOnly = $true; $line.Font = $big
$line.AccessibleName = 'Line to type'; $line.TabStop = $false
$lb = New-Object Windows.Forms.Label; $lb.SetBounds(12, 86, 616, 22); $lb.Text = '&Your typing:'
$box = New-Object Windows.Forms.TextBox; $box.SetBounds(12, 110, 616, 40); $box.Font = $big; $box.AccessibleName = 'Your typing'
$box.Add_TextChanged({ if (-not $script:watch.IsRunning -and $box.Text.Length -gt 0) { $script:watch.Start() } })
$box.Add_KeyDown({ param($s, $e)
    if ($e.KeyCode -eq 'Return') {
        $e.SuppressKeyPress = $true
        $ms = [int]$script:watch.ElapsedMilliseconds; $script:watch.Reset()
        Send ('TYPED ' + $ms + ' ' + [Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes($box.Text)))
        $box.Clear()
    }
})
$again = New-Object Windows.Forms.Button; $again.SetBounds(12, 200, 200, 36); $again.Text = '&Say the line again'
$again.Add_Click({ Send 'AGAIN'; $box.Focus() })
$close = New-Object Windows.Forms.Button; $close.SetBounds(428, 200, 200, 36); $close.Text = 'Close practice'
$close.Add_Click({ $f.Close() }); $f.CancelButton = $close
$timer = New-Object Windows.Forms.Timer; $timer.Interval = 300
$timer.Add_Tick({
    try {
        if (-not (Test-Path $statePath)) { return }
        $st = Get-Content -Raw -Encoding UTF8 $statePath | ConvertFrom-Json
        if ($st.seq -eq $script:seen) { return }
        $script:seen = $st.seq; $line.Text = $st.line
        if ($st.done) { $timer.Stop(); $f.Close() }
    } catch { }
})
$f.Controls.AddRange(@($lp, $line, $lb, $box, $again, $close))
$f.Add_Shown({ $timer.Start(); $f.Activate(); $box.Focus() })
$f.Add_FormClosed({ Send 'CLOSED' })
[void]$f.ShowDialog()
"""


def _tmp(name: str) -> str:
    return os.path.join(tempfile.gettempdir(), name)


class StateFile:
    """The small JSON file Kasa writes for a window to pick up."""

    def __init__(self, name: str) -> None:
        self.path = _tmp(name)
        self.seq = 0
        try:
            os.remove(self.path)
        except OSError:
            pass

    def write(self, **values) -> None:
        self.seq += 1
        values["seq"] = self.seq
        tmp = self.path + ".tmp"
        try:
            with open(tmp, "w", encoding="utf-8") as fh:
                json.dump(values, fh, ensure_ascii=True)
            os.replace(tmp, self.path)
        except OSError:
            pass


def write_data(data: dict) -> str:
    path = _tmp("kasa-academy-data.json")
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(data, fh, ensure_ascii=True)
    return path


def typed_text(token: str) -> Optional[tuple]:
    """'TYPED 5120 aGVsbG8=' -> (5.12 seconds, 'hello'); None if it is not a typed line."""
    parts = token.split(" ", 2)
    if len(parts) < 2 or parts[0] != "TYPED":
        return None
    try:
        ms = int(parts[1])
        text = base64.b64decode(parts[2]).decode("utf-8") if len(parts) > 2 and parts[2] else ""
    except (ValueError, UnicodeDecodeError):
        return None
    return ms / 1000.0, text


# A list on top and its text below, for long things to read in order, such as What's new in every version.
READER_SCRIPT = r"""
Add-Type -AssemblyName System.Windows.Forms; Add-Type -AssemblyName System.Drawing
[Console]::OutputEncoding = [Text.Encoding]::UTF8
$data = Get-Content -Raw -Encoding UTF8 $env:KASA_READER_DATA | ConvertFrom-Json
$f = New-Object Windows.Forms.Form; $f.Text = $data.title; $f.StartPosition = 'CenterScreen'
$f.ClientSize = New-Object Drawing.Size(680, 560); $f.MinimumSize = New-Object Drawing.Size(460, 360)
$hint = New-Object Windows.Forms.Label; $hint.SetBounds(12, 6, 656, 34); $hint.Anchor = 13; $hint.Text = $data.hint
$ll = New-Object Windows.Forms.Label; $ll.SetBounds(12, 42, 656, 18); $ll.Anchor = 13; $ll.Text = $data.list_label
$l = New-Object Windows.Forms.ListBox; $l.SetBounds(12, 62, 656, 200); $l.Anchor = 13; $l.AccessibleName = $data.list_label.Replace('&', '').TrimEnd(':')
$l.Items.AddRange([object[]]$data.items)
$lt = New-Object Windows.Forms.Label; $lt.SetBounds(12, 266, 656, 18); $lt.Anchor = 13; $lt.Text = '&Details:'
$r = New-Object Windows.Forms.RichTextBox; $r.SetBounds(12, 286, 656, 220); $r.Anchor = 15
$r.ReadOnly = $true; $r.WordWrap = $true; $r.DetectUrls = $false; $r.BackColor = [Drawing.SystemColors]::Window
$r.Font = New-Object Drawing.Font('Segoe UI', 12); $r.AccessibleName = 'Details'
$l.Add_SelectedIndexChanged({ $i = $l.SelectedIndex; if ($i -ge 0) { $r.Lines = [string[]]$data.texts[$i]; $r.Select(0, 0) } })
$close = New-Object Windows.Forms.Button; $close.SetBounds(564, 514, 104, 36); $close.Anchor = 10; $close.Text = 'Close'
$close.Add_Click({ $f.Close() }); $f.CancelButton = $close
$f.Controls.AddRange(@($hint, $ll, $l, $lt, $r, $close))
$f.Add_Shown({ $f.Activate(); $l.SelectedIndex = [int]$data.start; $l.Focus() })
[void]$f.ShowDialog()
"""


def reader_data(title: str, hint: str, list_label: str, items, texts, start: int) -> dict:
    return {"title": title, "hint": hint, "list_label": list_label, "items": list(items),
            "texts": [list(t) for t in texts], "start": start}


def whats_new_data() -> dict:
    """Every version, oldest first, opening on the newest."""
    from ..core.whats_new import history
    entries = history()
    items = [f"{v}, {d}" if d else v for v, d, _ in entries]
    texts = [[f"Kasa {v}" + (f", {d}" if d else ""), "", text] for v, d, text in entries]
    return reader_data("What's new in Kasa, every version",
                       f"{len(entries)} versions, oldest at the top. Up Arrow goes back in time, Home jumps to the "
                       "first version. Tab to the details to read one.",
                       "&Versions:", items, texts, max(0, len(items) - 1))
