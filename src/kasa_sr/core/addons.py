"""Optional downloads ("packs") that keep the Kasa installer small.

A pack is a list of pinned files: Python wheels (unpacked into ``site``), single model files (copied into
``model``) and ``.tar.bz2`` archives (unpacked into the pack folder). Every file is downloaded with the
updater's resuming downloader, checked against its SHA-256 fingerprint, unpacked into a staging folder and
only then moved into place, so a failed or cancelled download never leaves a half-installed pack.

Packs live in %LOCALAPPDATA%\\KasaScreenReader\\addons, which Kasa updates leave alone; uninstalling Kasa
removes them. Used by the vision pack (camera and handwriting) and the natural voices pack.
"""

from __future__ import annotations

import hashlib
import os
import shutil
import sys
import tarfile
import uuid
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Iterable, Optional


@dataclass(frozen=True)
class PackFile:
    name: str
    url: str
    sha256: str
    size: int
    kind: str  # "wheel", "model" or "archive"


class PackCanceled(Exception):
    pass


def addons_dir() -> Path:
    override = os.environ.get("KASA_ADDONS_DIR")
    if override:
        return Path(override)
    if sys.platform == "win32":
        base = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
        return Path(base) / "KasaScreenReader" / "addons"
    from .settings import default_config_dir
    return default_config_dir() / "addons"


def megabytes(files: Iterable[PackFile]) -> int:
    return round(sum(f.size for f in files) / 1_000_000)


def safe_member(name: str) -> Optional[str]:
    """The path to unpack an archive entry to, or None to skip it. Refuses anything that could leave the folder."""
    parts = name.replace("\\", "/").split("/")
    if not name or name.endswith("/") or name.startswith("/") or ":" in parts[0] or ".." in parts or "" in parts[:-1]:
        return None
    if parts[0].endswith(".data"):  # wheel scripts and headers: not needed to import the package
        return None
    return "/".join(parts)


def extract_wheel(wheel: str, site: Path) -> None:
    with zipfile.ZipFile(wheel) as archive:
        for info in archive.infolist():
            member = safe_member(info.filename)
            if member is None:
                continue
            target = site / member
            target.parent.mkdir(parents=True, exist_ok=True)
            with archive.open(info) as source, open(target, "wb") as out:
                shutil.copyfileobj(source, out, 1 << 20)


def extract_archive(path: str, folder: Path) -> None:
    """Unpack a .tar.bz2 or .zip of plain files and folders. Links, devices and unsafe paths are skipped."""
    if zipfile.is_zipfile(path):
        with zipfile.ZipFile(path) as archive:
            for info in archive.infolist():
                member = safe_member(info.filename)
                if member is None:
                    continue
                target = folder / member
                if info.is_dir():
                    target.mkdir(parents=True, exist_ok=True)
                    continue
                if (info.external_attr >> 16) & 0o170000 == 0o120000:
                    continue  # a link
                target.parent.mkdir(parents=True, exist_ok=True)
                with archive.open(info) as source, open(target, "wb") as out:
                    shutil.copyfileobj(source, out, 1 << 20)
        return
    with tarfile.open(path, "r:bz2") as archive:
        for info in archive:
            member = safe_member(info.name)
            if member is None or not (info.isfile() or info.isdir()):
                continue
            target = folder / member
            if info.isdir():
                target.mkdir(parents=True, exist_ok=True)
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            source = archive.extractfile(info)
            if source is None:
                continue
            with source, open(target, "wb") as out:
                shutil.copyfileobj(source, out, 1 << 20)


def sha256_of(path: str) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as source:
        for chunk in iter(lambda: source.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def default_downloader(item: PackFile) -> str:
    from .updater import UpdateInfo, download
    return download(UpdateInfo(item.name, item.url, item.sha256, ""), timeout=45.0)


def unpack_into(item: PackFile, path: str, staging: Path) -> None:
    if item.kind == "wheel":
        extract_wheel(path, staging / "site")
    elif item.kind == "archive":
        extract_archive(path, staging)
    else:
        (staging / "model").mkdir(parents=True, exist_ok=True)
        shutil.copyfile(path, staging / "model" / item.name)


def fetch_verified(item: PackFile, downloader) -> str:
    path = downloader(item)
    if sha256_of(path) != item.sha256:
        try:
            os.remove(path)
        except OSError:
            pass
        raise ValueError(f"{item.name} did not match its fingerprint. Nothing was installed.")
    return path


def remove_tree(path: Path) -> None:
    shutil.rmtree(path, ignore_errors=True)


def merge_tree(source: Path, target: Path) -> None:
    """Move every file under ``source`` into ``target``, replacing files of the same name."""
    for root, _dirs, files in os.walk(source):
        relative = Path(root).relative_to(source)
        (target / relative).mkdir(parents=True, exist_ok=True)
        for name in files:
            os.replace(Path(root) / name, target / relative / name)


def install_files(pack: Path, files: Iterable[PackFile], progress: Callable[[str], None],
                  canceled: Callable[[], bool], downloader=None, label: str = "the pack") -> None:
    """Add the files of a pack that are not installed yet. Each file is marked done only once it is in place,
    so an interrupted download resumes with the files still missing."""
    downloader = downloader or default_downloader
    todo = [item for item in files if not (pack / ".ok" / item.sha256).is_file()]
    pack.mkdir(parents=True, exist_ok=True)
    for number, item in enumerate(todo, 1):
        if canceled():
            raise PackCanceled()
        progress(f"Downloading {label}, part {number} of {len(todo)}.")
        path = fetch_verified(item, downloader)
        staging = pack.parent / f".staging-{uuid.uuid4().hex}"
        try:
            staging.mkdir(parents=True)
            unpack_into(item, path, staging)
            if canceled():
                raise PackCanceled()
            merge_tree(staging, pack)
            (pack / ".ok").mkdir(exist_ok=True)
            (pack / ".ok" / item.sha256).write_text(item.name, encoding="utf-8")
        finally:
            remove_tree(staging)
            try:
                os.remove(path)
            except OSError:
                pass


def installed_files(pack: Path, files: Iterable[PackFile]) -> bool:
    return all((pack / ".ok" / item.sha256).is_file() for item in files)


def add_site(site: Path, dll_subfolders: Iterable[str] = ()) -> None:
    """Put a pack's Python packages on the import path, and its DLL folders on the DLL search path."""
    text = str(site)
    if text not in sys.path:
        sys.path.insert(0, text)
    if sys.platform == "win32":
        for sub in ("", *dll_subfolders):
            folder = os.path.join(text, sub)
            if os.path.isdir(folder):
                try:
                    os.add_dll_directory(folder)
                except OSError:
                    pass
