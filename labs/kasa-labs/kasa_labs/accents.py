"""British English from American pronunciations, by rule, as a speaker of modern southern British English
(Received Pronunciation) would say them. US input is ARPAbet from the CMU dictionary."""
import re
from typing import List, Sequence

VOWELS = {"AA", "AE", "AH", "AO", "AW", "AY", "EH", "ER", "EY", "IH", "IY", "OW", "OY", "UH", "UW", "AX"}

# BATH words: American "a" as in cat, British "ah" as in father, before f, s, th and some n-clusters.
_BATH_RE = re.compile(r"(?:^|[^aeiou])a(?:ff|ft|f$|ss|sk|sp|st|sh$|th|nce|nt|nch|nd|lf|lm|ugh)")
_BATH_EXCEPT = set("""gas mass mascot ant cant hand and band land stand grand sand candle handle bandage
banter fancy cancer romance chance answer pants plant can't shan't""".split()) - {"chance", "answer", "plant",
                                                                                   "can't", "shan't"}
# Words with their own British form (stress or vowels differ in more than the rules above).
LEXICON = {
    "schedule": "SH EH1 JH UWB0 L", "tomato": "T AH0 M AAB1 T OWB0", "leisure": "L EH1 ZH AH0",
    "either": "AY1 DH AH0", "neither": "N AY1 DH AH0", "privacy": "P R IH1 V AH0 S IY0",
    "vitamin": "V IH1 T AH0 M IH0 N", "garage": "G AE1 R AAB0 ZH", "advertisement": "AH0 D V ER1 T IH0 S M AH0 N T",
    "aluminum": "AE2 L Y UWB0 M IH1 N IY0 AH0 M", "aluminium": "AE2 L Y UWB0 M IH1 N IY0 AH0 M",
    "lieutenant": "L EH0 F T EH1 N AH0 N T", "zebra": "Z EH1 B R AH0", "route": "R UWB1 T", "z": "Z EH1 D",
    "data": "D EY1 T AH0", "mobile": "M OWB1 B AY0 L", "missile": "M IH1 S AY0 L", "progress": "P R OWB1 G R EH0 S",
    "process": "P R OWB1 S EH0 S", "address": "AH0 D R EH1 S", "debris": "D EH1 B R IY0",
    "can't": "K AAB1 N T", "dance": "D AAB1 N S", "chance": "CH AAB1 N S", "answer": "AAB1 N S AH0",
}


def to_british(word: str, us: Sequence[str]) -> List[str]:
    if word in LEXICON:
        return LEXICON[word].split()
    ph = list(us)
    out: List[str] = []
    w = word.lower()
    for i, p in enumerate(ph):
        base, stress = p.rstrip("012"), p[len(p.rstrip("012")):]
        nxt = ph[i + 1].rstrip("012") if i + 1 < len(ph) else None
        prev_out = out[-1].rstrip("012") if out else None
        if base == "R" and (nxt is None or nxt not in VOWELS):
            # Non-rhotic: r is said only before a vowel. The vowel before it takes its British form.
            if prev_out in ("AA", "AAB"):
                out[-1] = "AAB" + out[-1][len(prev_out):]
            elif prev_out in ("AO", "AOB", "OW", "OWB"):
                out[-1] = "AOB" + out[-1][len(prev_out):]
            elif prev_out in ("IH", "IY"):
                out[-1] = "IAB" + out[-1][len(prev_out):]
            elif prev_out in ("EH", "EY", "AE"):
                out[-1] = "EAB" + out[-1][len(prev_out):]
            elif prev_out in ("UH", "UW"):
                out[-1] = "UAB" + out[-1][len(prev_out):]
            elif prev_out == "AY":
                out.append("AX0")      # fire: "fai-uh"
            elif prev_out == "AW":
                out.append("AX0")
            continue
        if base == "ER":
            if stress == "0":
                out.append("AX0")     # better: "bett-uh"
            else:
                out.append("ERB" + stress)
                if nxt in VOWELS:
                    out.append("R")   # linking r: "very", "starring"
            continue
        if base == "AA":
            # LOT words are spelled with o (hot, box) or "wa/qua" (watch, quality); "father" keeps ah.
            if "o" in w or re.search(r"(?:w|qu)a", w):
                out.append("OH" + stress)
            else:
                out.append("AAB" + stress)
            continue
        if base == "AE" and stress in ("1", "2") and _BATH_RE.search(w) and w not in _BATH_EXCEPT:
            out.append("AAB" + stress)
            continue
        if base == "AO":
            out.append(("OH" if ("o" in w and "aw" not in w and "au" not in w and "ought" not in w
                                 and "or" not in w) else "AOB") + stress)
            continue
        mapped = {"OW": "OWB", "AH": ("AHB" if stress in ("1", "2") else "AH"), "UW": "UWB"}.get(base, base)
        out.append(mapped + stress)
    return out
