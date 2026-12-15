"""The Kasa vision pack: camera capture and handwriting reading, downloaded only when someone asks for them.

These parts (OpenCV, NumPy, ONNX Runtime, tokenizers and the TrOCR handwriting model) were about 245 MB of the
installed program. Most people never use them, so the installer no longer carries them. The first time someone
captures a page with the camera or reads handwriting, Kasa asks, downloads the pinned files, checks every
SHA-256 fingerprint, and keeps them in %LOCALAPPDATA%\\KasaScreenReader\\addons, which Kasa updates leave alone.

Printed image files do not need the pack: Windows' own OCR helper decodes and shrinks them.
"""

from __future__ import annotations

import hashlib
import os
import platform
import shutil
import sys
import uuid
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Optional

# Change PACK_SET whenever a pin below changes, so old copies are replaced instead of mixed.
PACK_SET = "vision-1-cp312"
PYTHON = (3, 12)


@dataclass(frozen=True)
class PackFile:
    name: str
    url: str
    sha256: str
    size: int
    kind: str  # "wheel" or "model"


_PYPI = "https://files.pythonhosted.org/packages"
_MODEL = "https://huggingface.co/Xenova/trocr-small-handwritten/resolve/9ef961fec33b56615026fbe77b9da68d6237cddb"

# The same versions Kasa 0.44.44 shipped and tested inside the installer (x64).
FILES_X64 = (
    PackFile("numpy", f"{_PYPI}/d1/71/b1ce51834c21020d189332979d38ba7350eb6cd7ca8c8ec424a663b0ca6f/"
             "numpy-2.5.5-cp312-cp312-win_amd64.whl",
             "919eb420662b0b4ba34889df503f3d5329775b0c1d5f7e5f5af4fba8315b1e30", 12_580_189, "wheel"),
    PackFile("OpenCV", f"{_PYPI}/ad/8d/db8673846ee53cbb5de4c2b4decc11cf733e203eb7d5146297869f69bd48/"
             "opencv_python_headless-4.14.0.94-cp37-abi3-win_amd64.whl",
             "cbed65415b8f6a9541c705afe3e64795840524d0ff3bc58f507826284a1dc64b", 41_028_030, "wheel"),
    PackFile("ONNX Runtime", f"{_PYPI}/a9/3e/27039badc39a1b01628b6b40b1ff1bf4a886e6dfb2f311c483606b7c86f7/"
             "onnxruntime-1.32.0-cp312-cp312-win_amd64.whl",
             "efe7456952c243a05a53d5b8732953625144642c2f3989094277f6217f0c0c40", 16_698_767, "wheel"),
    PackFile("tokenizers", f"{_PYPI}/d1/6c/24f074c9a0efb98e61b20aafe6b2641922d5db24e447d5d6daffd9e17555/"
             "tokenizers-0.23.3-cp310-abi3-win_amd64.whl",
             "1f0823bb00c5fdc98e487354d54dd55a03848d61a1a0bf29a68c77f24f3b26c3", 2_872_101, "wheel"),
    PackFile("encoder_model_quantized.onnx", f"{_MODEL}/onnx/encoder_model_quantized.onnx?download=true",
             "2f29edbd925f8a49c9c7d1349895f960cf09d2efdc76fe23f957048d476e0d03", 23_082_942, "model"),
    PackFile("decoder_model_quantized.onnx", f"{_MODEL}/onnx/decoder_model_quantized.onnx?download=true",
             "40166e4f975b3cecd24bb422db80eb06912777c8e8a56ab44f6bd771ec5df553", 40_159_904, "model"),
    PackFile("tokenizer.json", f"{_MODEL}/tokenizer.json?download=true",
             "68bcb5468c854362a615f3d2ff6a5e4091a85f4c8198993ed9a30afe0b143737", 4_494_727, "model"),
)

MODEL_FILES = tuple(f.name for f in FILES_X64 if f.kind == "model")
MODULES = ("numpy", "cv2", "onnxruntime", "tokenizers")


class PackCanceled(Exception):
    pass


def download_megabytes() -> int:
    return round(sum(f.size for f in FILES_X64) / 1_000_000)


def addons_dir() -> Path:
    override = os.environ.get("KASA_ADDONS_DIR")
    if override:
        return Path(override)
    if sys.platform == "win32":
        base = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
        return Path(base) / "KasaScreenReader" / "addons"
    from ..core.settings import default_config_dir
    return default_config_dir() / "addons"


def pack_dir() -> Path:
    return addons_dir() / PACK_SET


def site_dir() -> Path:
    return pack_dir() / "site"


def model_dir() -> Path:
    return pack_dir() / "model"


def unsupported_reason() -> str:
    """Why this computer cannot use the downloadable pack, or '' if it can."""
    if sys.platform != "win32":
        return "The vision pack is only available on Windows."
    if platform.machine().upper() not in ("AMD64", "X86_64"):
        return "Camera and handwriting reading are not yet available on this kind of processor."
    if tuple(sys.version_info[:2]) != PYTHON:
        return "This build of Kasa cannot use the vision pack."
    return ""


