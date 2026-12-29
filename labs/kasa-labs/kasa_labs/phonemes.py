"""Phoneme targets for American English (ARPAbet symbols, as in the CMU Pronouncing Dictionary).

Values follow the classic formant-synthesis literature (Peterson and Barney 1952; Klatt 1980; Allen, Hunnicutt and
Klatt 1987) and are tuned by ear and by recognizer tests. F = formant frequency (Hz), B = bandwidth (Hz),
amplitudes in dB where 60 is full. Durations in ms: inherent and minimum (Klatt's duration model).
"""
from dataclasses import dataclass, field
from typing import Dict, Optional, Tuple

VOWEL, DIPH, GLIDE, LIQUID, NASAL, FRIC, STOP, AFFRIC, ASPIR = range(9)


@dataclass
class Phone:
    kind: int
    voiced: bool
    f: Tuple[int, int, int]                      # F1, F2, F3 targets (loci for consonants)
    b: Tuple[int, int, int] = (60, 90, 150)
    dur: int = 100
    dmin: int = 50
    f_end: Optional[Tuple[int, int, int]] = None  # diphthong end
    fric: Dict[str, float] = field(default_factory=dict)   # AF and parallel amplitudes for frication
    burst: Dict[str, float] = field(default_factory=dict)  # stop release
    fnz: int = 0                                  # nasal zero, 0 = not nasal


V = lambda f, b, dur, dmin, end=None: Phone(DIPH if end else VOWEL, True, f, b, dur, dmin, end)

