"""Native WinForms settings with staged edits and explicit commit buttons."""
from __future__ import annotations

import json
import subprocess


_SCRIPT = r"""
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Windows.Forms
[Console]::OutputEncoding = [Text.Encoding]::UTF8
[Console]::InputEncoding = [Text.Encoding]::UTF8
$d = [Console]::ReadLine() | ConvertFrom-Json
# Native Kasa settings: a menu bar for actions, a category list, scrollable settings and commit buttons.
$f = New-Object Windows.Forms.Form
$f.Text = 'Kasa settings'
$f.StartPosition = 'CenterScreen'
$f.AutoScaleMode = 'Dpi'
$f.AutoScaleDimensions = New-Object Drawing.SizeF(96, 96)
$f.ClientSize = New-Object Drawing.Size(850, 600)
$f.MinimumSize = New-Object Drawing.Size(660, 430)
$f.KeyPreview = $true
$menu = New-Object Windows.Forms.MenuStrip
$menu.TabStop = $false
$menu.AccessibleName = 'Kasa application menu'
$menuRecords = @()
function Add-ActionMenu($name, $buttons) {
    if (-not $buttons) { return }
    $section = New-Object Windows.Forms.ToolStripMenuItem
    $section.Text = $name
    foreach ($b in $buttons) {
        $item = New-Object Windows.Forms.ToolStripMenuItem
        $item.Text = $b.label
        $item.AccessibleName = $b.label.Replace('&', '').TrimEnd('.')
        $item.Tag = [string] $b.action
        $item.Add_Click({
            param($sender, $e)
            [Console]::WriteLine((ConvertTo-Json -InputObject @{ action = [string] $sender.Tag } -Compress))
            [Console]::Out.Flush()
            $f.Close()
        })
        [void] $section.DropDownItems.Add($item)
        $script:menuRecords += @{ name = $item.AccessibleName; action = $item.Tag; menu = $name }
    }
    [void] $menu.Items.Add($section)
}
Add-ActionMenu '&Tools' $d.tool_buttons
Add-ActionMenu 'St&udio' @(@{ label = 'VirtualDJ connection...'; action = 'virtualdj' })
Add-ActionMenu '&Help' $d.help_buttons
$f.MainMenuStrip = $menu
$f.Controls.Add($menu)
$catLabel = New-Object Windows.Forms.Label
$catLabel.Text = '&Categories:'
$catLabel.SetBounds(16, 40, 218, 20)
$catLabel.TabStop = $false
$catLabel.TabIndex = 0
$catLabel.UseMnemonic = $true
$f.Controls.Add($catLabel)
$list = New-Object Windows.Forms.ListBox
$list.SetBounds(16, 64, 218, 474)
$list.Anchor = 'Top, Bottom, Left'
$list.AccessibleName = 'Categories'
$list.IntegralHeight = $false
$list.TabIndex = 1
$f.Controls.Add($list)
$pages = @{}
$checks = @{}
function New-Page($name) {
    $g = New-Object Windows.Forms.GroupBox
    $g.Text = $name
    $g.SetBounds(248, 40, 586, 498)
    $g.Anchor = 'Top, Bottom, Left, Right'
    $g.Visible = $false
    $g.TabIndex = 2
    $g.TabStop = $false
    $flow = New-Object Windows.Forms.FlowLayoutPanel
    $flow.SetBounds(12, 24, 562, 462)
    $flow.Anchor = 'Top, Bottom, Left, Right'
    $flow.FlowDirection = 'TopDown'
    $flow.WrapContents = $false
    $flow.AutoScroll = $true
    $flow.TabStop = $false
    $flow.Padding = New-Object Windows.Forms.Padding(4)
    $flow.Add_SizeChanged({
        param($sender, $e)
        $width = [Math]::Max(100, $sender.ClientSize.Width - 28)
        foreach ($child in $sender.Controls) {
            if ($child -is [Windows.Forms.Label] -or $child -is [Windows.Forms.CheckBox]) {
                $child.MaximumSize = New-Object Drawing.Size($width, 0)
            } elseif ($child -is [Windows.Forms.ComboBox] -or $child -is [Windows.Forms.NumericUpDown]) {
                $child.Width = $width
            }
        }
    })
    $g.Controls.Add($flow)
    $f.Controls.Add($g)
    $pages[$name] = $g
    [void] $list.Items.Add($name)
    return $flow
}
function Add-Field($flow, $label, $control) {
    $caption = New-Object Windows.Forms.Label
    $caption.Text = $label
    $caption.AutoSize = $true
    $caption.TabStop = $false
    $caption.TabIndex = $flow.Controls.Count
    $caption.MaximumSize = New-Object Drawing.Size(510, 0)
    $flow.Controls.Add($caption)
    # The & only marks the Alt letter on screen; in the name Kasa read it aloud ("and Synthesizer", 20 December).
    $control.AccessibleName = $label.Replace('&', '')
    $control.Width = 510
    $control.TabIndex = $flow.Controls.Count
    $control.Margin = New-Object Windows.Forms.Padding(3, 1, 3, 9)
    $flow.Controls.Add($control)
}
function Add-Combo($flow, $label, $choices, $value) {
    $c = New-Object Windows.Forms.ComboBox
    $c.DropDownStyle = 'DropDownList'
    foreach ($item in $choices) { [void] $c.Items.Add([string] $item) }
    if ($c.Items.Count -gt 0) { $c.SelectedIndex = [Math]::Max(0, $c.Items.IndexOf([string] $value)) }
    Add-Field $flow $label $c
    return $c
}
function Add-Number($flow, $label, $value, $min, $max) {
    $n = New-Object Windows.Forms.NumericUpDown
    $n.Minimum = $min
    $n.Maximum = $max
    $n.Value = [Math]::Min($max, [Math]::Max($min, $value))
    Add-Field $flow $label $n
    return $n
}
function Add-Checks($flow, $items) {
    foreach ($item in $items) {
        $box = New-Object Windows.Forms.CheckBox
        $box.Text = $item.label
        $box.AccessibleName = $item.label
        $box.Checked = [bool] $item.checked
        $box.AutoSize = $true
        $box.MaximumSize = New-Object Drawing.Size(510, 0)
        $box.TabIndex = $flow.Controls.Count
        $flow.Controls.Add($box)
        $checks[$item.key] = $box
    }
}
# Permanent, keyboard-first entry points for secure screens and NVDA conflict diagnosis.
# These are actions, not staged checkboxes; the existing menu action protocol closes Settings
# without silently applying pending drafts, so consent occurs in the dedicated dialog.
function Add-SettingsAction($flow, $label, $action) {
    $button = New-Object Windows.Forms.Button
    $button.Text = $label
    $button.AccessibleName = $label.Replace('&', '').TrimEnd('.')
    $button.Tag = $action
    $button.AutoSize = $true
    $button.TabIndex = $flow.Controls.Count
    $button.Add_Click({
        param($sender, $e)
        [Console]::WriteLine((ConvertTo-Json -InputObject @{ action = [string] $sender.Tag } -Compress))
        [Console]::Out.Flush()
        $f.Close()
    })
    $flow.Controls.Add($button)
}
foreach ($cat in $d.categories) {
    $flow = New-Page $cat.name
    if ($cat.name -eq 'General') {
        Add-SettingsAction $flow 'Windows &permission screens...' 'secure_screens'
        Add-SettingsAction $flow '&NVDA automatic restart diagnosis and repair...' 'nvda_restart_repair'
    }
    if ($cat.name -eq 'Speech') {
        $synth = Add-Combo $flow '&Synthesizer' $d.drivers.label $d.synth
        $voice = Add-Combo $flow '&Voice' @('Default') 'Default'
        $rate = Add-Number $flow '&Rate, percent' $d.rate 33 300
        $volume = Add-Number $flow 'V&olume, percent' $d.volume 0 100
        $eloLanguage = Add-Combo $flow 'Eloquent &language and accent' $d.elo_language_labels $d.elo_language
        $eloRate = Add-Combo $flow 'Eloquent sample r&ate (sound quality)' $d.elo_rate_labels $d.elo_rate
        $punct = Add-Combo $flow '&Punctuation level' $d.punctuation_levels $d.punctuation
        $nv = New-Object Windows.Forms.Button
        $nv.Text = 'Download &natural voices...'
        $nv.AccessibleName = 'Download natural voices'
        $nv.AutoSize = $true
        $nv.TabIndex = $flow.Controls.Count
        $nv.Add_Click({ [Console]::WriteLine('{"natural_download":true}'); [Console]::Out.Flush(); $f.Close() })
        $flow.Controls.Add($nv)
    }
    if ($cat.name -eq 'Voice tuning') {
        $boost = Add-Number $flow 'Eloquent lou&dness boost, percent (100 = none)' $d.boost 100 600
        $eloHead = Add-Number $flow 'Eloquent &head size (-1 = the voice''s own)' $d.elo_head_size -1 100
        $eloInfl = Add-Number $flow 'Eloquent in&flection (-1 = the voice''s own)' $d.elo_inflection -1 100
        $eloRough = Add-Number $flow 'Eloquent rou&ghness (-1 = the voice''s own)' $d.elo_roughness -1 100
        $eloBreath = Add-Number $flow 'Eloquent &breathiness (-1 = the voice''s own)' $d.elo_breathiness -1 100
        if ($d.drivers.id -contains 'eloquence') {
            $credit = New-Object Windows.Forms.Label
            $credit.Text = [string] $d.elo_credit
            $credit.AccessibleName = $credit.Text
            $credit.AutoSize = $true
            $credit.MaximumSize = New-Object Drawing.Size(500, 0)
            $flow.Controls.Add($credit)
        }
    }
    if ($cat.name -eq 'Audio and headset') {
        $duck = Add-Combo $flow 'Audio &ducking: lower other sounds' $d.duck_labels $d.duck
        $split = Add-Combo $flow 'Sound spli&t' $d.split_labels $d.split
        $outdev = Add-Combo $flow 'Speech output &device (sound card)' $d.output_labels $d.output
    }
    if ($cat.name -eq 'Keyboard') {
        # These choices stay in the dialog until Apply or OK.
        $kbProfile = Add-Combo $flow 'Keyboard &profile' $d.profile_labels $d.profile_labels[$d.profile]
        $kbLayout = Add-Combo $flow 'La&yout' $d.layout_labels $d.layout_labels[0]
        $kasaKey = Add-Combo $flow 'Screen &reader key' $d.key_labels $d.key_labels[0]
    }
    if ($cat.name -eq 'Browse mode') {
        $lineLength = Add-Number $flow 'Maximum characters per &line (0: no limit)' $d.line_length 0 10000
    }
    if ($cat.name -eq 'Object presentation') {
        # A single explicit choice; the two persisted booleans remain compatible with older settings.
        $beep = [bool](($cat.items | Where-Object { $_.key -eq 'progress_beeps' }).checked)
        $speak = [bool](($cat.items | Where-Object { $_.key -eq 'progress_speak' }).checked)
        $progressModes = @('No progress bar updates', 'Beep progress bar updates', 'Speak progress bar updates', 'Beep and speak progress bar updates')
        $mode = [int]$beep + 2 * [int]$speak
        $progressMode = Add-Combo $flow 'Progress bar &updates' $progressModes $progressModes[$mode]
        Add-Checks $flow @($cat.items | Where-Object { $_.key -notin @('progress_beeps', 'progress_speak') })
    } else {
        Add-Checks $flow $cat.items
    }
    if ($cat.name -eq 'Advanced') {
        $reset = New-Object Windows.Forms.Button
        $reset.Text = 'Restore &default settings...'
        $reset.AccessibleName = 'Restore default settings'
        $reset.AutoSize = $true
        $reset.TabIndex = $flow.Controls.Count
        $reset.Add_Click({ [Console]::WriteLine('{"restore_defaults":true}'); [Console]::Out.Flush(); $f.Close() })
        $flow.Controls.Add($reset)
    }
}
$script:lastDriverIndex = -1
$script:voiceDrafts = @{}
function Set-Voices {
    if ($script:lastDriverIndex -ge 0) {
        $script:voiceDrafts[$script:lastDriverIndex] = [string] $voice.SelectedItem
    }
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
    $selected = [string] $driver.selected
    if ($script:voiceDrafts.ContainsKey($synth.SelectedIndex)) { $selected = $script:voiceDrafts[$synth.SelectedIndex] }
    if ($selected -and $selected -ne 'Default' -and -not $voice.Items.Contains($selected)) {
        [void] $voice.Items.Add($selected)
    }
    $voice.SelectedIndex = [Math]::Max(0, $voice.Items.IndexOf($selected))
    $script:lastDriverIndex = $synth.SelectedIndex
}
Set-Voices
$synth.Add_SelectedIndexChanged({ Set-Voices })
# Each profile has its own staged layout and modifier (including a chosen key for each layout).
# Selecting another profile or layout is not Apply and must not lose edits to the current one.
$script:profileDrafts = @{}
$script:activeProfileIndex = -1
$script:activeLayout = ''
$script:loadingProfile = $false
function Get-ProfileDraft([int]$index) {
    if (-not $script:profileDrafts.ContainsKey($index)) {
        $p = $d.profiles[$index]
        $keys = @{ desktop = [string] $p.defaults.desktop; laptop = [string] $p.defaults.laptop }
        $keys[[string] $p.layout] = [string] $p.modifier
        $script:profileDrafts[$index] = @{ layout = [string] $p.layout; modifiers = $keys }
    }
    return $script:profileDrafts[$index]
}
function Save-ProfileKey {
    if ($script:activeProfileIndex -ge 0 -and $kasaKey.SelectedIndex -ge 0 -and $script:activeLayout) {
        $draft = Get-ProfileDraft $script:activeProfileIndex
        $draft.modifiers[$script:activeLayout] = [string] $d.key_ids[$kasaKey.SelectedIndex]
    }
}
function Set-ProfileChoices {
    Save-ProfileKey
    $index = $kbProfile.SelectedIndex
    if ($index -lt 0) { return }
    $p = $d.profiles[$index]
    $draft = Get-ProfileDraft $index
    $script:loadingProfile = $true
    try {
        $kbLayout.SelectedIndex = [Math]::Max(0, $d.layout_ids.IndexOf([string] $draft.layout))
        $kbLayout.Enabled = ($p.id -ne 'standard')  # Kasa Standard has one set of keys for every keyboard
        $script:activeProfileIndex = $index
        $script:activeLayout = [string] $d.layout_ids[$kbLayout.SelectedIndex]
        $kasaKey.SelectedIndex = [Math]::Max(0, $d.key_ids.IndexOf([string] $draft.modifiers[$script:activeLayout]))
    } finally { $script:loadingProfile = $false }
}
function Set-ProfileDefaultKey {
    if ($script:loadingProfile -or $script:activeProfileIndex -lt 0 -or $kbLayout.SelectedIndex -lt 0) { return }
    $p = $d.profiles[$script:activeProfileIndex]
    if ($p.id -eq 'standard') { return }
    $lay = [string] $d.layout_ids[$kbLayout.SelectedIndex]
    if ($lay -eq $script:activeLayout) { return }
    Save-ProfileKey
    $draft = Get-ProfileDraft $script:activeProfileIndex
    $draft.layout = $lay
    $script:activeLayout = $lay
    $kasaKey.SelectedIndex = [Math]::Max(0, $d.key_ids.IndexOf([string] $draft.modifiers[$lay]))
}
Set-ProfileChoices
$kbProfile.Add_SelectedIndexChanged({ Set-ProfileChoices })
$kbLayout.Add_SelectedIndexChanged({ Set-ProfileDefaultKey })
$shown = $null
$list.Add_SelectedIndexChanged({
    if ($shown) { $shown.Visible = $false }
    $script:shown = $pages[[string] $list.SelectedItem]
    $shown.Visible = $true
    $panel = $shown.Controls[0]
    $width = [Math]::Max(100, $panel.ClientSize.Width - 28)
    foreach ($child in $panel.Controls) {
        if ($child -is [Windows.Forms.Label] -or $child -is [Windows.Forms.CheckBox]) {
            $child.MaximumSize = New-Object Drawing.Size($width, 0)
        } elseif ($child -is [Windows.Forms.ComboBox] -or $child -is [Windows.Forms.NumericUpDown]) {
            $child.Width = $width
        }
    }
    $panel.PerformLayout()
})
$f.Add_KeyDown({
    param($sender, $e)
    if ($e.Control -and $e.KeyCode -eq 'Tab') {
        $n = $list.Items.Count
        $step = 1
        if ($e.Shift) { $step = -1 }
        $list.SelectedIndex = ($list.SelectedIndex + $step + $n) % $n
        $list.Focus()
        $e.Handled = $true
        $e.SuppressKeyPress = $true
    }
})
function Get-Draft {
    $switches = @{}
    foreach ($key in $checks.Keys) { $switches[$key] = $checks[$key].Checked }
    if ($null -ne $progressMode) {
        $switches['progress_beeps'] = [bool]($progressMode.SelectedIndex -band 1)
        $switches['progress_speak'] = [bool]($progressMode.SelectedIndex -band 2)
    }
    $driver = $d.drivers[$synth.SelectedIndex]
    $data = @{ driver = $driver.id; voice = [string] $voice.SelectedItem; rate = [int] $rate.Value;
               volume = [int] $volume.Value; boost = [int] $boost.Value; switches = $switches;
               elo_language = $(if ($eloLanguage.SelectedIndex -ge 0) { [int] $d.elo_language_ids[$eloLanguage.SelectedIndex] } else { 0 });
               elo_rate = $(if ($eloRate.SelectedIndex -ge 0) { [int] $d.elo_rate_ids[$eloRate.SelectedIndex] } else { 0 });
               elo_head_size = [int] $eloHead.Value; elo_inflection = [int] $eloInfl.Value;
               elo_roughness = [int] $eloRough.Value; elo_breathiness = [int] $eloBreath.Value;
               profile = $d.profiles[$kbProfile.SelectedIndex].id;
               profile_layout = $d.layout_ids[$kbLayout.SelectedIndex];
               modifier = $d.key_ids[$kasaKey.SelectedIndex];
               punctuation = [string] $punct.SelectedItem; line_length = [int] $lineLength.Value;
               duck_mode = $(if ($duck.SelectedIndex -ge 0) { $d.duck_ids[$duck.SelectedIndex] } else { $null });
               split_mode = $(if ($split.SelectedIndex -ge 0) { $d.split_ids[$split.SelectedIndex] } else { $null });
               output_device = $(if ($outdev.SelectedIndex -ge 0) { [string] $d.output_names[$outdev.SelectedIndex] } else { '' });
               category = [string] $list.SelectedItem }
    return $data
}
function Save-Changes {
    $snapshot = Get-Draft
    $edited = @()
    $changedSwitches = @{}
    foreach ($key in $snapshot.Keys) {
        if ($key -eq 'category') { continue }
        if ($key -eq 'switches') {
            foreach ($switch in $snapshot.switches.Keys) {
                if ($snapshot.switches[$switch] -ne $script:baseline.switches[$switch]) {
                    $changedSwitches[$switch] = $snapshot.switches[$switch]
                }
            }
        } elseif ($snapshot[$key] -ne $script:baseline[$key]) {
            $edited += $key
        }
    }
    if ($changedSwitches.Count -gt 0) { $edited += 'switches' }
    $script:baseline = $snapshot.Clone()
    $snapshot.switches = $changedSwitches
    $snapshot.edited = $edited
    [Console]::WriteLine((ConvertTo-Json -InputObject $snapshot -Depth 5 -Compress))
    [Console]::Out.Flush()
}
$ok = New-Object Windows.Forms.Button
$cancel = New-Object Windows.Forms.Button
$apply = New-Object Windows.Forms.Button
$ok.Text = '&OK'
$cancel.Text = '&Cancel'
$apply.Text = '&Apply'
$i = 0
foreach ($button in @($ok, $cancel, $apply)) {
    $button.SetBounds((528 + 104 * $i), 554, 96, 32)
    $button.Anchor = 'Bottom, Right'
    $button.TabIndex = $i + 3
    $button.AccessibleName = $button.Text.Replace('&', '')
    $f.Controls.Add($button)
    $i++
}
$apply.Add_Click({ Save-Changes })
# The window ends at Apply and begins at the category list: Tab there stays put instead of going round again
# (owner, 20 December: "when it ends, it should end"). Ctrl+Tab still moves between categories.
$apply.Add_PreviewKeyDown({ param($s, $e) if ($e.KeyCode -eq 'Tab' -and -not $e.Shift -and -not $e.Control) { $e.IsInputKey = $true } })
$apply.Add_KeyDown({ param($s, $e) if ($e.KeyCode -eq 'Tab' -and -not $e.Shift -and -not $e.Control) { $e.Handled = $true; $e.SuppressKeyPress = $true } })
$list.Add_PreviewKeyDown({ param($s, $e) if ($e.KeyCode -eq 'Tab' -and $e.Shift -and -not $e.Control) { $e.IsInputKey = $true } })
$list.Add_KeyDown({ param($s, $e) if ($e.KeyCode -eq 'Tab' -and $e.Shift -and -not $e.Control) { $e.Handled = $true; $e.SuppressKeyPress = $true } })
$ok.Add_Click({ Save-Changes; $f.Close() })
$cancel.DialogResult = 'Cancel'
$f.AcceptButton = $ok
$f.CancelButton = $cancel
$category = [string] $d.category
if ($category -eq 'Document formatting') { $category = 'Documents and Office' }
$start = [Math]::Max(0, $list.Items.IndexOf($category))
$list.SelectedIndex = $start
$script:baseline = Get-Draft
if (-not $d.selftest -and -not $d.taborder) {
    $f.Add_FormClosed({
        # Remember the visited category even after Escape/Cancel; no setting
        # snapshot is emitted unless the user chose Apply or OK.
        [Console]::WriteLine((ConvertTo-Json -InputObject @{ category_only = [string] $list.SelectedItem } -Compress))
        [Console]::Out.Flush()
    })
}
$f.Add_Shown({
    # Avoid clipping on a small screen or large DPI; keep the scrollable area within the monitor.
    $area = [Windows.Forms.Screen]::FromControl($f).WorkingArea
    $f.MinimumSize = New-Object Drawing.Size([Math]::Min($f.MinimumSize.Width, $area.Width), [Math]::Min($f.MinimumSize.Height, $area.Height))
    $f.Size = New-Object Drawing.Size([Math]::Min($f.Width, $area.Width), [Math]::Min($f.Height, $area.Height))
    $f.Location = New-Object Drawing.Point(($area.Left + [Math]::Max(0, [int](($area.Width - $f.Width) / 2))), ($area.Top + [Math]::Max(0, [int](($area.Height - $f.Height) / 2))))
    $f.Activate()
    if ($d.focus -eq 'profile') { $kbProfile.Focus() } else { $list.Focus() }
})
if ($d.taborder) {
    # Tests only: on the chosen page, Tab from the category list through every setting to the buttons, as a user
    # would, and report each stop's name; then Shift+Tab back once.
    $f.Add_Shown({
        $list.SelectedIndex = [Math]::Max(0, $list.Items.IndexOf([string] $d.taborder))
        [Windows.Forms.Application]::DoEvents()
        $list.Focus()
        $stops = @()
        for ($k = 0; $k -lt 40; $k++) {
            [void] $f.SelectNextControl($f.ActiveControl, $true, $true, $true, $true)
            [Windows.Forms.Application]::DoEvents()
            $c = $f.ActiveControl
            $stops += [string] $c.AccessibleName + '|' + [string] $c.Text
            if ($c -eq $apply) { break }
        }
        [void] $f.SelectNextControl($f.ActiveControl, $false, $true, $true, $true)
        $stops += 'back:' + [string] $f.ActiveControl.Text
        [Console]::WriteLine((ConvertTo-Json -InputObject @{ taborder = $stops } -Compress))
        [Console]::Out.Flush()
        $f.Close()
    })
}
if ($d.selftest) {
    # Tests only: walk every category as a user would and report what each page holds, then close.
    $f.Add_Shown({
        $report = @()
        for ($k = 0; $k -lt $list.Items.Count; $k++) {
            $list.SelectedIndex = $k
            [Windows.Forms.Application]::DoEvents()
            $page = $pages[[string] $list.SelectedItem]
            $boxes = @($page.Controls[0].Controls | Where-Object { $_ -is [Windows.Forms.CheckBox] } |
                       ForEach-Object { @{ name = $_.AccessibleName; text = $_.Text; checked = $_.Checked } })
            $actions = @($page.Controls[0].Controls | Where-Object { $_ -is [Windows.Forms.Button] -and $_.Tag } |
                         ForEach-Object { @{ name = $_.AccessibleName; action = [string] $_.Tag; enabled = $_.Enabled } })
            $report += @{ category = [string] $list.SelectedItem; visible = $page.Visible; group = $page.Text;
                          actions = $actions; checks = $boxes; controls = $page.Controls[0].Controls.Count;
                          progress_mode = $(if ($list.SelectedItem -eq "Object presentation") { [string]$progressMode.SelectedItem } else { $null }) }
        }
        [Console]::WriteLine((ConvertTo-Json -InputObject @{ selftest = $report; menu = $menuRecords } -Depth 6 -Compress))
        [Console]::Out.Flush()
        $f.Close()
    })
}
[void] $f.ShowDialog()
"""


