"""Studio and video programs: Cubase, Nuendo, FL Studio, Ableton Live, Pro Tools, Studio One, DaVinci Resolve,
CapCut, REAPER, Cakewalk and VirtualDJ. The universal review keys work independently of the keyboard profile.

Only default keys checked against the makers' manuals or several independent key lists (20 December 2026) are
listed: a wrong key read to a blind user is worse than none. Buttons these programs draw without a name are read by
Kasa from the screen (see core/unlabelled.py).
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Callable, Optional


@dataclass(frozen=True)
class StudioProgram:
    key: str
    name: str
    matches: Callable[[str], bool]
    keys: str
    tip: str = ""

    def greeting(self) -> str:
        if self.key == "virtualdj":
            return "VirtualDJ. Modifier plus Alt plus Shift plus J reviews exposed controls; E instead of J reads visible text. Use Kasa’s deck bridge for live deck values."
        if self.key == "reaper":
            return "REAPER. Modifier plus Alt plus Shift plus Z, then H, lists Kasa bridge commands. Modifier plus Alt plus Shift plus J reviews exposed controls."
        if self.key == "cakewalk":
            return "Cakewalk SONAR. Modifier plus Alt plus Shift plus J reviews exposed controls; E instead of J reads visible text."
        if self.key == "capcut":
            return "CapCut. Kasa plus J lists its keys when the selected profile does not reserve that key. Kasa plus Alt plus Shift plus J reviews controls; E instead of J reads visible text."
        if self.key in ("cubase", "protools", "resolve", "ableton", "fl", "studioone", "capcut"):
            return f"{self.name}. Kasa plus J lists its main keys when the selected profile does not reserve that key. Kasa plus Alt plus Shift plus J reviews exposed controls; E instead of J reads visible text."
        return f"{self.name}. Kasa plus J lists its main keys."

    def help(self) -> str:
        words = f"{self.name} keys. {self.keys}" + (f" {self.tip}" if self.tip else "")
        if "Alt plus Shift plus J" not in words:
            words += " Kasa plus Alt plus Shift plus J reviews exposed controls."
        if self.key != "capcut":
            words += " Kasa plus Alt plus Shift plus E reviews visible text. Enter locates text with the pointer without clicking."
        return words


def _base(app_name: str) -> str:
    return " ".join((app_name or "").casefold().removesuffix(".exe").split())


PROGRAMS = (
    StudioProgram(
        "virtualdj", "VirtualDJ", lambda n: n in ("virtualdj", "virtualdj8", "virtualdj_pro", "virtualdj64"),
        "Space behaviour depends on your VirtualDJ keyboard map and Kasa two-deck workflow setting. "
        "The VirtualDJ keyboard mapping is kept separate from Kasa’s screen reader profiles.",
        "Use Kasa’s deck bridge for verified deck, track, playback, and mixer information. "
        "The Network Control plugin requires the appropriate VirtualDJ licence. "
        "Modifier plus Alt plus Shift plus J reviews exposed controls, and E instead of J reads visible labels. "
        "Visible text is not a live deck state and never changes playback."),
    StudioProgram(
        "reaper", "REAPER", lambda n: n in ("reaper", "reaper64"),
        "Space starts or stops playback. With the OSARA keymap installed, Up and Down select tracks, "
        "Control Left and Right select items, and Control Shift Space reports the selected track. "
        "These are REAPER actions, not Kasa remappings.",
        "Modifier plus Alt plus Shift plus Z, then H, lists Kasa bridge commands; O instead of H opens setup. "
        "J in the bridge layer reports the last touched control, K reports project and transport status."),
    StudioProgram(
        "cakewalk", "Cakewalk SONAR", lambda n: n in ("cakewalk", "sonar", "sonarpdr", "sonarstd"),
        "Space controls playback. Alt 1 opens Track view, C toggles the Control Bar, I toggles the Inspector, "
        "B toggles the Browser, Control T inserts an audio track. These are default SONAR keys; customized maps may differ.",
        "Modifier plus Alt plus Shift plus J reviews exposed controls; E instead of J reviews visible text. "
        "Kasa does not rewrite the SONAR keyboard map or claim access to controls the DAW does not expose."),
    StudioProgram(
        "cubase", "Cubase", lambda n: n.startswith(("cubase", "nuendo")),
        "Space starts and stops. Number pad Enter starts, number pad 0 stops, number pad star records. "
        "Number pad slash turns cycle on or off. Number pad 1 and 2 go to the left and right locators. "
        "C turns the metronome on or off. R record enables the track, M mutes, S solos. "
        "F2 shows the transport panel, F3 the MixConsole, F4 VST Connections, F11 VST Instruments. "
        "T adds a track. Control S saves.",
        "In MixConsole, Tab or Shift Tab moves between sections; arrows move within a focused section. "
        "Return operates the focused switch or opens a slot. Escape closes a menu or plugin panel. "
        "Kasa plus Alt plus Shift plus J reviews the controls exposed in this window, including values and states "
        "when available. It can focus a control without activating it."),
    StudioProgram(
        "fl", "FL Studio", lambda n: n in ("fl", "fl64") or n.startswith("fl studio"),
        "Space plays and stops. R turns recording on or off. L switches between pattern and song. "
        "F5 is the playlist, F6 the channel rack, F7 the piano roll, F8 the plugin picker, F9 the mixer. "
        "Control S saves. Control H stops sound in an emergency. Control T toggles the typing keyboard as MIDI input; single letters can have different meanings in that mode."),
    StudioProgram(
        "ableton", "Ableton Live", lambda n: n.startswith("ableton live"),
        "Space plays and stops. F9 records. Alt 0 goes to the control bar, Alt 1 Session View, "
        "Alt 2 Arrangement View, Alt 3 Clip View. Control T adds an audio track, Control Shift T a MIDI track. "
        "Tab and Shift Tab move between controls, Control Tab to the next control in the same row. "
        "Control S saves.",
        "In Live 12, enable Use Tab Key to Move Focus in Display and Input settings. In Options, Accessibility, turn on spoken menu commands or slider limits if useful. Some third-party devices, automation and modulation controls may not expose accessible information. Control comma opens settings. Alt O opens Options, including Accessibility. Kasa plus Alt plus Shift plus J reviews exposed controls; S selects scenes and loops, B browser and samples."),
    StudioProgram(
        "protools", "Pro Tools", lambda n: n.startswith(("protools", "pro tools")),
        "Space plays and stops. Control Space records. Control equals switches between the Edit and Mix windows. "
        "Control Shift N adds new tracks. Control S saves.",
        "Control plus number pad 1 shows Transport, and Control plus number pad 3 shows the Big Counter. "
        "Kasa plus Alt plus Shift plus J reviews exposed tracks, clips, mixer, inserts and timeline controls in the current window."),
    StudioProgram(
        "studioone", "Studio One", lambda n: n.startswith(("studio one", "studioone", "studio pro")),
        "Space plays and stops. Number pad star records. F3 shows the console. T adds tracks. Control S saves."),
    StudioProgram(
        "resolve", "DaVinci Resolve", lambda n: n == "resolve" or n.startswith("davinci resolve"),
        "Space plays and pauses. J plays backwards, K stops, L plays forwards: press J or L again to go faster. "
        "I and O mark in and out. Control B splits the clip at the playhead. Shift 2 is the Media page, "
        "Shift 3 Cut, Shift 4 Edit, Shift 5 Fusion, Shift 6 Color, Shift 7 Fairlight, Shift 8 Deliver. "
        "Control E is quick export. Control S saves. Control Alt K opens keyboard customization.",
        "Kasa plus Alt plus Shift plus J reviews exposed media, timeline, playback, inspector and effects controls."),
    StudioProgram(
        "capcut", "CapCut", lambda n: n.startswith("capcut"),
        "Default Desktop Shortcut 1 map, version 9.9. Space plays and pauses; J, K and L reverse, pause and play forwards. "
        "Left or Right steps one frame; Shift Left or Right steps five frames. Home and End jump to start or end. "
        "Control I imports, Control N creates a project, Control O opens and Control S saves. "
        "Control B splits the selected clip at the playhead. Control Shift B splits all tracks. "
        "Control Z undoes; Control Shift Z redoes. Control T adds text. Shift Z fits the timeline. Control E exports.",
        "Kasa plus Alt plus Shift plus J reviews accessible controls. Use Kasa plus Alt plus Shift plus E to read visible text even when CapCut has not exposed it to Windows. B media, T timeline, I effects and properties, P projects, C captions, A audio, E export and O other. Use F for the focused native item, S for exposed selected timeline items, X then Y to request a verified native timeline selection. In visible text review, Enter locates rechecked text with the pointer without clicking. Escape closes; Kasa plus O is the ordinary screen recognition mode."),
)


def studio_program(app_name: str) -> Optional[StudioProgram]:
    """The studio or video program in front, or None."""
    base = _base(app_name)
    if not base:
        return None
    for program in PROGRAMS:
        if program.matches(base):
            if program.key == "cubase" and base.startswith("nuendo"):
                return replace(program, name="Nuendo")
            return program
    return None
