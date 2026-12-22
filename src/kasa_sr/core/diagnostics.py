"""Diagnostics for the Kasa team: how Kasa behaves on testers' computers, so problems can be fixed.

Two ways, both by consent:

* **Kasa+Ctrl+F12, "Send a problem report"**: you describe the problem in a few words if you like, and Kasa sends
  that, a summary of your computer and Kasa's recent log. Asked every time; nothing is sent without your yes.
* **Share diagnostics (off unless you turn it on)**: when Kasa starts, it sends a short health summary (version,
  Windows, voice, whether the last run ended in a crash, how many errors and where in Kasa's code they happened).

Reports retain only recognized structured diagnostic counters, exception classes and Kasa code locations.
Unrecognized log records and traceback source code are excluded rather than guessing whether they are private. Free-text problem descriptions should not
include personal or sensitive information. Error types and timings are retained.
"""
from __future__ import annotations

import json
import platform
import re
import uuid
from collections import Counter
from pathlib import Path
from typing import Dict, Iterable, List, Optional

REPORT_URL = "https://kasa.netwavesolution.net/v1/report"
MAX_LINES = 400

_QUOTED = re.compile(r"'[^'\n]*'|\"[^\"\n]*\"|“[^”\n]*”")
_EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+")
_URL = re.compile(r"\b(?:https?|file)://\S+", re.IGNORECASE)
_USER_DIR = re.compile(r"(?i)([A-Z]:[\\/]+Users[\\/]+)[^\\/\n]+")
_LONG_NUMBER = re.compile(r"(?<![\w.])\d{5,}(?![\w.])")
_KEYLIKE = re.compile(r"\b[A-Za-z0-9_\-]{30,}\b")
#: log lines that can carry personal words even after redaction
_DROP = ("reading page", "window title", "title=", "name=", "notes=")
_TIMESTAMP = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)? +")
# Older releases logged control labels, suggestions, activity IDs and dispatch
# payloads. Those may contain words supplied by applications or the user.
_LEGACY_CONTENT = re.compile(
    r"^(?:suggestion \(.*?\):|app notice:|key gesture=|box '.*?'.*? error=|"
    r"whatsapp: no .*? button among \d+ controls:|"
    r"whatsapp: no menu button inside the message; its buttons:|"
    r"whatsapp: Right Arrow left the message; stopped:|"
    r"whatsapp: buttons passed on the way to the message menu:)", re.IGNORECASE)
_SAFE_SUGGESTION = re.compile(r"suggestion \((?:uia|win)\): chars=\d+")
_SAFE_NOTICE = re.compile(r"app notice: kind=\d+ chars=\d+")
_EXCEPTION = re.compile(r"^([A-Za-z_][\w.]*(?:Error|Exception|Warning))(?::.*)?$")


def redact(line: str) -> str:
    line = _USER_DIR.sub(r"\1…", line)
    line = _URL.sub("[address]", line)
    line = _EMAIL.sub("[email]", line)
    line = _QUOTED.sub("'…'", line)
    line = _KEYLIKE.sub("[hidden]", line)
    return _LONG_NUMBER.sub("[number]", line)


# Only package-relative Python frames are safe to include. Never include arbitrary paths,
# source code lines, local variable values or free-form provider messages.
_FRAME = re.compile(r'File "[^"\n]*?(kasa_sr(?:[\\/][a-zA-Z0-9_]+)+\.py)", line (\d{1,9}), in ([\w<>]{1,100})')
_SAFE_COUNTERS = (
    _SAFE_SUGGESTION, _SAFE_NOTICE,
    re.compile(r"slow focus query: \d{1,10}ms"),
    re.compile(r"window switch focus speech queued: app=(?:whatsapp-desktop|other) elapsed=\d{1,10}ms(?: max_query=\d{1,10}ms)?"),
    re.compile(r"watchdog component=[a-z_]{1,40} state=(?:failed|recovered) reason=[A-Za-z0-9_]{1,80} failures=\d{1,10} recoveries=\d{1,10}"),
    re.compile(r"watchdog component=[a-z_]{1,40} repair_actions=\d{1,10}"),
    re.compile(r"studio review app=(?:banking|telecom|office|access|workplace|cubase|capcut|reaper|virtualdj|vmix) controls=\d{1,10} partial=[01]"),
)
_FOCUS_COUNTER = re.compile(
    r"focus app=\S+ role=([a-z_]{1,40}) class=.*? nameLen=(\d{1,10}) mode=([a-z_]{1,20}) via=([a-z_]{1,20}) read=(\d{1,10})ms"
)


def safe_lines(lines: Iterable[str], limit: int = MAX_LINES) -> List[str]:
    if limit <= 0:
        return []
    out = []
    discard_continuation = False
    for raw in lines:
        line = raw.rstrip("\r\n")
        timestamp = _TIMESTAMP.match(line)
        prefix = line[:timestamp.end()] if timestamp else ""
        payload = line[timestamp.end():] if timestamp else line
        if timestamp:
            discard_continuation = False
        elif discard_continuation:
            continue
        if (_LEGACY_CONTENT.match(payload) or any(word in payload.lower() for word in _DROP)):
            if not (any(pattern.fullmatch(payload) for pattern in _SAFE_COUNTERS) or _FOCUS_COUNTER.fullmatch(payload)):
                discard_continuation = True
                continue
        # Unknown text can be a customer's data even without quotes, email or a number.
        # Build the transmitted log from a deliberately narrow set of structured fields.
        frame = _FRAME.fullmatch(payload.strip())
        error = _EXCEPTION.fullmatch(payload.strip())
        focus = _FOCUS_COUNTER.fullmatch(payload)
        if frame:
            path = frame.group(1).replace(chr(92), "/")
            safe = f"Frame {path}:{frame.group(2)} {frame.group(3)}"
        elif error and len(error.group(1)) <= 100:
            safe = error.group(1)
        elif focus:
            role, chars, mode, provider, elapsed = focus.groups()
            safe = f"focus role={role} nameLen={chars} mode={mode} via={provider} read={elapsed}ms"
        elif any(pattern.fullmatch(payload) for pattern in _SAFE_COUNTERS):
            safe = payload
        else:
            continue
        out.append((prefix + safe)[:400])
    return out[-limit:]


