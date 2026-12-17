"""Local, deterministic names for Sound Recorder controls exposed by automation ID."""
from __future__ import annotations

import re

APP_ID = r"shell:AppsFolder\Microsoft.WindowsSoundRecorder_8wekyb3d8bbwe!App"

# Only exact, descriptive IDs; never infer the current action of a combined toggle.
_LABELS = {
    "recordbutton": "Record", "startrecordingbutton": "Start recording",
    "stoprecordingbutton": "Stop recording", "stopbutton": "Stop",
    "recordstopbutton": "Record or stop recording",
    "pauserecordingbutton": "Pause recording", "resumerecordingbutton": "Resume recording",
    "playbutton": "Play recording", "pausebutton": "Pause",
    "playpausebutton": "Play or pause recording",
    "microphonebutton": "Choose microphone", "microphonecombobox": "Microphone",
    "recordingslist": "Recordings", "recordingslistview": "Recordings",
    "playbackslider": "Playback position", "seekslider": "Playback position",
    "positionslider": "Playback position", "volumeslider": "Volume",
    "playbackspeedbutton": "Playback speed", "playbackspeedcombobox": "Playback speed",
    "renamebutton": "Rename recording", "deletebutton": "Delete recording",
    "sharebutton": "Share recording", "settingsbutton": "Settings",
    "importbutton": "Import recording", "moreoptionsbutton": "More options",
    "addmarkerbutton": "Add marker",
}

# Button, checkbox, combo, edit, list item, menu item, radio, slider, spinner, tab, split button.
REVIEW_TYPES = (50000, 50002, 50003, 50004, 50007, 50011, 50013, 50015, 50016, 50019, 50031)


def is_sound_recorder(app: str, title: str = "") -> bool:
    app = (app or "").casefold().removesuffix(".exe")
    return app in {"soundrecorder", "windowsoundrecorder", "windowssoundrecorder", "voicerecorder"} or (
        app == "applicationframehost" and (title or "").strip().casefold() in {"sound recorder", "voice recorder"}
    )


def recorder_label(name: str, automation_id: str) -> str:
    from ..core.names import generic_control_name
    key = re.sub(r"[^a-z]", "", (automation_id or "").casefold())
    current = (name or "").strip()
    if current and re.sub(r"[^a-z]", "", current.casefold()) != key and not generic_control_name(current):
        return current
    return _LABELS.get(key, "" if generic_control_name(current) else current)
