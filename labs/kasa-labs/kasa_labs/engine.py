"""Kasa Labs speech: text in, 16-bit mono PCM out."""
import ctypes
import os
import wave
from dataclasses import dataclass
from typing import List, Optional

import numpy as np

from .phonemes import (AFFRIC, ASPIR, DIPH, FRIC, GLIDE, LIQUID, NASAL, PHONES, STOP, SYLLABIC, VOWEL, Phone)
from .text import phrases, pronounce

NAMES = ("F0 AV OQ TL AH AF F1 B1 F2 B2 F3 B3 F4 B4 F5 B5 FNP BNP FNZ BNZ A2 A3 A4 A5 A6 AB F6 B6 AVP").split()
IDX = {n: i for i, n in enumerate(NAMES)}
FRAME_MS = 5

#: Tuned by recognizer tests (tune.py). dB values: 60 = full.
T = {"av_unstressed": 60.0,
     "av_liquid": 54.0,
     "av_nasal": 61.0,
     "ah_h": 52.0,
     "av_vfric": 47,
     "closure_max": 70.0,
     "av_bar": 42,
     "burst_db": 0,
     "burst_ms": 14.0,
     "velar_burst": 2.0,
     "ah_asp": 54,
     "asp_ms": 45,
     "share": 1.0,
     "trans": 0.75,
     "amp_smooth": 2,
     "fric_db": -3.0,
     "dur": 1.0,
     "bright": 0.0,
     "gain": 0.8,
     "av_stressed": 63.0}


@dataclass
class Voice:
    pitch: float = 118.0      # Hz at the start of a phrase
    pitch_range: float = 1.0
    rate: float = 1.0         # 1 = about 170 words a minute; 2 = twice as fast
    sample_rate: int = 22050
    oq: float = 0.55          # open quotient: lower = brighter, buzzier
    tilt: float = 0.0         # dB of extra roll-off: higher = softer
    breath: float = 52.0      # breath noise in the voice, dB (0 = none): softens the buzz
    f_scale: float = 1.0      # formant scale: 1.0 adult male, ~1.15 adult female
    gain: float = 1.0
    jitter: float = 0.01      # period-to-period pitch wobble (1%)
    shimmer: float = 0.08     # period-to-period loudness wobble
    accent: str = "us"        # "us" American English, "uk" British English


@dataclass
class Seg:
    ph: str
    phone: Phone
    stress: int
    dur: float = 0.0          # ms
    word_end: bool = False
    phrase_end: bool = False
    pause: float = 0.0        # ms of silence after (phrase boundaries)


# Function words are said weakly in running speech: no accent, reduced vowels, shorter. Saying every word with
# full stress is the main reason synthetic speech sounds robotic.
FUNCTION = set("""a an the and or but nor so yet of to in on at by for from with as into onto upon about than
that this these those is am are was were be been being has have had do does did will would shall should can could
may might must it its he him his she her they them their we us our you your i me my mine not no if then there
here what which who whom whose when where how up out off over""".split())
WEAK = {"the": "DH AH0", "a": "AH0", "an": "AH0 N", "and": "AH0 N D", "of": "AH0 V", "to": "T AH0",
        "for": "F ER0", "from": "F R AH0 M", "at": "AH0 T", "as": "AH0 Z", "can": "K AH0 N", "was": "W AH0 Z",
        "are": "ER0", "but": "B AH0 T", "than": "DH AH0 N", "that": "DH AH0 T", "them": "DH AH0 M",
        "her": "HH ER0", "your": "Y ER0", "you": "Y UW0", "some": "S AH0 M", "has": "HH AH0 Z", "have": "HH AH0 V",
        "had": "HH AH0 D", "do": "D UW0", "does": "D AH0 Z", "is": "IH0 Z", "or": "ER0", "were": "W ER0",
        "been": "B IH0 N", "will": "W AH0 L", "would": "W AH0 D", "could": "K AH0 D", "should": "SH AH0 D"}


