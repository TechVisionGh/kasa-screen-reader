"""python -m kasa_labs "Text to say" -o speech.wav [--rate 1.5] [--pitch 118]"""
import argparse
from .engine import Voice, save_wav, synthesize

ap = argparse.ArgumentParser(prog="kasa_labs")
ap.add_argument("text")
ap.add_argument("-o", "--out", default="kasa_labs.wav")
ap.add_argument("--rate", type=float, default=1.0)
ap.add_argument("--pitch", type=float, default=118.0)
ap.add_argument("--accent", choices=("us", "uk"), default="us")
a = ap.parse_args()
v = Voice(rate=a.rate, pitch=a.pitch, accent=a.accent)
save_wav(a.out, synthesize(a.text, v), v.sample_rate)
print(a.out)
