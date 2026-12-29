"""Stage the owner-authorized, hash-verified ECI runtime outside PyInstaller's x64 binary scan."""
from __future__ import annotations

import hashlib
import json
import shutil
import sys
from pathlib import Path

NAMES = frozenset(["ECI.DLL","ECI.INI","ENU.SYN","ENG.SYN","DEU.SYN","ESP.SYN","ESM.SYN","FIN.SYN","FRA.SYN","FRC.SYN","ITA.SYN","PTB.SYN"])


def stage(source: Path, target: Path) -> None:
    manifest = json.loads((source / "manifest.json").read_text(encoding="utf-8"))
    if set(manifest) != NAMES:
        raise ValueError("Unexpected or incomplete Eloquence manifest")
    if set(p.name for p in source.iterdir()) != NAMES | {"manifest.json", "NOTICE.md"}:
        raise ValueError("Unexpected file in the Eloquence runtime directory")
    for name, entry in manifest.items():
        path = source / name
        if path.is_symlink() or not path.is_file():
            raise ValueError(f"Invalid Eloquence runtime file: {name}")
        data = path.read_bytes()
        if len(data) != entry["size"] or hashlib.sha256(data).hexdigest() != entry["sha256"]:
            raise ValueError(f"Eloquence runtime integrity check failed: {name}")
    target.mkdir(parents=True, exist_ok=True)
    for name in sorted(NAMES | {"manifest.json", "NOTICE.md"}):
        shutil.copyfile(source / name, target / name)


if __name__ == "__main__":
    stage(Path("packaging/eloquence_runtime"), Path(sys.argv[1]))
    print("Eloquence runtime staged and SHA-256 verified.")