def _segments(text: str, accent: str = "us") -> List[Seg]:
    segs: List[Seg] = []
    for words, ending in phrases(text):
        phrase_start = len(segs)
        content = [i for i, w in enumerate(words) if w not in FUNCTION]
        for wi, w in enumerate(words):
            func = w in FUNCTION and len(words) > 1
            # A weak form, unless the word ends the phrase ("what are you looking at?") or is alone.
            pr = WEAK[w].split() if func and w in WEAK and wi < len(words) - 1 else pronounce(w)
            if accent == "uk":
                from .accents import to_british
                pr = to_british(w, pr)
            first = len(segs)
            for p in pr:
                base = p.rstrip("012")
                if base not in PHONES:
                    continue
                stress = int(p[-1]) if p[-1].isdigit() else -1
                if func and stress > 0:
                    stress = 2
                seg = Seg(base, PHONES[base], stress)
                seg.func = func
                seg.accent = 0
                if stress == 1 and not func:
                    # Nuclear accent on the last content word of the phrase, lighter ones before it.
                    seg.accent = 2 if (content and wi == content[-1]) else 1
                segs.append(seg)
            if len(segs) > first:
                segs[-1].word_end = True
        if len(segs) > phrase_start:
            segs[-1].phrase_end = True
            segs[-1].pause = {",": 180, ".": 350, "?": 350, "!": 350}[ending]
            segs[-1].ending = ending
    return segs


def _durations(segs: List[Seg], rate: float) -> None:
    """Klatt's model: D = Dmin + (Dinh - Dmin) * percent / 100, the percents multiplied by the rules."""
    for i, s in enumerate(segs):
        k = 1.0
        nxt = segs[i + 1] if i + 1 < len(segs) else None
        prv = segs[i - 1] if i > 0 else None
        syll = s.phone.kind in SYLLABIC
        if getattr(s, "func", False):
            k *= 0.75
        # Phrase-final lengthening of the last syllable's vowel and its coda.
        tail_final = any(t.phrase_end for t in segs[i:i + 4]) and not any(
            t.phone.kind in SYLLABIC for t in segs[i + 1:i + 1 + next((j for j, t in enumerate(segs[i + 1:i + 5]) if t.phrase_end), 0) + 1])
        if tail_final:
            k *= 1.4
        if syll:
            if s.stress == 0:
                k *= 0.55
            elif s.stress == 2:
                k *= 0.8
            if not s.word_end and not (nxt and nxt.word_end):
                k *= 0.85      # not the word's last syllable
            if nxt and not nxt.phone.voiced and nxt.phone.kind in (STOP, FRIC, AFFRIC):
                k *= 0.8       # before a voiceless consonant
            elif nxt and nxt.word_end and nxt.phone.voiced and nxt.phone.kind not in SYLLABIC:
                k *= 1.15      # before a final voiced consonant
        else:
            if (nxt and nxt.phone.kind not in SYLLABIC and not s.word_end) or \
                    (prv and prv.phone.kind not in SYLLABIC and not prv.word_end):
                k *= 0.7       # consonant in a cluster
        # Fast speech squeezes the stretchable part of each sound fully and its minimum only gently, as people
        # do: vowels shorten, consonants keep enough time to be heard.
        stretch = max(0.0, (s.phone.dur - s.phone.dmin) * k)
        dmin = s.phone.dmin * min(1.0, k + 0.3)
        s.dur = (dmin / rate ** 0.6 + stretch / rate) * T["dur"]


def _base_frame(v: Voice) -> np.ndarray:
    f = np.zeros(len(NAMES))
    f[IDX["OQ"]], f[IDX["TL"]] = v.oq, v.tilt
    f[IDX["F4"]], f[IDX["B4"]] = 3300 * v.f_scale, 250
    f[IDX["F5"]], f[IDX["B5"]] = 3850 * v.f_scale, 300
    f[IDX["F6"]], f[IDX["B6"]] = 5200, 1000
    f[IDX["FNP"]], f[IDX["BNP"]], f[IDX["FNZ"]], f[IDX["BNZ"]] = 270, 100, 270, 100
    return f


def _formants(fr: np.ndarray, f, b, scale: float) -> None:
    fr[IDX["F1"]], fr[IDX["F2"]], fr[IDX["F3"]] = f[0] * scale, f[1] * scale, f[2] * scale
    fr[IDX["B1"]], fr[IDX["B2"]], fr[IDX["B3"]] = b


