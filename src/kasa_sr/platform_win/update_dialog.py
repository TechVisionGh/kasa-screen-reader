"""Explicit, native update confirmation. Never opens from an automatic check."""
from __future__ import annotations

import json
import subprocess

from .settings_dialog import powershell_file_command, script_file

_SCRIPT = r"""
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Windows.Forms
[Console]::InputEncoding = [Text.Encoding]::UTF8
[Console]::OutputEncoding = [Text.Encoding]::UTF8
$d = [Console]::ReadLine() | ConvertFrom-Json
$f = New-Object Windows.Forms.Form
$f.Text = 'Kasa update'
$f.StartPosition = 'CenterScreen'
$f.AutoScaleMode = 'Dpi'
$f.AutoScaleDimensions = New-Object Drawing.SizeF(96, 96)
$f.ClientSize = New-Object Drawing.Size(620, 370)
$f.MinimumSize = New-Object Drawing.Size(500, 280)
$f.MinimizeBox = $false
$header = New-Object Windows.Forms.Label
$header.SetBounds(16, 12, 588, 56)
$header.Anchor = 'Top, Left, Right'
$header.Text = "Installed: Kasa $($d.current)     Available: Kasa $($d.version)`r`nChannel: $($d.channel). Kasa restarts only if you choose to install."
$f.Controls.Add($header)
$label = New-Object Windows.Forms.Label
$label.SetBounds(16, 76, 588, 20)
$label.Text = '&Release notes'
$label.TabIndex = 0
$f.Controls.Add($label)
$notes = New-Object Windows.Forms.TextBox
$notes.AccessibleName = 'Release notes'
$notes.SetBounds(16, 100, 588, 214)
$notes.Anchor = 'Top, Bottom, Left, Right'
$notes.Multiline = $true
$notes.ReadOnly = $true
$notes.ScrollBars = 'Vertical'
$notes.WordWrap = $true
$notes.TabIndex = 1
$notes.Text = [string] $d.notes
$f.Controls.Add($notes)
$install = New-Object Windows.Forms.Button
$later = New-Object Windows.Forms.Button
$skip = New-Object Windows.Forms.Button
$install.Text = '&Install now'
$later.Text = '&Remind me later'
$skip.Text = '&Skip this version'
$install.DialogResult = 'Yes'
$later.DialogResult = 'Cancel'
$skip.DialogResult = 'No'
$i = 0
foreach ($button in @($install, $later, $skip)) {
    $button.SetBounds((16 + 196 * $i), 326, 188, 32)
    $button.Anchor = 'Bottom, Left'
    $button.TabIndex = 2 + $i
    $button.AccessibleName = $button.Text.Replace('&','')
    $f.Controls.Add($button)
    $i++
}
# Stretch all three buttons together so at high DPI / small displays they remain visible.
$f.Add_Resize({
    $w = [int][Math]::Max(80, [Math]::Floor(($f.ClientSize.Width - 48) / 3))
    $x = 16
    foreach ($button in @($install, $later, $skip)) {
        $button.Left = $x
        $button.Width = $w
        $x += $w + 8
    }
})
# Return or Escape on opening must not start an installation.
$f.AcceptButton = $later
$f.CancelButton = $later
$f.Add_Shown({
    $screen = [Windows.Forms.Screen]::FromControl($f).WorkingArea
    $f.MinimumSize = New-Object Drawing.Size([Math]::Min($f.MinimumSize.Width, $screen.Width), [Math]::Min($f.MinimumSize.Height, $screen.Height))
    $f.Size = New-Object Drawing.Size([Math]::Min($f.Width, $screen.Width), [Math]::Min($f.Height, $screen.Height))
    $f.Location = New-Object Drawing.Point(($screen.Left + [int](($screen.Width - $f.Width)/2)), ($screen.Top + [int](($screen.Height - $f.Height)/2)))
    $later.Focus()
})
if ($d.selftest) {
    $f.Add_Shown({
        [Console]::WriteLine((ConvertTo-Json -InputObject @{
            notes = $notes.Text; read_only = $notes.ReadOnly; default = $f.AcceptButton.AccessibleName;
            focused = $f.ActiveControl.AccessibleName; buttons = @($install.AccessibleName,$later.AccessibleName,$skip.AccessibleName);
            visible = ($skip.Right -le $f.ClientSize.Width); header = $header.Text;
        } -Compress))
        $f.DialogResult = 'Cancel'
    })
}
$result = $f.ShowDialog()
if ($result -eq 'Yes') { [Console]::WriteLine('install') }
elseif ($result -eq 'No') { [Console]::WriteLine('skip') }
else { [Console]::WriteLine('later') }
$f.Dispose()
"""


def choose_update(current: str, info) -> str:
    """Return only an explicit choice. A closed/failed dialog cannot install."""
    data = {"current": current, "version": info.version,
            "channel": "Beta (test release)" if info.channel == "beta" else "Stable",
            "notes": info.notes or "No release notes were provided."}
    try:
        result = subprocess.run(powershell_file_command(script_file(_SCRIPT, "kasa_update")),
                                input=json.dumps(data, ensure_ascii=True) + "\n",
                                capture_output=True, encoding="utf-8", errors="replace",
                                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except OSError:
        return "later"
    choice = result.stdout.lstrip("\ufeff").strip()
    return choice if result.returncode == 0 and choice in {"install", "skip", "later"} else "later"
