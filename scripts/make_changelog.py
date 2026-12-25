"""Write docs/CHANGELOG.md and the release dates Kasa shows, from whats_new.py and the git version tags.

Run it before every release (python scripts/make_changelog.py). A test fails if CHANGELOG.md is out of date, so a
version can never ship without being documented.
"""
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from kasa_sr.core import whats_new  # noqa: E402


def tag_dates() -> dict:
    try:
        out = subprocess.run(["git", "for-each-ref", "--format=%(refname:short) %(creatordate:short)", "refs/tags"],
                             cwd=ROOT, capture_output=True, text=True, check=True).stdout
    except (OSError, subprocess.CalledProcessError):
        return {}
    dates = {}
    for line in out.splitlines():
        name, _, date = line.partition(" ")
        if name.startswith("v") and date:
            dates[name[1:]] = date
    return dates


def main() -> None:
    known = dict(getattr(whats_new, "RELEASE_DATES", {}))
    known.update({v: d for v, d in tag_dates().items() if v in whats_new.WHATS_NEW and v not in known})
    today = time.strftime("%Y-%m-%d")
    # A version that was never tagged (it was replaced the same day) takes the date of the next tagged version
    # after it; one newer than every tag is being released today.
    later = None
    for version in sorted(whats_new.WHATS_NEW, key=whats_new.version_key, reverse=True):
        if version in known:
            later = known[version]
        else:
            known[version] = later or today
    dates = {v: known[v] for v in sorted(known, key=whats_new.version_key) if v in whats_new.WHATS_NEW}
    body = "".join(f'    "{v}": "{d}",\n' for v, d in dates.items())
    (ROOT / "src/kasa_sr/core/release_dates.py").write_text(
        '"""When each version of Kasa came out. Written by scripts/make_changelog.py; do not edit by hand."""\n\n'
        "RELEASE_DATES = {\n" + body + "}\n", encoding="utf-8")
    import importlib
    from kasa_sr.core import release_dates
    importlib.reload(release_dates)
    importlib.reload(whats_new)
    (ROOT / "docs/CHANGELOG.md").write_text(whats_new.changelog_markdown(), encoding="utf-8")
    print(f"{len(dates)} versions written")


if __name__ == "__main__":
    main()