def _next_vowel(segs: List[Seg], i: int) -> Optional[Phone]:
    for t in segs[i + 1:i + 3]:
        if t.phone.kind in SYLLABIC:
            return t.phone
        if t.phone.kind not in (GLIDE, LIQUID):
            break
    return None


def _tracks(segs: List[Seg], v: Voice) -> np.ndarray:
    """Target frames, segment by segment, before smoothing."""
    rows: List[np.ndarray] = []
    marks: List[int] = []     # segment of each frame, for pitch (-1 edge, -2 pause)
    owner: List[int] = []     # segment whose formant movement each frame belongs to
    base = _base_frame(v)

    def emit(ms: float, fr: np.ndarray, seg_i: int, own: Optional[int] = None) -> None:
        n = max(1, int(round(ms / FRAME_MS)))
        for _ in range(n):
            rows.append(fr.copy())
            marks.append(seg_i)
            owner.append(seg_i if own is None else own)

    rows.append(base.copy()); marks.append(-1); owner.append(-1)
    for i, s in enumerate(segs):
        p = s.phone
        fr = base.copy()
        nv = _next_vowel(segs, i)
        if p.kind in (VOWEL, DIPH):
            fr[IDX["AV"]] = T["av_stressed"] if s.stress != 0 else T["av_unstressed"]
            if v.breath:
                fr[IDX["AH"]] = v.breath
            if p.kind == DIPH:
                a, b2 = fr.copy(), fr.copy()
                _formants(a, p.f, p.b, v.f_scale); _formants(b2, p.f_end, p.b, v.f_scale)
                emit(s.dur * 0.45, a, i)
                emit(s.dur * 0.55, b2, i)
            else:
                _formants(fr, p.f, p.b, v.f_scale)
                emit(s.dur, fr, i)
        elif p.kind in (GLIDE, LIQUID):
            _formants(fr, p.f, p.b, v.f_scale)
            fr[IDX["AV"]] = T["av_liquid"]
            emit(s.dur, fr, i)
        elif p.kind == NASAL:
            _formants(fr, p.f, p.b, v.f_scale)
            fr[IDX["AV"]] = T["av_nasal"]
            fr[IDX["FNZ"]], fr[IDX["BNZ"]] = p.fnz, 100
            fr[IDX["FNP"]], fr[IDX["BNP"]] = 270, 100
            emit(s.dur, fr, i)
        elif p.kind == ASPIR:
            target = nv or PHONES["AH"]
            _formants(fr, target.f, (300, 160, 300), v.f_scale)
            fr[IDX["AH"]] = T["ah_h"]
            emit(s.dur, fr, i)
        elif p.kind == FRIC:
            _formants(fr, p.f, p.b, v.f_scale)
            for k, val in p.fric.items():
                fr[IDX[k]] = val + (T["fric_db"] if k == "AF" else 0)
            if p.voiced:
                fr[IDX["AV"]] = T["av_vfric"]
                fr[IDX["AVP"]] = 40
            emit(s.dur, fr, i)
        elif p.kind in (STOP, AFFRIC):
            closure = min(s.dur * (0.75 if p.kind == STOP else 0.45), T["closure_max"] / v.rate)
            nxt = segs[i + 1] if i + 1 < len(segs) else None
            unreleased = p.kind == STOP and nxt is not None and nxt.phone.kind in (STOP, AFFRIC)
            if unreleased:
                closure = 20.0 / v.rate
            cl = base.copy()
            _formants(cl, p.f, p.b, v.f_scale)
            if p.voiced:
                cl[IDX["AV"]] = T["av_bar"]          # voice bar
                cl[IDX["F1"]] = 200
            emit(closure, cl, i)
            if p.kind == STOP and unreleased:
                pass  # a stop before another stop is not released: one closure, as in "dark blue"
            elif p.kind == STOP:
                bu = cl.copy()
                bu[IDX["AV"]] = 0
                for k, val in p.burst.items():
                    bu[IDX[k]] = val + T["burst_db"]
                emit(T["burst_ms"] * (T["velar_burst"] if s.ph in ("K", "G") else 1.0), bu, i)
                if not p.voiced and nv is not None and (s.stress != 0) and not s.word_end or \
                        (not p.voiced and nv is not None and i > 0 and segs[i - 1].word_end):
                    asp = base.copy()
                    _formants(asp, nv.f, (300, 200, 300), v.f_scale)
                    asp[IDX["AH"]] = T["ah_asp"]
                    emit(T["asp_ms"] * (1.3 if s.ph == "K" else 1.0) / v.rate, asp, i, i + 1)
                elif not p.voiced and nv is not None:
                    asp = base.copy()
                    _formants(asp, nv.f, (300, 200, 300), v.f_scale)
                    asp[IDX["AH"]] = T["ah_asp"] - 4
                    emit(20 / v.rate, asp, i, i + 1)
            else:  # affricate: closure then frication
                fz = base.copy()
                _formants(fz, p.f, p.b, v.f_scale)
                for k, val in p.fric.items():
                    fz[IDX[k]] = val
                if p.voiced:
                    fz[IDX["AV"]] = 45; fz[IDX["AVP"]] = 38
                emit(s.dur * 0.55 + 20, fz, i)
        if s.pause:
            sil = base.copy()
            _formants(sil, rows[-1][[IDX["F1"], IDX["F2"], IDX["F3"]]], (rows[-1][IDX["B1"]], rows[-1][IDX["B2"]], rows[-1][IDX["B3"]]), 1.0)
            emit(s.pause / v.rate ** 0.5, sil, -2)
    rows.append(base.copy()); marks.append(-1); owner.append(-1)
    m = np.array(rows)
    _formant_tracks(m, owner, segs, v)
    return m, marks


