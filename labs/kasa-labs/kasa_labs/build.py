"""Builds the synthesizer library: python -m kasa_labs.build (Linux: gcc; Windows: MinGW gcc or MSVC cl)."""
import os, subprocess, sys
here = os.path.dirname(os.path.abspath(__file__))
src = os.path.join(here, "synth.c")
if sys.platform == "win32":
    out = os.path.join(here, "kasasynth.dll")
    cmd = ["gcc", "-O3", "-shared", src, "-o", out, "-lm"]
else:
    out = os.path.join(here, "libkasasynth.so")
    cmd = ["gcc", "-O3", "-shared", "-fPIC", src, "-o", out, "-lm"]
subprocess.check_call(cmd)
print(out)