KEYBOARD_DEFAULTS = {
    "profiles": [{"id": "standard", "layout": "desktop", "modifier": "capslock,insert",
                  "defaults": {"desktop": "capslock,insert", "laptop": "capslock,insert"}}],
    "profile": 0, "profile_labels": ["Kasa Standard"], "layout_ids": ["desktop", "laptop"],
    "layout_labels": ["Desktop", "Laptop"], "key_ids": ["insert", "capslock", "capslock,insert"],
    "key_labels": ["Insert", "Caps Lock", "Caps Lock and Insert"], "focus": "",
}


def script_file(script: str, name: str = "kasa_settings") -> str:
    """The window's script as a file in your temp folder, run with -File. Passed on the command line it was at
    31,716 of Windows' 32,767 characters (20 December): a little more and the settings window would not open."""
    import hashlib
    import os
    import tempfile
    digest = hashlib.sha1(script.encode("utf-8")).hexdigest()[:12]
    path = os.path.join(tempfile.gettempdir(), f"{name}_{digest}.ps1")
    wanted = script.encode("utf-8-sig")
    try:
        with open(path, "rb") as fh:
            if fh.read(len(wanted) + 1) == wanted:
                return path
    except OSError:
        pass
    # Rebuild an interrupted/corrupt cached script, and don't let simultaneous windows
    # in the same process write or replace one another's temporary file.
    fd, tmp = tempfile.mkstemp(prefix=os.path.basename(path) + ".", suffix=".tmp", dir=os.path.dirname(path))
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(wanted)
        try:
            os.replace(tmp, path)
        except PermissionError:
            with open(path, "rb") as fh:
                if fh.read(len(wanted) + 1) != wanted:
                    raise
    finally:
        try:
            os.unlink(tmp)
        except OSError:
            pass
    return path


def powershell_file_command(path: str) -> list:
    return ["powershell.exe", "-NoProfile", "-STA", "-ExecutionPolicy", "Bypass", "-File", path]


def open_settings(data: dict):
    """Yield only snapshots explicitly applied by the user."""
    data = {**KEYBOARD_DEFAULTS, **data}  # older callers: the Keyboard page still opens
    try:
        from .ps_spare import spare
        proc = spare().run(_SCRIPT)  # the PowerShell kept ready: the window opens without the start-up wait
    except Exception:
        proc = subprocess.Popen(powershell_file_command(script_file(_SCRIPT)),
                                stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    import threading
    if getattr(proc, "stderr", None) is not None:
        threading.Thread(target=proc.stderr.read, daemon=True).start()  # never fills up and blocks
    proc.stdin.write(json.dumps(data, ensure_ascii=True).encode("ascii") + b"\n")
    proc.stdin.close()
    for line in proc.stdout:
        line = line.decode("utf-8-sig").strip()
        if line:
            yield json.loads(line)
    if proc.wait() != 0:
        raise OSError("Windows settings dialog failed")