# Holmes-style transitions (Holmes, Mattingly and Shearme 1964): at each boundary the higher-ranked sound
# dominates. The boundary value lies near the dominant sound's target (its locus); the movement happens mostly
# inside the weaker sound. rank, share of the other sound at the boundary, ms of movement inside the other sound,
# ms inside itself.
RANK = {VOWEL: (2, 0.5, 60, 60), DIPH: (2, 0.5, 60, 60), GLIDE: (10, 0.2, 70, 20), LIQUID: (11, 0.25, 70, 20),
        NASAL: (16, 0.35, 50, 10), FRIC: (18, 0.4, 45, 10), STOP: (25, 0.4, 55, 5), AFFRIC: (25, 0.4, 50, 5),
        ASPIR: (0, 1.0, 0, 30)}
_FCOLS = ("F1", "F2", "F3", "B1", "B2", "B3")


def _seg_targets(s: Seg, v: Voice, segs: List[Seg], i: int):
    """(start target, end target) for F1-F3 and B1-B3."""
    p = s.phone
    if p.kind == ASPIR:
        nv = _next_vowel(segs, i) or PHONES["AH"]
        t = [x * v.f_scale for x in nv.f] + list((300, 160, 300))
        return np.array(t), np.array(t)
    a = np.array([x * v.f_scale for x in p.f] + list(p.b), float)
    e = np.array([x * v.f_scale for x in (p.f_end or p.f)] + list(p.b), float)
    return a, e


