"""Reject unexpected package growth before publishing Windows builds.

All budgets are decimal megabytes (1 MB = 1,000,000 bytes). Only the shipped
program folder and setup executable are measured, not optional downloaded packs
or CI artifact archives. No runtime dependency or files are removed.
"""
from __future__ import annotations

import argparse
from pathlib import Path

# Measured prior build: 16.19 MB installer, 40.97 MB program. Bundled ECI adds ~5 MB / 11.55 MB.
INSTALLER_BUDGET = 23_000_000
PROGRAM_BUDGET = 54_000_000


def check_package(path: Path, budget: int, *, directory: bool) -> tuple[bool, int, list]:
    if directory:
        if not path.is_dir():
            raise FileNotFoundError(path)
        files = [(p.relative_to(path).as_posix(), p.stat().st_size)
                 for p in path.rglob("*") if p.is_file()]
    else:
        if not path.is_file():
            raise FileNotFoundError(path)
        files = [(path.name, path.stat().st_size)]
    total = sum(size for _, size in files)
    return 0 < total <= budget, total, sorted(files, key=lambda row: (-row[1], row[0]))[:10]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("kind", choices=("program", "installer"))
    parser.add_argument("path", type=Path)
    args = parser.parse_args()
    directory = args.kind == "program"
    budget = PROGRAM_BUDGET if directory else INSTALLER_BUDGET
    try:
        ok, total, largest = check_package(args.path, budget, directory=directory)
    except OSError as exc:
        print(f"Cannot measure {args.kind}: {exc}")
        return 1
    print(f"Kasa {args.kind}: {total:,} bytes ({total / 1_000_000:.2f} MB); "
          f"budget {budget / 1_000_000:.0f} MB")
    for name, size in largest:
        print(f"  {size / 1_000_000:7.2f} MB  {name}")
    if not ok:
        print("Package empty or over budget. Review the largest files and optional packs before publishing.")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
