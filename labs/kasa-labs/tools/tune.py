"""Coordinate search on engine.T (and phoneme values via hooks), objective = recognizer log probability."""
import sys as _s, os as _o; _s.path.insert(0, _o.path.join(_o.path.dirname(_o.path.abspath(__file__)), ".."))
import json, sys, time, os
from kasa_labs import engine
from score import score

STEPS = {"av_unstressed": 3, "av_liquid": 3, "av_nasal": 3, "ah_h": 4, "av_vfric": 4, "closure_max": 15,
         "av_bar": 4, "burst_db": 4, "burst_ms": 4, "velar_burst": 0.5, "ah_asp": 4, "asp_ms": 15, "share": 0.25,
         "trans": 0.25, "amp_smooth": 1, "fric_db": 3, "dur": 0.1}
STATE = os.path.join(os.path.dirname(__file__), "tune_state.json")
budget = float(sys.argv[1]) if len(sys.argv) > 1 else 540
t0 = time.time()
st = json.load(open(STATE)) if os.path.exists(STATE) else {"T": dict(engine.T), "best": None, "i": 0, "scale": 1.0}
engine.T.update(st["T"])
if st["best"] is None:
    st["best"] = score()[0]; print("start", st["best"])
keys = list(STEPS)
while time.time() - t0 < budget:
    k = keys[st["i"] % len(keys)]
    improved = False
    for sign in (1, -1):
        old = engine.T[k]
        engine.T[k] = old + sign * STEPS[k] * st["scale"]
        if k == "amp_smooth": engine.T[k] = max(1, round(engine.T[k]))
        if engine.T[k] <= 0 and k not in ("burst_db", "fric_db"): engine.T[k] = old; continue
        val = score()[0]
        if val > st["best"] + 0.003:
            st["best"] = val; improved = True
            print(f"{k} {old} -> {engine.T[k]}: {val:.4f}", flush=True)
            break
        engine.T[k] = old
    st["i"] += 1
    if st["i"] % len(keys) == 0:
        print("round done, best", round(st["best"], 4), flush=True)
    st["T"] = dict(engine.T)
    json.dump(st, open(STATE, "w"), indent=1)
print("best", st["best"], json.dumps(engine.T))