def _formant_tracks(m: np.ndarray, owner: List[int], segs: List[Seg], v: Voice) -> None:
    owner = np.array(owner)
    cols = [IDX[c] for c in _FCOLS]
    spans = {}
    for k, o in enumerate(owner):
        if o >= 0:
            spans.setdefault(o, [k, k])[1] = k
    order = sorted(spans)
    targets = {i: _seg_targets(segs[i], v, segs, i) for i in order}
    bound = {}  # (left, right) -> boundary value and transition lengths (frames) in each
    for a, b in zip(order, order[1:]):
        if spans[b][0] != spans[a][1] + 1:
            continue  # a pause between them: no transition
        ka, kb = segs[a].phone.kind, segs[b].phone.kind
        ra, rb = RANK[ka], RANK[kb]
        ta, tb = targets[a][1], targets[b][0]
        if segs[a].phone.kind == ASPIR:
            ta = tb
        if segs[b].phone.kind == ASPIR:
            tb = ta
        if ra[0] >= rb[0]:
            dom, share, ext, inner = ta, ra[1], ra[2], ra[3]
            val = dom + min(1.0, share * T["share"]) * (tb - dom)
            la, lb = inner, ext
        else:
            dom, share, ext, inner = tb, rb[1], rb[2], rb[3]
            val = dom + min(1.0, share * T["share"]) * (ta - dom)
            la, lb = ext, inner
        bound[(a, b)] = (val, la * T["trans"] / FRAME_MS / v.rate ** 0.5, lb * T["trans"] / FRAME_MS / v.rate ** 0.5)
    for idx, i in enumerate(order):
        k0, k1 = spans[i]
        n = k1 - k0 + 1
        start_t, end_t = targets[i]
        track = np.linspace(0, 1, n)[:, None] * (end_t - start_t) + start_t if n > 1 else start_t[None, :]
        track = track.copy()
        left = bound.get((order[idx - 1], i)) if idx > 0 else None
        right = bound.get((i, order[idx + 1])) if idx + 1 < len(order) else None
        nl = min(left[2], n * (0.5 if right else 0.9)) if left else 0
        nr = min(right[1], n * (0.5 if left else 0.9)) if right else 0
        for j in range(n):
            if left and j < nl:
                w = j / max(nl, 1)
                track[j] = left[0] + (track[j] - left[0]) * w
            if right and j > n - 1 - nr:
                w = (n - 1 - j) / max(nr, 1)
                track[j] = right[0] + (track[j] - right[0]) * w
        for c, col in enumerate(cols):
            m[k0:k1 + 1, col] = track[:, c]
    # Pauses and edges keep the nearest formants, so nothing glides to zero.
    for col in cols:
        x = m[:, col]
        good = x > 0
        if good.any():
            m[:, col] = np.interp(np.arange(len(x)), np.where(good)[0], x[good])


