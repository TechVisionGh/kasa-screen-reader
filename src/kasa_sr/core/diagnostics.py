"""Diagnostics for the Kasa team: how Kasa behaves on testers' computers, so problems can be fixed.

Two ways, both by consent:

* **Kasa+Ctrl+F12, "Send a problem report"**: you describe the problem in a few words if you like, and Kasa sends
  that, a summary of your computer and Kasa's recent log. Asked every time; nothing is sent without your yes.
* **Share diagnostics (off unless you turn it on)**: when Kasa starts, it sends a short health summary (version,
  Windows, voice, whether the last run ended in a crash, how many errors and where in Kasa's code they happened).

What is never sent: what is on your screen, what you type or hear, page or window titles, file names, message
text, passwords or keys. Every line goes through ``redact`` first; quoted text, numbers longer than four digits,
e-mail addresses, web addresses and the user folder name are removed.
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


def redact(line: str) -> str:
    line = _USER_DIR.sub(r"\1…", line)
    line = _URL.sub("[address]", line)
    line = _EMAIL.sub("[email]", line)
    line = _QUOTED.sub("'…'", line)
    line = _KEYLIKE.sub("[hidden]", line)
    return _LONG_NUMBER.sub("[number]", line)


def safe_lines(lines: Iterable[str], limit: int = MAX_LINES) -> List[str]:
    out = []
    for raw in lines:
        low = raw.lower()
        if any(d in low for d in _DROP):
            continue
        out.append(redact(raw.rstrip("\r\n"))[:400])
    return out[-limit:]


def error_places(lines: Iterable[str]) -> Dict[str, int]:
    """Where errors happened in Kasa's own code ("runtime.py:2165 _watchdog: OverflowError"), counted."""
    counts: Counter = Counter()
    last_frame = ""
    for line in lines:
        m = re.search(r'File "[^"]*?(kasa_sr[\\/][^"]+)", line (\d+), in (\w+)', line)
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
    }
    if crashed is not None:
        report["last_run_crashed"] = crashed
    if kind == "health":
        report["performance"] = performance_summary(log_lines)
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
            f.seek(max(0, size - max_bytes))
            return f.read().decode("utf-8", "replace").splitlines()
    except OSError:
        return []


def send(report: Dict[str, object], version: str, timeout: float = 20.0) -> bool:  # pragma: no cover - network
    import urllib.request
    body = json.dumps(report).encode("utf-8")
    req = urllib.request.Request(REPORT_URL, data=body, method="POST", headers={
        "content-type": "application/json", "user-agent": f"KasaScreenReader/{version}"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:  # noqa: S310
        return 200 <= resp.status < 300
