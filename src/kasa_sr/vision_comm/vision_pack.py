"""The Kasa vision pack: camera capture and handwriting reading, downloaded only when someone asks for them.

These parts (OpenCV, NumPy, ONNX Runtime, tokenizers and the TrOCR handwriting model) were about 245 MB of the
installed program. Most people never use them, so the installer no longer carries them. The first time someone
captures a page with the camera or reads handwriting, Kasa asks, downloads the pinned files, checks every
SHA-256 fingerprint, and keeps them in %LOCALAPPDATA%\\KasaScreenReader\\addons, which Kasa updates leave alone.

Printed image files do not need the pack: Windows' own OCR helper decodes and shrinks them.
"""

from __future__ import annotations

import os
import shutil
import sys
import uuid
from pathlib import Path
from typing import Callable

from ..core.addons import (PackCanceled, PackFile, add_site, addons_dir, default_downloader,  # noqa: F401
                           extract_wheel, megabytes, remove_tree, sha256_of)

# Change PACK_SET whenever a pin below changes, so old copies are replaced instead of mixed.
PACK_SET = "vision-2-cp312"
PYTHON = (3, 12)



_PYPI = "https://files.pythonhosted.org/packages"
_MODEL = "https://huggingface.co/Xenova/trocr-small-handwritten/resolve/9ef961fec33b56615026fbe77b9da68d6237cddb"

# The versions Kasa 0.44.44 shipped and tested inside the installer (x64), except ONNX Runtime (see below).
FILES_X64 = (
    PackFile("numpy", f"{_PYPI}/d1/71/b1ce51834c21020d189332979d38ba7350eb6cd7ca8c8ec424a663b0ca6f/"
             "numpy-2.5.5-cp312-cp312-win_amd64.whl",
             "919eb420662b0b4ba34889df503f3d5329775b0c1d5f7e5f5af4fba8315b1e30", 12_580_189, "wheel"),
    PackFile("OpenCV", f"{_PYPI}/ad/8d/db8673846ee53cbb5de4c2b4decc11cf733e203eb7d5146297869f69bd48/"
             "opencv_python_headless-4.14.0.94-cp37-abi3-win_amd64.whl",
             "cbed65415b8f6a9541c705afe3e64795840524d0ff3bc58f507826284a1dc64b", 41_028_030, "wheel"),
    # 1.28, the same ONNX Runtime the natural voices' engine carries: Windows loads only one onnxruntime.dll per
    # program, and a newer Python package cannot use an older DLL that the voices loaded first.
    PackFile("ONNX Runtime", f"{_PYPI}/3e/3b/986ca67c274932ba9ac5332fb10de56f643dfd433c74e33f8ae8f847cf24/"
             "onnxruntime-1.28.0-cp312-cp312-win_amd64.whl",
             "c35064f9b3c43c81c5d5d282091401d0f1ff22796d93ccade4ea2ece5e137ab8", 13_755_036, "wheel"),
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


def download_megabytes() -> int:
    return megabytes(FILES_X64)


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
    from ..core.arch import can_use_amd64_packs, process_bits
    if process_bits() == 32:
        return "Camera and handwriting reading need the 64-bit Kasa."
    if not can_use_amd64_packs():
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
        add_site(site_dir(), ("numpy.libs", "cv2", os.path.join("onnxruntime", "capi")))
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




def install(progress: Callable[[str], None] = lambda message: None,
            canceled: Callable[[], bool] = lambda: False,
            downloader=None) -> None:
    """Download, verify and unpack the pack. Raises PackCanceled, or another error if anything fails;
    nothing is marked ready unless every file passed its fingerprint check."""
    reason = unsupported_reason()
    if reason and downloader is None:
        raise RuntimeError(reason)
    downloader = downloader or default_downloader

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
                if sha256_of(path) != item.sha256:
                    raise ValueError(f"{item.name} did not match its fingerprint. Nothing was installed.")
                if item.kind == "wheel":
                    extract_wheel(path, staging / "site")
                else:
                    shutil.copyfile(path, staging / "model" / item.name)
            finally:
                try:
                    os.remove(path)
                except OSError:
                    pass
        (staging / "ready.txt").write_text(PACK_SET, encoding="utf-8")
        target = pack_dir()
        remove_tree(target)
        os.replace(staging, target)
        for old in root.iterdir():
            if old.is_dir() and old.name != PACK_SET and old.name.startswith(("vision-", ".staging-")):
                remove_tree(old)
        progress("The vision pack is ready.")
    finally:
        remove_tree(staging)