def _smooth(m: np.ndarray) -> np.ndarray:
    """Coarticulation: formants move smoothly (35 ms), amplitudes quickly (10 ms)."""
    out = m.copy()
    def tri(n):
        k = np.concatenate([np.arange(1, n + 1), np.arange(n - 1, 0, -1)]).astype(float)
        return k / k.sum()
    def conv(col, n):
        k = tri(n)
        pad = np.pad(col, (len(k) // 2, len(k) // 2), mode="edge")
        return np.convolve(pad, k, mode="valid")
    for name in ("F1", "F2", "F3", "B1", "B2", "B3", "FNZ"):
        j = IDX[name]
        # Hold formants through silences so they do not glide to zero.
        out[:, j] = conv(m[:, j], 2)
    for name in ("AV", "AH", "AF", "A2", "A3", "A4", "A5", "A6", "AB", "AVP"):
        j = IDX[name]
        if T["amp_smooth"] >= 2:
            # Smooth loudness, not decibels: averaging dB with "off" (0) would bury short bursts.
            lin = np.where(m[:, j] > 0, 10.0 ** ((m[:, j] - 60.0) / 20.0), 0.0)
            lin = conv(lin, int(T["amp_smooth"]))
            out[:, j] = np.where(lin > 1e-4, 60.0 + 20.0 * np.log10(np.maximum(lin, 1e-12)), 0.0)
    return out


def _pitch(m: np.ndarray, marks: List[int], segs: List[Seg], v: Voice) -> None:
    """Declining baseline per phrase, a rise-fall hat on stressed vowels, final fall or question rise."""
    n = len(m)
    f0 = np.zeros(n)
    start = 0
    phrase_bounds = []
    for k in range(n):
        if marks[k] == -2 or k == n - 1:
            phrase_bounds.append((start, k))
            start = k + 1
    for a, b in phrase_bounds:
        if b <= a:
            continue
        last_seg = next((marks[k] for k in range(b, a - 1, -1) if marks[k] >= 0), None)
        ending = getattr(segs[last_seg], "ending", ".") if last_seg is not None else "."
        top, bottom = v.pitch, v.pitch * (0.78 if ending != "," else 0.9)
        line = np.linspace(top, bottom, b - a + 1)
        f0[a:b + 1] = line
        # Accents on primary-stressed vowels.
        stressed = [k for k in range(a, b + 1) if marks[k] >= 0 and segs[marks[k]].phone.kind in SYLLABIC
                    and getattr(segs[marks[k]], "accent", 0) > 0]
        groups = []
        for k in stressed:
            if groups and k == groups[-1][-1] + 1 and marks[k] == marks[groups[-1][-1]]:
                groups[-1].append(k)
            else:
                groups.append([k])
        for gi, g in enumerate(groups):
            nuclear = getattr(segs[marks[g[0]]], "accent", 1) == 2
            amp = (22 if nuclear else (16 if gi == 0 else 10)) * v.pitch_range
            mid = g[0] + len(g) // 3
            for k in range(max(a, g[0] - 6), min(b, g[-1] + 8) + 1):
                d = (k - mid) / max(3, len(g))
                f0[k] += amp * np.exp(-d * d * 1.5)
        if ending == "?" and groups:
            g = groups[-1]
            for k in range(g[0], b + 1):
                f0[k] += (k - g[0]) / max(1, b - g[0]) * 45 * v.pitch_range
        elif ending in ".!":
            tail = max(a, b - 20)
            for k in range(tail, b + 1):
                f0[k] -= (k - tail) / 20.0 * 14 * v.pitch_range
    # Microprosody: pitch starts a little higher after a voiceless consonant and a little lower after a voiced
    # one, then settles over about 60 ms, as in human speech.
    for k in range(1, n):
        if marks[k] >= 0 and marks[k] != marks[k - 1] and segs[marks[k]].phone.kind in SYLLABIC:
            prev = next((segs[marks[j]] for j in range(k - 1, max(0, k - 30), -1) if marks[j] >= 0), None)
            if prev is not None and prev.phone.kind in (STOP, FRIC, AFFRIC, ASPIR):
                bump = 10.0 if not prev.phone.voiced else -6.0
                for j in range(12):
                    if k + j < n:
                        f0[k + j] += bump * (1 - j / 12) * v.pitch_range
    voiced = (m[:, IDX["AV"]] > 0)
    f0 = np.convolve(np.pad(f0, 4, mode="edge"), np.ones(9) / 9, mode="valid")
    m[:, IDX["F0"]] = np.where(voiced | (m[:, IDX["AH"]] > 0), f0, 0.0)
    m[:, IDX["F0"]] = np.where(m[:, IDX["AV"]] > 0, f0, 0.0)


_lib = None


def _load():
    global _lib
    if _lib is None:
        here = os.path.dirname(__file__)
        name = "kasasynth.dll" if os.name == "nt" else "libkasasynth.so"
        if not os.path.exists(os.path.join(here, name)):
            from . import build  # noqa: F401  (compiles on first use)
        _lib = ctypes.CDLL(os.path.join(here, name))
        _lib.kasa_render.argtypes = [ctypes.POINTER(ctypes.c_double), ctypes.c_int, ctypes.c_int, ctypes.c_int,
                                     ctypes.c_double, ctypes.c_double, ctypes.c_double, ctypes.c_double,
                                     ctypes.POINTER(ctypes.c_int16)]
        _lib.kasa_render.restype = ctypes.c_int
    return _lib


def synthesize(text: str, voice: Optional[Voice] = None) -> np.ndarray:
    v = voice or Voice()
    segs = _segments(text, v.accent)
    if not segs:
        return np.zeros(0, dtype=np.int16)
    _durations(segs, v.rate)
    m, marks = _tracks(segs, v)
    m = _smooth(m)
    _pitch(m, marks, segs, v)
    m = np.ascontiguousarray(m, dtype=np.float64)
    frame_len = int(v.sample_rate * FRAME_MS / 1000)
    out = np.zeros(len(m) * frame_len, dtype=np.int16)
    lib = _load()
    n = lib.kasa_render(m.ctypes.data_as(ctypes.POINTER(ctypes.c_double)), len(m), frame_len, v.sample_rate,
                        v.gain * T["gain"], T["bright"], v.jitter, v.shimmer, out.ctypes.data_as(ctypes.POINTER(ctypes.c_int16)))
    return out[:n]


def save_wav(path: str, pcm: np.ndarray, sample_rate: int = 22050) -> None:
    with wave.open(path, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(sample_rate)
        w.writeframes(pcm.tobytes())