PHONES: Dict[str, Phone] = {
    # Vowels
    "IY": V((300, 2300, 3000), (45, 140, 300), 155, 55),
    "IH": V((420, 1950, 2600), (50, 100, 140), 135, 40),
    "EH": V((560, 1780, 2500), (60, 90, 200), 140, 70),
    "AE": V((660, 1700, 2450), (70, 130, 300), 210, 80),
    "AA": V((730, 1100, 2450), (110, 70, 160), 220, 100),
    "AO": V((590, 900, 2400), (90, 80, 80), 220, 100),
    "UH": V((450, 1100, 2300), (80, 100, 80), 150, 60),
    "UW": V((330, 1100, 2250), (65, 110, 140), 190, 70),
    "AH": V((620, 1200, 2500), (80, 60, 140), 130, 50),
    "AX": V((520, 1350, 2450), (80, 80, 140), 90, 40),
    "ER": V((470, 1270, 1600), (100, 60, 110), 180, 80),
    "EY": V((520, 1900, 2550), (60, 90, 200), 180, 70, (330, 2250, 2900)),
    "AY": V((700, 1200, 2500), (100, 70, 150), 230, 100, (420, 2000, 2600)),
    "AW": V((700, 1250, 2500), (100, 70, 150), 230, 100, (450, 950, 2350)),
    "OW": V((560, 1000, 2350), (80, 80, 100), 200, 80, (400, 850, 2300)),
    "OY": V((570, 900, 2400), (80, 80, 100), 260, 110, (380, 1900, 2500)),
    # British English (RP / modern southern standard) vowels
    "OH": V((600, 950, 2500), (90, 90, 120), 130, 60),                       # LOT: hot, box
    "AOB": V((450, 780, 2600), (80, 80, 120), 220, 100),                     # THOUGHT, NORTH: law, more
    "AAB": V((680, 1100, 2550), (110, 80, 160), 240, 110),                   # BATH, START: car, after
    "ERB": V((520, 1400, 2500), (90, 80, 140), 200, 90),                     # NURSE: bird, first
    "OWB": V((520, 1250, 2450), (80, 80, 120), 200, 80, (420, 1050, 2350)),  # GOAT: go, home (schwa-start)
    "IAB": V((330, 2150, 2850), (60, 120, 220), 220, 100, (520, 1450, 2500)),  # NEAR: here, ear
    "EAB": V((560, 1800, 2550), (60, 100, 200), 230, 100),                   # SQUARE: there, air (long monophthong)
    "UAB": V((400, 900, 2400), (70, 90, 120), 220, 100, (520, 1300, 2450)),  # CURE: tour
    "AHB": V((680, 1300, 2550), (90, 80, 140), 130, 50),                     # STRUT: cup, love
    "UWB": V((320, 1450, 2300), (60, 110, 140), 190, 70),                    # GOOSE, fronted: food, you
    # Glides and liquids
    "W": Phone(GLIDE, True, (300, 650, 2200), (50, 80, 60), 80, 60),
    "Y": Phone(GLIDE, True, (260, 2100, 3000), (40, 250, 500), 80, 60),
    "R": Phone(LIQUID, True, (330, 1100, 1450), (70, 100, 120), 80, 60),
    "L": Phone(LIQUID, True, (340, 1000, 2800), (60, 100, 280), 80, 60),
    # Nasals
    "M": Phone(NASAL, True, (300, 1100, 2150), (40, 200, 200), 70, 50, fnz=450),
    "N": Phone(NASAL, True, (300, 1600, 2600), (40, 300, 300), 60, 40, fnz=450),
    "NG": Phone(NASAL, True, (300, 2000, 2400), (40, 300, 300), 95, 60, fnz=450),
    # Fricatives
    "F": Phone(FRIC, False, (340, 1100, 2100), (200, 120, 150), 100, 80, fric={"AF": 58, "AB": 57}),
    "V": Phone(FRIC, True, (280, 1100, 2100), (60, 120, 150), 60, 40, fric={"AF": 50, "AB": 50}),
    "TH": Phone(FRIC, False, (320, 1400, 2600), (200, 90, 200), 90, 60, fric={"AF": 56, "A5": 34, "AB": 50}),
    "DH": Phone(FRIC, True, (280, 1500, 2600), (60, 90, 200), 50, 30, fric={"AF": 48, "A5": 30, "AB": 40}),
    "S": Phone(FRIC, False, (320, 1600, 2600), (200, 100, 200), 105, 60, fric={"AF": 60, "A5": 44, "A6": 56}),
    "Z": Phone(FRIC, True, (280, 1600, 2600), (60, 100, 200), 75, 40, fric={"AF": 52, "A5": 40, "A6": 50}),
    "SH": Phone(FRIC, False, (300, 1850, 2700), (200, 100, 300), 105, 80,
                fric={"AF": 60, "A3": 54, "A4": 50, "A5": 48, "A6": 44}),
    "ZH": Phone(FRIC, True, (280, 1850, 2700), (60, 100, 300), 70, 40,
                fric={"AF": 52, "A3": 48, "A4": 44, "A5": 42, "A6": 38}),
    "HH": Phone(ASPIR, False, (0, 0, 0), (300, 160, 300), 70, 30),
    # Stops: closure, then burst; voiceless ones are aspirated before a vowel
    "P": Phone(STOP, False, (250, 900, 2200), (200, 120, 150), 90, 50, burst={"AF": 62, "AB": 60}),
    "B": Phone(STOP, True, (250, 900, 2200), (60, 120, 150), 80, 50, burst={"AF": 54, "AB": 54}),
    "T": Phone(STOP, False, (300, 1750, 2650), (200, 100, 200), 85, 50, burst={"AF": 60, "A4": 44, "A5": 52, "A6": 56}),
    "D": Phone(STOP, True, (300, 1750, 2650), (60, 100, 200), 75, 40, burst={"AF": 52, "A4": 40, "A5": 46, "A6": 50}),
    "K": Phone(STOP, False, (300, 1900, 2300), (200, 140, 200), 85, 60, burst={"AF": 60, "A2": 52, "A3": 56, "A4": 44}),
    "G": Phone(STOP, True, (300, 1900, 2300), (60, 140, 200), 80, 60, burst={"AF": 52, "A2": 46, "A3": 50, "A4": 40}),
    "CH": Phone(AFFRIC, False, (300, 1850, 2700), (200, 100, 300), 70, 50,
                fric={"AF": 60, "A3": 54, "A4": 50, "A5": 48, "A6": 44}),
    "JH": Phone(AFFRIC, True, (280, 1850, 2700), (60, 100, 300), 70, 50,
                fric={"AF": 52, "A3": 48, "A4": 44, "A5": 42, "A6": 38}),
}

SYLLABIC = {VOWEL, DIPH}
