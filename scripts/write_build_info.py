"""Write kasa_sr/_build_info.json into a staged package tree, so the built program can prove which public
source it came from. Run by scripts/build_windows.ps1 after the protected tree is staged.

Usage: python scripts/write_build_info.py <package_dir> [<source_package_dir>]
  <package_dir>        the kasa_sr folder that will be bundled (e.g. build/protected-src/kasa_sr)
  <source_package_dir> the original, uncompiled kasa_sr folder to hash (default: src/kasa_sr)

The source hash is taken over the ORIGINAL .py files, so a plain source checkout of the same commit verifies.
"""
import datetime
import json
import os
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from kasa_sr import __version__
from kasa_sr.core import provenance


def git(*args: str) -> str:
    try:
        return subprocess.check_output(["git", *args], text=True).strip()
    except (OSError, subprocess.CalledProcessError):
        return ""


def main() -> None:
    pkg = Path(sys.argv[1]).resolve()
    src_pkg = Path(sys.argv[2]).resolve() if len(sys.argv) > 2 else Path("src/kasa_sr").resolve()
    commit = os.environ.get("GITHUB_SHA") or git("rev-parse", "HEAD")
    info = {
        "version": __version__,
        "commit": commit,
        "built_at": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "source_hash": provenance.source_hash(src_pkg),
        "source_file_count": len(provenance._iter_source_files(src_pkg)),
    }
    (pkg / "_build_info.json").write_text(json.dumps(info, indent=2) + "\n", encoding="utf-8")
    print(f"build info: {info['version']} {info['commit'][:7]} hash {info['source_hash'][:12]}")


if __name__ == "__main__":
    main()
