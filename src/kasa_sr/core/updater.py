"""Automatic updates from Kasa's public GitHub repository.

Kasa reads a small file, version.json, published next to each new installer:
    {"version": "0.15.0", "url": "https://.../KasaSetup-latest.exe", "sha256": "...", "notes": "..."}
If it names a newer version, Kasa says so; Kasa+U downloads the installer, checks its SHA-256 fingerprint
(a damaged or altered download is never run), installs it over the old version and starts Kasa again.
Settings are kept. Nothing is sent: it is one plain download of a public file.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import tempfile
import time
import urllib.request
from dataclasses import dataclass
from typing import Optional, Tuple

REPO = "TechVisionGh/kasa-screen-reader"
VERSION_URL = f"https://raw.githubusercontent.com/{REPO}/main/version.json"
# Every release goes here first; version.json is changed only by an approved stable promotion.
BETA_URL = f"https://raw.githubusercontent.com/{REPO}/main/beta.json"


@dataclass
class UpdateInfo:
    version: str
    url: str
    sha256: str
    notes: str = ""
    channel: str = "stable"


def parse_version(text: str) -> Tuple[int, ...]:
    return tuple(int(x) for x in re.findall(r"\d+", text or "")[:4]) or (0,)


def is_newer(candidate: str, current: str) -> bool:
    return parse_version(candidate) > parse_version(current)


def parse_info(data: dict, arch: str = "x64") -> Optional[UpdateInfo]:
    """Only supported x64 Kasa installations receive the x64 public installer."""
    if arch != "x64":
        return None
    try:
        version, url, sha = str(data["version"]), str(data["url"]), str(data["sha256"]).lower()
    except (KeyError, TypeError):
        return None
    if not url.startswith("https://") or not re.fullmatch(r"[0-9a-f]{64}", sha):
        return None
    return UpdateInfo(version, url, sha, str(data.get("notes", "")))


def official_release(info: UpdateInfo) -> bool:
    """The public update feed may name only a version-matched Kasa installer."""
    if not re.fullmatch(r"\d{1,6}\.\d{1,6}\.\d{1,6}", info.version):
        return False
    base = f"https://github.com/{REPO}/releases/download/v{info.version}/KasaSetup-{info.version}"
    return info.url == base + "-x64.exe"


def api_url(base_url: str) -> str:
    """The same feed file through GitHub's API, which is current within a minute. raw.githubusercontent.com can
    keep an old copy for five minutes or more after a release, so a new version was not found at once (owner,
    25 December: "update takes longer time to reflect")."""
    m = re.match(r"^https://raw\.githubusercontent\.com/([^/]+)/([^/]+)/([^/]+)/(.+)$", base_url or "")
    if not m:
        return ""
    owner, repo, ref, path = m.groups()
    return f"https://api.github.com/repos/{owner}/{repo}/contents/{path}?ref={ref}"


def _fetch(base_url: str, current: str, timeout: float) -> Optional[UpdateInfo]:
    from .arch import build_arch
    api = api_url(base_url)
    if api:
        try:
            req = urllib.request.Request(api, headers={"User-Agent": f"KasaScreenReader/{current}",
                                                       "Accept": "application/vnd.github.raw+json",
                                                       "Cache-Control": "no-cache"})
            with urllib.request.urlopen(req, timeout=timeout) as resp:  # noqa: S310 - fixed https URL
                info = parse_info(json.loads(resp.read(65536).decode("utf-8")), build_arch())
            return info if info and official_release(info) else None
        except Exception:
            pass  # rate limit or a blocked API: the plain file below still works
    # A different query each time skips GitHub's 5 minute cache, so a version published a minute ago is seen.
    url = f"{base_url}?t={int(time.time())}"
    req = urllib.request.Request(url, headers={"User-Agent": f"KasaScreenReader/{current}", "Cache-Control": "no-cache"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:  # noqa: S310 - fixed https URL
        info = parse_info(json.loads(resp.read(65536).decode("utf-8")), build_arch())
    return info if info and official_release(info) else None


def check(current: str, timeout: float = 6.0, beta: bool = False) -> Optional[UpdateInfo]:
    """The newer version, or None if Kasa is up to date (or the check could not be made). With ``beta``, the
    newest of the test and stable versions."""
    found = []
    errors = []
    for url in ([BETA_URL, VERSION_URL] if beta else [VERSION_URL]):
        try:
            info = _fetch(url, current, timeout)
            if info:
                info.channel = "beta" if url == BETA_URL else "stable"
            found.append(info)
        except Exception as exc:
            errors.append(exc)
    if not found and errors:
        raise errors[0]  # preserve an actionable error if both channels are unavailable
    best = None
    for info in found:
        if info and is_newer(info.version, current) and (best is None or is_newer(info.version, best.version)
                or (parse_version(info.version) == parse_version(best.version) and info.channel == "stable")):
            best = info
    return best


def mirror_urls(url: str) -> list:
    """The same file from other servers. raw.githubusercontent.com can stall on slow connections; jsDelivr
    serves the same commit's file from servers nearer to you. The fingerprint check is the same for all."""
    urls = [url]
    m = re.match(r"^https://raw\.githubusercontent\.com/([^/]+)/([^/]+)/([0-9a-f]{7,40})/(.+)$", url or "")
    if m:
        owner, repo, commit, path = m.groups()
        urls.append(f"https://cdn.jsdelivr.net/gh/{owner}/{repo}@{commit}/{path}")
        urls.append(f"https://github.com/{owner}/{repo}/raw/{commit}/{path}")
    return urls


