"""Smooth intelligibility score: the recognizer's probability of the right words, given the audio (teacher forced).
Higher is better. Also returns word error rate."""
import numpy as np
from faster_whisper import WhisperModel
from faster_whisper.tokenizer import Tokenizer
import ctranslate2
from kasa_labs.engine import synthesize
import sys, os; sys.path.insert(0, os.path.dirname(__file__)); from evaluate import SENTENCES, wer

_m = None
def model():
    global _m
    if _m is None:
        _m = WhisperModel("base.en", device="cpu", compute_type="int8", cpu_threads=2)
    return _m

def to16(pcm):
    a = pcm.astype(np.float32) / 32768.0
    idx = np.arange(0, len(a), 22050 / 16000)
    return np.interp(idx, np.arange(len(a)), a).astype(np.float32)

def score(voice=None, sentences=SENTENCES, transcribe=False):
    wm = model()
    tok = Tokenizer(wm.hf_tokenizer, False, task="transcribe", language="en")
    feats, texts = [], []
    for s in sentences:
        f = wm.feature_extractor(to16(synthesize(s, voice)))
        feats.append(f); texts.append(s)
    total = 0.0; nt = 0; errs = 0; nw = 0
    for f, s in zip(feats, texts):
        n = f.shape[-1]
        pad = np.zeros((f.shape[0], 3000), np.float32); pad[:, :min(n, 3000)] = f[:, :3000]
        sv = ctranslate2.StorageView.from_array(pad[None])
        ids = tok.encode(" " + s)
        res = wm.model.align(sv, tok.sot_sequence, [ids], [min(n, 3000) // 2])[0]
        p = np.clip(np.array(res.text_token_probs), 1e-6, 1)
        total += np.log(p).sum(); nt += len(p)
        if transcribe:
            segs, _ = wm.transcribe(to16(synthesize(s, voice)), language="en", beam_size=5, without_timestamps=True)
            e, k = wer(s, " ".join(x.text for x in segs)); errs += e; nw += k
    return total / nt, (errs / nw if transcribe else None)

if __name__ == "__main__":
    import time; t = time.time(); print(score(transcribe=True), time.time() - t)
