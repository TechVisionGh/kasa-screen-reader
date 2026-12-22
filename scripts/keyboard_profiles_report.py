"""Writes docs/KEYBOARD_PROFILES.md from Kasa's shortcut manifest (src/kasa_sr/core/keyboard_profiles.py):
every shortcut of Kasa Classic and Kasa Navigator per layout, with its source, status and repeat behaviour, and
the coverage counts. Run: python scripts/keyboard_profiles_report.py"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
from kasa_sr.core.keyboard_profiles import LAYERS, LAYOUTS, PROFILES, ROWS, SOURCES, coverage  # noqa: E402

out = ["# Kasa keyboard profiles: shortcut manifest and coverage", "",
       "Generated from `src/kasa_sr/core/keyboard_profiles.py`. Do not edit by hand.", "",
       "Kasa means the profile's screen reader key (Insert or Caps Lock, chosen with Kasa+Ctrl+Shift+K).", "",
       "## References", ""]
out += [f"- `{k}`: {v}" for k, v in SOURCES.items()]
out += ["", "## Coverage", "", "| Profile | Layout | Implemented | App owned | Alternative key | Needs capability | Product specific |",
        "| --- | --- | --- | --- | --- | --- | --- |"]
for (profile, layout), counts in sorted(coverage().items()):
    out.append(f"| {PROFILES[profile][0]} | {layout.capitalize()} | {counts.get('implemented', 0)} | "
               f"{counts.get('app owned', 0)} | {counts.get('alternative key', 0)} | {counts.get('needs capability', 0)} | {counts.get('product specific', 0)} |")
for profile in ("classic", "navigator"):
    for layout in LAYOUTS:
        out += ["", f"## {PROFILES[profile][0]}, {layout.capitalize()} layout", "",
                "| Keys | What it does | Where | Repeat | Source | Status |", "| --- | --- | --- | --- | --- | --- |"]
        for r in ROWS:
            if r.profile == profile and r.layout in (layout, "both"):
                keys = r.gesture.replace(" ", ", then ")
                out.append(f"| {keys} | {r.description} | {r.context} | {r.repeat or '-'} | {r.source}: {r.section} "
                           f"| {r.status} |")
out += ["", "## Layered commands", ""]
for name, keys in LAYERS.items():
    out.append(f"- `{name}`: " + ", ".join(f"{k.upper()} = {v}" for k, v in keys.items()))
(ROOT / "docs" / "KEYBOARD_PROFILES.md").write_text("\n".join(out) + "\n", encoding="utf-8")
print("written", len(out), "lines")