def error_places(lines: Iterable[str]) -> Dict[str, int]:
    """Where errors happened in Kasa's own code ("runtime.py:2165 _watchdog: OverflowError"), counted."""
    counts: Counter = Counter()
    last_frame = ""
    for line in lines:
        if _TIMESTAMP.match(line):
            last_frame = ""
        m = _FRAME.search(line)
        if m:
            last_frame = f"{m.group(1).replace(chr(92), '/')}:{m.group(2)} {m.group(3)}"
            continue
        m = re.match(r"^\s*([A-Za-z_.]+(?:Error|Exception|Warning))\b", line)
        if m and last_frame:
            counts[f"{last_frame}: {m.group(1)}"] += 1
            last_frame = ""
    return dict(counts.most_common(20))


def system_summary(version: str, settings=None, speech: str = "") -> Dict[str, object]:
    info: Dict[str, object] = {
        "kasa": version,
        "windows": f"{platform.system()} {platform.release()} ({platform.version()})",
        "arch": platform.machine(),
        "python": platform.python_version(),
        "speech": speech,
    }
    if settings is not None:
        for name in ("kasa_keys", "check_updates", "auto_describe_images", "community_ai", "start_at_sign_in",
                     "speak_emoji", "auto_focus_mode"):
            if hasattr(settings, name):
                info[name] = getattr(settings, name)
    return info


def install_id(settings) -> str:
    """A random number for this installation (not your name, not your computer): it lets reports from the same
    computer be read together."""
    if not getattr(settings, "diagnostics_id", ""):
        settings.diagnostics_id = uuid.uuid4().hex[:16]
    return settings.diagnostics_id


def build_report(kind: str, version: str, settings, log_lines: List[str], speech: str = "",
                 description: str = "", crashed: Optional[bool] = None) -> Dict[str, object]:
    lines = safe_lines(log_lines)
    report: Dict[str, object] = {
        "kind": kind,
        "install": install_id(settings),
        "system": system_summary(version, settings, speech),
        "errors": error_places(log_lines),
        "performance": performance_summary(log_lines),
    }
    if crashed is not None:
        report["last_run_crashed"] = crashed
    if kind == "problem":
        report["description"] = redact(description.strip())[:1000]
        report["log"] = lines
    return report


def performance_summary(lines: Iterable[str]) -> Dict[str, int]:
    """Extract timing counters only, without including the diagnostic log."""
    metrics: Dict[str, int] = {}
    for line in lines:
        query = re.search(r"slow focus query: (\d+)ms$", line)
        switch = re.search(r"window switch focus speech queued: app=(whatsapp-desktop|other) elapsed=(\d+)ms", line)
        watchdog = re.search(r"watchdog component=([a-z_]{1,40}) state=(failed|recovered) reason=[A-Za-z0-9_]+ "
                             r"failures=(\d+) recoveries=(\d+)", line)
        if watchdog:
            component, _, failures, recoveries = watchdog.groups()
            for suffix, value in (("failures", failures), ("recoveries", recoveries)):
                key = f"watchdog_{component}_{suffix}"
                metrics[key] = max(metrics.get(key, 0), int(value))
        repair = re.search(r"watchdog component=([a-z_]{1,40}) repair_actions=(\d+)", line)
        if repair:
            key = f"watchdog_{repair.group(1)}_repair_actions"
            metrics[key] = max(metrics.get(key, 0), int(repair.group(2)))
        if query:
            metrics["slow_focus_queries"] = metrics.get("slow_focus_queries", 0) + 1
            metrics["max_slow_focus_query_ms"] = max(metrics.get("max_slow_focus_query_ms", 0), int(query[1]))
        if switch:
            key = "max_whatsapp_focus_ms" if switch[1] == "whatsapp-desktop" else "max_other_focus_ms"
            metrics[key] = max(metrics.get(key, 0), int(switch[2]))
    return metrics


def read_log_tail(path: Path, max_bytes: int = 200_000) -> List[str]:
    try:
        with open(path, "rb") as f:
            f.seek(0, 2)
            size = f.tell()
            start = max(0, size - max_bytes)
            f.seek(start)
            lines = f.read().decode("utf-8", "replace").splitlines()
            if start:
                # A bounded tail can begin in the middle of a multi-line
                # sensitive debug record. Wait for the next dated log entry.
                if lines:
                    lines = lines[1:]
                index = next((i for i, line in enumerate(lines) if _TIMESTAMP.match(line)), len(lines))
                lines = lines[index:]
            return lines
    except OSError:
        return []


def send(report: Dict[str, object], version: str, timeout: float = 20.0) -> bool:  # pragma: no cover - network
    import urllib.request
    body = json.dumps(report).encode("utf-8")
    req = urllib.request.Request(REPORT_URL, data=body, method="POST", headers={
        "content-type": "application/json", "user-agent": f"KasaScreenReader/{version}"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:  # noqa: S310
        return 200 <= resp.status < 300
