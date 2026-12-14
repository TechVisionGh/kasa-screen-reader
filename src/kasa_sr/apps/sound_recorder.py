"""Names for Sound Recorder controls which Windows exposes only by automation ID."""
from __future__ import annotations

import re

APP_ID = r"shell:AppsFolder\Microsoft.WindowsSoundRecorder_8wekyb3d8bbwe!App"


def is_sound_recorder(app: str, title: str = "") -> bool:
    app = (app or "").casefold().removesuffix(".exe")
    return app in {"soundrecorder", "windowsoundrecorder", "windowssoundrecorder", "voicerecorder"} or (
        app == "applicationframehost" and (title or "").strip().casefold() in {"sound recorder", "voice recorder"}
    )


def recorder_label(name: str, automation_id: str) -> str:
    key = re.sub(r"[^a-z]", "", (automation_id or "").casefold())
    known = {
        "recordbutton": "Record",
        "startrecordingbutton": "Start recording",
        "stoprecordingbutton": "Stop recording",
        "stopbutton": "Stop",
        "recordstopbutton": "Record or stop recording",
        "pauserecordingbutton": "Pause recording",
        "resumerecordingbutton": "Resume recording",
        "playbutton": "Play recording",
        "playpausebutton": "Play or pause recording",
        "microphonebutton": "Choose microphone",
        "recordingslist": "Recordings",
    }
    current = (name or "").strip()
    # Preserve meaningful names, including live actions such as Stop or Resume.
    if current and re.sub(r"[^a-z]", "", current.casefold()) != key and current.casefold() not in {
        "button", "unlabeled", "unlabelled",
    }:
        return current
    return known.get(key, current)
