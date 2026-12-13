"""Stage pinned model assets when building the Windows installer."""
from __future__ import annotations

import hashlib
import shutil
import sys
import urllib.request
from pathlib import Path

BASE = "https://huggingface.co/Xenova/trocr-small-handwritten/resolve/9ef961fec33b56615026fbe77b9da68d6237cddb"
ASSETS = {
    "onnx/encoder_model_quantized.onnx": "2f29edbd925f8a49c9c7d1349895f960cf09d2efdc76fe23f957048d476e0d03",
    "onnx/decoder_model_quantized.onnx": "40166e4f975b3cecd24bb422db80eb06912777c8e8a56ab44f6bd771ec5df553",
    "tokenizer.json": "68bcb5468c854362a615f3d2ff6a5e4091a85f4c8198993ed9a30afe0b143737",
}


def digest(path: Path) -> str:
    hashed = hashlib.sha256()
    with path.open("rb") as source:
        for block in iter(lambda: source.read(1 << 20), b""):
            hashed.update(block)
    return hashed.hexdigest()


def stage(folder: Path) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    for source, expected in ASSETS.items():
        target = folder / Path(source).name
        if target.is_file() and digest(target) == expected:
            continue
        pending = target.with_suffix(".part")
        try:
            with urllib.request.urlopen(f"{BASE}/{source}?download=true", timeout=90) as remote, pending.open("wb") as out:
                shutil.copyfileobj(remote, out)
            if digest(pending) != expected:
                raise RuntimeError(f"The model file {target.name} failed its checksum.")
            pending.replace(target)
        finally:
            pending.unlink(missing_ok=True)


if __name__ == "__main__":
    stage(Path(sys.argv[1]))
