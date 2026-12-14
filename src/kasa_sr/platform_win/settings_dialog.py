"""Native WinForms settings with staged edits and explicit commit buttons."""
from __future__ import annotations

import base64
import json
import subprocess


_SCRIPT = r"""
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Windows.Forms
[Console]::OutputEncoding = [Text.Encoding]::UTF8
[Console]::InputEncoding = [Text.Encoding]::UTF8
$d = [Console]::ReadLine() | ConvertFrom-Json
$f = New-Object Windows.Forms.Form
$f.Text = 'Kasa settings'
$f.StartPosition = 'CenterScreen'
$f.ClientSize = New-Object Drawing.Size(580, 620)
$f.AutoScaleMode = 'Dpi'
$f.TopMost = $true
$p = New-Object Windows.Forms.FlowLayoutPanel
$p.SetBounds(10, 10, 560, 552)
$p.Anchor = 'Top, Bottom, Left, Right'
$p.FlowDirection = 'TopDown'
$p.WrapContents = $false
$p.AutoScroll = $true
$f.Controls.Add($p)
function Add-Field($label, $control) {
    $caption = New-Object Windows.Forms.Label
    $caption.Text = $label
    $caption.AutoSize = $true
    $p.Controls.Add($caption)
    $control.AccessibleName = $label
    $control.Width = 510
    $p.Controls.Add($control)
}
function Add-Combo($label, $choices, $value) {
    $c = New-Object Windows.Forms.ComboBox
    $c.DropDownStyle = 'DropDownList'
    foreach ($item in $choices) { [void] $c.Items.Add([string] $item) }
    $c.SelectedIndex = [Math]::Max(0, $c.Items.IndexOf([string] $value))
    Add-Field $label $c
    return $c
}
function Add-Number($label, $value, $min, $max) {
    $n = New-Object Windows.Forms.NumericUpDown
    $n.Minimum = $min
    $n.Maximum = $max
    $n.Value = [Math]::Min($max, [Math]::Max($min, $value))
    Add-Field $label $n
    return $n
}
$synth = Add-Combo 'Speech synthesizer' $d.drivers.label $d.synth
$voice = Add-Combo 'Speech voice' @('Default') 'Default'
function Set-Voices {
    $driver = $d.drivers[$synth.SelectedIndex]
    $voice.Items.Clear()
    [void] $voice.Items.Add('Default')
    $voices = $driver.voices
    if ($driver.id -eq 'sapi5' -and -not $voices) {
        try {
            $sapi = New-Object -ComObject SAPI.SpVoice
            $voices = @($sapi.GetVoices() | ForEach-Object { $_.GetDescription() })
        } catch { $voices = @() }
    }
    foreach ($item in $voices) { [void] $voice.Items.Add([string] $item) }
    $voice.SelectedIndex = [Math]::Max(0, $voice.Items.IndexOf([string] $driver.selected))
}
Set-Voices
$synth.Add_SelectedIndexChanged({ Set-Voices })
$rate = Add-Number 'Speech rate, percent' $d.rate 33 300
$volume = Add-Number 'Speech volume, percent' $d.volume 0 100
$layout = Add-Combo 'Keyboard layout' $d.layouts $d.layout
$checks = @{}
foreach ($item in $d.switches) {
    $box = New-Object Windows.Forms.CheckBox
    $box.Text = $item.label
    $box.Checked = $item.checked
    $box.AutoSize = $true
    $p.Controls.Add($box)
    $checks[$item.key] = $box
}
$vdj = New-Object Windows.Forms.Button
$vdj.Text = 'VirtualDJ connection'
$vdj.AutoSize = $true
$vdj.Add_Click({ [Console]::WriteLine('{"virtualdj":true}'); [Console]::Out.Flush(); $f.Close() })
$p.Controls.Add($vdj)
function Save-Changes {
    $switches = @{}
    foreach ($key in $checks.Keys) { $switches[$key] = $checks[$key].Checked }
    $driver = $d.drivers[$synth.SelectedIndex]
    $driver.selected = [string] $voice.SelectedItem
    $data = @{ driver = $driver.id; voice = $driver.selected; rate = [int] $rate.Value;
               volume = [int] $volume.Value; layout = $layout.SelectedIndex; switches = $switches }
    [Console]::WriteLine((ConvertTo-Json -InputObject $data -Compress))
    [Console]::Out.Flush()
}
$apply = New-Object Windows.Forms.Button
$ok = New-Object Windows.Forms.Button
$cancel = New-Object Windows.Forms.Button
$apply.Text = '&Apply'
$ok.Text = '&OK'
$cancel.Text = '&Cancel'
$i = 0
foreach ($button in @($apply, $ok, $cancel)) {
    $button.SetBounds((290 + 92 * $i), 578, 84, 30)
    $button.Anchor = 'Bottom, Right'
    $button.TabIndex = $i + 1
    $f.Controls.Add($button)
    $i++
}
$apply.Add_Click({ Save-Changes })
$ok.Add_Click({ Save-Changes; $f.Close() })
$cancel.DialogResult = 'Cancel'
$f.AcceptButton = $ok
$f.CancelButton = $cancel
$f.Add_Shown({ $synth.Focus() })
[void] $f.ShowDialog()
"""


def open_settings(data: dict):
    """Yield only snapshots explicitly applied by the user."""
    script = base64.b64encode(_SCRIPT.encode("utf-16-le")).decode("ascii")
    with subprocess.Popen(["powershell.exe", "-NoProfile", "-STA", "-EncodedCommand", script],
                          stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                          creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)) as proc:
        proc.stdin.write(json.dumps(data, ensure_ascii=True).encode("ascii") + b"\n")
        proc.stdin.close()
        for line in proc.stdout:
            yield json.loads(line.decode("utf-8-sig"))
        if proc.wait() != 0:
            raise OSError("Windows settings dialog failed")
