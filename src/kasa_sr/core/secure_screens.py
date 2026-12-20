"""Kasa on Windows' secure screens: the sign-in screen, the lock screen and administrator prompts (UAC).

Windows' Ease of Access starts a registered screen reader on those screens (as it does for NVDA):
  * at the sign-in screen, when the reader is named in the machine's Accessibility "Configuration";
  * on an administrator prompt, when the reader was running in your session (Kasa tells Windows when it starts
    and stops: AccessibilityTemp, 3 started, 2 stopped, then Windows+U).
That copy runs with system rights, so it must come from a folder only administrators can change: setup copies Kasa
to Program Files. On those screens Kasa runs locked down: it reads and moves only. It never saves, never goes
online, and none of its tools that open programs, windows, files or the clipboard work there.
"""
from __future__ import annotations

import base64
import json
from typing import Dict, Optional

KEY_NAME = "techvisiongh_kasa_v1"
FOLDER_NAME = "Kasa Screen Reader"
ARG = "--secure-desktop"
STARTED, STOPPED = 3, 2

#: The only commands that work on a secure screen: reading and moving. Nothing that opens a window, a program, a
#: file, the clipboard or the network (NVDA's secure mode, for the same reason: it runs as SYSTEM there).
SECURE_COMMANDS = frozenset("""
say_all say_all_review say_all_row say_all_column say_focus say_from_cursor say_to_cursor say_paragraph
read_char read_word read_line read_line_nvda read_window read_window_title read_edit_selection read_row read_column
repeat_last_spoken repeat_interrupted report_navigator_object report_formatting where_am_i caret_location status_bar
default_button first_form_field last_form_field stop_speech pause_resume_speech speech_rate_up speech_rate_down
cycle_punctuation toggle_echo_characters toggle_echo_words restart_speech reset_speech toggle_browse_focus
refresh_browse time_and_battery say_time profile_time_date profile_battery quit toggle_keyboard_help
navigator_to_focus focus_to_navigator navigator_containing_document pc_cursor review_cursor review_location
nav_activate nav_child nav_flat_next nav_flat_previous nav_next nav_parent nav_previous
classic_sentence_current classic_sentence_next classic_sentence_previous classic_paragraph_next
classic_paragraph_previous classic_skim_read braille_reconnect
elements_buttons elements_checkboxes elements_combos elements_edits elements_fields elements_frames elements_headings
elements_links elements_list elements_radios
table_current table_first_cell table_first_column table_first_row table_last_cell table_last_column table_last_row
table_move_down table_move_left table_move_right table_move_up table_next table_previous
""".split()) | frozenset(c for c in """
review_bottom review_current_char review_current_line review_current_word review_line_end review_line_start
review_mode_next review_mode_previous review_next_char review_next_line review_next_page review_next_word
review_prev_char review_prev_line review_prev_page review_prev_word review_top""".split())
LOCKED_WORDS = "Not available on this secure screen."

#: Settings that would reach the network, open windows or run tools: always off on a secure screen.
_OFF = ("check_updates", "share_diagnostics", "community_ai", "auto_describe_images", "auto_read_no_text_terminals",
        "start_at_sign_in", "chat_announcements", "chat_background")


def secure_settings(settings: Dict[str, object], secure_dir: str, eci_name: Optional[str]) -> Dict[str, object]:
    """Your settings, as the secure copy uses them: speech, keys and reading kept; online and window-opening
    features off; Eloquence only from the copy inside Program Files, otherwise Windows voices."""
    out = dict(settings)
    for key in _OFF:
        if key in out:
            out[key] = False
    driver = out.get("speech_driver")
    if driver == "eloquence" and eci_name:
        out["eloquence_dll"] = f"{secure_dir}\\eloquence\\{eci_name}"
    elif driver != "sapi5":
        out["speech_driver"] = "sapi5"  # natural voices live in your own folder, which a system copy must not load
        out.pop("eloquence_dll", None)
    out["welcomed"] = True  # no first-start questions there
    return out


def ps_quote(text: str) -> str:
    return "'" + text.replace("'", "''") + "'"