def installed() -> bool:
    marker = pack_dir() / "ready.txt"
    try:
        if marker.read_text(encoding="utf-8").strip() != PACK_SET:
            return False
    except OSError:
        return False
    return all((model_dir() / name).is_file() for name in MODEL_FILES) and all(
        (site_dir() / module).is_dir() for module in MODULES)


_activated = False


def activate() -> bool:
    """Put an installed pack on the import path. True if the vision modules can now be imported."""
    global _activated
    if _activated:
        return True
    if installed():
        site = str(site_dir())
        if site not in sys.path:
            sys.path.insert(0, site)
        if sys.platform == "win32":
            for sub in ("", "numpy.libs", "cv2", os.path.join("onnxruntime", "capi")):
                folder = os.path.join(site, sub)
                if os.path.isdir(folder):
                    try:
                        os.add_dll_directory(folder)
                    except OSError:
                        pass
        _activated = True
        return True
    # Developers and tests may have the packages installed normally.
    if all(_importable(module) for module in MODULES):
        _activated = True
        return True
    return False


def _importable(module: str) -> bool:
    if module in sys.modules:
        return True
    import importlib.util
    try:
        return importlib.util.find_spec(module) is not None
    except (ImportError, ValueError):
        return False


def handwriting_model_dir() -> Path:
    """Where the handwriting model lives: the downloaded pack, or (older builds) beside the program."""
    if installed():
        return model_dir()
    return Path(getattr(sys, "_MEIPASS", Path(__file__).parent)) / "handwriting_model"


def ready() -> bool:
    """True when camera capture and handwriting reading can run now."""
    return activate() and all((handwriting_model_dir() / name).is_file() for name in MODEL_FILES)


def _safe_member(name: str) -> Optional[str]:
    """The path to extract a wheel entry to, or None to skip it. Refuses anything that could leave the folder."""
    parts = name.replace("\\", "/").split("/")
    if not name or name.endswith("/") or name.startswith("/") or ":" in parts[0] or ".." in parts or "" in parts[:-1]:
        return None
    if parts[0].endswith(".data"):  # scripts and headers: not needed to import the package
        return None
    return "/".join(parts)


def _extract_wheel(wheel: str, site: Path) -> None:
    with zipfile.ZipFile(wheel) as archive:
        for info in archive.infolist():
            member = _safe_member(info.filename)
            if member is None:
                continue
            target = site / member
            target.parent.mkdir(parents=True, exist_ok=True)
            with archive.open(info) as source, open(target, "wb") as out:
                shutil.copyfileobj(source, out, 1 << 20)


def _remove(path: Path) -> None:
    shutil.rmtree(path, ignore_errors=True)


def install(progress: Callable[[str], None] = lambda message: None,
            canceled: Callable[[], bool] = lambda: False,
            downloader=None) -> None:
    """Download, verify and unpack the pack. Raises PackCanceled, or another error if anything fails;
    nothing is marked ready unless every file passed its fingerprint check."""
    reason = unsupported_reason()
    if reason and downloader is None:
        raise RuntimeError(reason)
    if downloader is None:
        from ..core.updater import UpdateInfo, download

        def downloader(item: PackFile) -> str:
            return download(UpdateInfo(item.name, item.url, item.sha256, ""), timeout=45.0)

    root = addons_dir()
    root.mkdir(parents=True, exist_ok=True)
    staging = root / f".staging-{uuid.uuid4().hex}"
    (staging / "site").mkdir(parents=True)
    (staging / "model").mkdir()
    try:
        for number, item in enumerate(FILES_X64, 1):
            if canceled():
                raise PackCanceled()
            progress(f"Downloading the vision pack, part {number} of {len(FILES_X64)}.")
            path = downloader(item)
            try:
                digest = hashlib.sha256()
                with open(path, "rb") as source:
                    for chunk in iter(lambda: source.read(1 << 20), b""):
                        digest.update(chunk)
                if digest.hexdigest() != item.sha256:
                    raise ValueError(f"{item.name} did not match its fingerprint. Nothing was installed.")
                if item.kind == "wheel":
                    _extract_wheel(path, staging / "site")
                else:
                    shutil.copyfile(path, staging / "model" / item.name)
            finally:
                try:
                    os.remove(path)
                except OSError:
                    pass
        (staging / "ready.txt").write_text(PACK_SET, encoding="utf-8")
        target = pack_dir()
        _remove(target)
        os.replace(staging, target)
        for old in root.iterdir():
            if old.is_dir() and old.name != PACK_SET and old.name.startswith(("vision-", ".staging-")):
                _remove(old)
        progress("The vision pack is ready.")
    finally:
        _remove(staging)