def download(info: UpdateInfo, timeout: float = 30.0, progress=None, attempts: int = 8, opener=None,
             sized=None) -> str:
    """Download the installer and verify it. A dropped or stalled connection carries on where it stopped
    (HTTP Range), and other servers are tried, so a slow line still gets there. Raises on any mismatch."""
    opener = opener or urllib.request.urlopen
    fd, path = tempfile.mkstemp(prefix="KasaSetup-", suffix=".exe")
    os.close(fd)
    urls = mirror_urls(info.url)
    done, total, quarter, last_error = 0, 0, 0, None
    size_announced = False
    try:
        for attempt in range(attempts):
            url = urls[attempt % len(urls)] if attempt else urls[0]
            headers = {"User-Agent": "KasaScreenReader-updater"}
            if done:
                headers["Range"] = f"bytes={done}-"
            try:
                with opener(urllib.request.Request(url, headers=headers), timeout=timeout) as resp:  # noqa: S310
                    status = getattr(resp, "status", 200)
                    length = int(resp.headers.get("Content-Length") or 0)
                    if status == 206:
                        # Accept a resumed response only if it really begins where our file ends.
                        # A broken proxy or mirror can return 206 with the wrong bytes or total.
                        match = re.fullmatch(r"bytes (\d+)-(\d+)/(\d+)",
                                             resp.headers.get("Content-Range", ""))
                        if match:
                            first, last, full = map(int, match.groups())
                        if (not match or first != done or last < first or last >= full
                                or (length and length != last - first + 1)
                                or (total and total != full)):
                            done = total = 0
                            raise IOError("server returned an inconsistent download range")
                        total = full
                    elif status == 200:
                        done = 0  # full response: discard the partial file and its old size
                        total = length
                    else:
                        raise IOError(f"unexpected download response {status}")
                    if not size_announced and total and sized is not None:
                        sized(total)
                        size_announced = True
                    with open(path, "r+b" if done else "wb") as out:
                        out.seek(done)
                        out.truncate()
                        while True:
                            chunk = resp.read(1 << 16)
                            if not chunk:
                                break
                            if total and done + len(chunk) > total:
                                done = total = 0
                                raise IOError("server returned more bytes than advertised")
                            out.write(chunk)
                            done += len(chunk)
                            if progress is not None and total:
                                now = min(3, done * 4 // total)  # a word at 25, 50 and 75 percent
                                if now > quarter:
                                    quarter = now
                                    progress(now * 25)
                if total and done < total:
                    raise IOError("the connection closed early")
                break
            except Exception as exc:  # stalled or dropped: try again, from where it stopped
                last_error = exc
                time.sleep(min(10, 1 + attempt * 2))
        else:
            raise IOError(f"download did not finish after {attempts} tries: {last_error}")
        digest = hashlib.sha256()
        with open(path, "rb") as f:
            for chunk in iter(lambda: f.read(1 << 20), b""):
                digest.update(chunk)
        if digest.hexdigest() != info.sha256:
            raise ValueError("The downloaded update does not match its fingerprint. It was not installed.")
        return path
    except Exception:
        try:
            os.remove(path)
        except OSError:
            pass
        raise


def install(path: str, *, shutdown_chime: bool = True, extra_args=()) -> None:  # pragma: no cover - Windows only
    """Run the installer silently over the old version; it closes Kasa and starts the new one."""
    import subprocess
    args = [path, "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/TASKS=desktopicon", "/LAUNCH"]
    if not shutdown_chime:
        args.append("/KASAQUIETCHIME")
    args.extend(str(a) for a in extra_args)
    subprocess.Popen(args, close_fds=True, creationflags=0x00000008)  # DETACHED_PROCESS