def setup_script(source_dir: str, version: str, settings_json: str, eci_dir: Optional[str], logon: bool) -> str:
    """The PowerShell run with administrator rights: copy Kasa to Program Files, register it with Ease of
    Access, and (if chosen) start it at the sign-in screen."""
    settings_b64 = base64.b64encode(settings_json.encode("utf-8")).decode("ascii")
    eci = f"$eci = {ps_quote(eci_dir)}" if eci_dir else "$eci = $null"
    return f"""$ErrorActionPreference = 'Stop'
$src = {ps_quote(source_dir)}
$dst = Join-Path $env:ProgramFiles {ps_quote(FOLDER_NAME)}
{eci}
Get-Process KasaScreenReader -ErrorAction SilentlyContinue | Where-Object {{ $_.Path -and $_.Path.StartsWith($dst) }} |
    Stop-Process -Force -ErrorAction SilentlyContinue  # a running copy cannot be replaced
Start-Sleep -Milliseconds 500
robocopy $src $dst /MIR /R:2 /W:1 /XD __pycache__ systemConfig eloquence /NFL /NDL /NJH /NJS /NP | Out-Null
if ($LASTEXITCODE -ge 8) {{ throw "copy failed: $LASTEXITCODE" }}
if ($eci) {{ robocopy $eci (Join-Path $dst 'eloquence') /MIR /R:2 /W:1 /NFL /NDL /NJH /NJS /NP | Out-Null }}
$cfg = Join-Path $dst 'systemConfig'
New-Item -ItemType Directory -Force -Path $cfg | Out-Null
[IO.File]::WriteAllBytes((Join-Path $cfg 'settings.json'), [Convert]::FromBase64String('{settings_b64}'))
Set-Content -Path (Join-Path $dst 'secure_version.txt') -Value {ps_quote(version)} -Encoding ascii
$at = 'HKLM:\\SOFTWARE\\Microsoft\\Windows NT\\CurrentVersion\\Accessibility\\ATs\\{KEY_NAME}'
New-Item -Force -Path $at | Out-Null
Set-ItemProperty $at ApplicationName 'Kasa Screen Reader'
Set-ItemProperty $at Description 'Kasa Screen Reader reads the screen aloud and on braille displays.'
Set-ItemProperty $at Profile '<HCIModel><Accommodation type="severe vision"/></HCIModel>'
Set-ItemProperty $at SimpleProfile 'screenreader'
Set-ItemProperty $at ATExe 'KasaScreenReader.exe'
Set-ItemProperty $at StartExe (Join-Path $dst 'KasaScreenReader.exe')
Set-ItemProperty $at StartParams '{ARG}'
New-ItemProperty -Force -Path $at -Name TerminateOnDesktopSwitch -PropertyType DWord -Value 1 | Out-Null
$acc = 'HKLM:\\SOFTWARE\\Microsoft\\Windows NT\\CurrentVersion\\Accessibility'
$conf = @(((Get-ItemProperty -Path $acc -Name Configuration -ErrorAction SilentlyContinue).Configuration -split ',') |
          Where-Object {{ $_ -and $_ -ne '{KEY_NAME}' }})
if (${'true' if logon else 'false'}) {{ $conf += '{KEY_NAME}' }}
Set-ItemProperty -Path $acc -Name Configuration -Value ($conf -join ',')
"""


def remove_script() -> str:
    return f"""$ErrorActionPreference = 'Continue'
$acc = 'HKLM:\\SOFTWARE\\Microsoft\\Windows NT\\CurrentVersion\\Accessibility'
$conf = @(((Get-ItemProperty -Path $acc -Name Configuration -ErrorAction SilentlyContinue).Configuration -split ',') |
          Where-Object {{ $_ -and $_ -ne '{KEY_NAME}' }})
Set-ItemProperty -Path $acc -Name Configuration -Value ($conf -join ',')
Remove-Item -Recurse -Force -Path "$acc\\ATs\\{KEY_NAME}" -ErrorAction SilentlyContinue
Remove-Item -Recurse -Force -Path (Join-Path $env:ProgramFiles {ps_quote(FOLDER_NAME)}) -ErrorAction SilentlyContinue
"""


def secure_driver(settings, exe_dir: str) -> None:
    """On a secure screen, Eloquence only from the copy inside Kasa's Program Files folder; anything else would
    load a file you can change into a program with system rights. Otherwise Windows voices."""
    import os
    dll = getattr(settings, "eloquence_dll", "") or ""
    inside = bool(dll) and os.path.normcase(os.path.abspath(dll)).startswith(os.path.normcase(os.path.abspath(exe_dir)) + os.sep)
    if getattr(settings, "speech_driver", "") != "eloquence" or not inside:
        settings.speech_driver = "sapi5"
        if not inside:
            settings.eloquence_dll = None


SECURE_DESKTOPS = ("winlogon",)


def on_secure_desktop(desktop_name: str) -> bool:
    """The copy in Program Files speaks only where it is meant to: the Winlogon desktop (sign-in, lock and admin
    prompts). Started anywhere else (Windows started it on the normal screen on 20 December), it quits at once."""
    return (desktop_name or "").strip().lower() in SECURE_DESKTOPS
