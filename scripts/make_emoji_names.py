"""Build src/kasa_sr/speech/emoji_names.json: every emoji (with skin tones, families, flags and keycaps) and the
short name a person would say, from the Unicode CLDR short names shipped in the `emoji` package
(pip install emoji). Run again when a new emoji version comes out."""
import json
import pathlib
import re

import emoji

out = {}
for seq, data in emoji.EMOJI_DATA.items():
    name = data.get("en", "").strip(":").replace("_", " ")
    if not name:
        continue
    name = re.sub(r"\s*-\s*", " ", name)  # "medium-dark" -> "medium dark"
    name = re.sub(r"\s+(light|medium light|medium|medium dark|dark) skin tone", r", \1 skin tone", name)
    first = ord(seq[0])
    if 0x1F1E6 <= first <= 0x1F1FF or (seq[0] == "\U0001F3F4" and len(seq) > 2):
        name = f"{name} flag"
    name = re.sub(r"^keycap (.+)$", r"keycap \1", name)
    for key in {seq, seq.replace("️", "")}:
        if key:
            out[key] = name
path = pathlib.Path(__file__).resolve().parents[1] / "src/kasa_sr/speech/emoji_names.json"
path.write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":"), sort_keys=True), encoding="utf-8")
print(len(out), "emoji names written,", path.stat().st_size // 1024, "KB, emoji package", emoji.__version__)
