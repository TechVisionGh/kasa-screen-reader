"""Build src/kasa_sr/speech/english_ipa.tsv.gz, the English words the Africa-TTS voices say in English.

Source: the CMU Pronouncing Dictionary (BSD licence), https://github.com/cmusphinx/cmudict, cmudict.dict.
Kept: the first pronunciation of each word made of letters and apostrophes, up to 18 letters. Usage:

    python scripts/make_english_ipa.py path/to/cmudict.dict
"""

import gzip
import pathlib
import re
import sys


def main(source: str) -> None:
    words = {}
    for line in open(source, encoding="utf-8"):
        line = line.split("#")[0].strip()
        if not line:
            continue
        word, *phones = line.split()
        if "(" in word or not re.fullmatch(r"[a-z][a-z']*", word) or len(word) > 18:
            continue
        words[word] = " ".join(phones)
    target = pathlib.Path(__file__).resolve().parents[1] / "src/kasa_sr/speech/english_ipa.tsv.gz"
    with gzip.open(target, "wt", encoding="utf-8", compresslevel=9) as out:
        out.write("\n".join(f"{w}\t{p}" for w, p in words.items()) + "\n")
    print(f"{len(words)} words written to {target}")


if __name__ == "__main__":
    main(sys.argv[1])
