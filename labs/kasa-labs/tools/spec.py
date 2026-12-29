import sys, numpy as np, matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt
from scipy.signal import spectrogram
from kasa_labs.engine import synthesize
pcm = synthesize(sys.argv[1]).astype(float)
f, t, S = spectrogram(pcm, 22050, nperseg=256, noverlap=200)
plt.figure(figsize=(14, 5)); plt.pcolormesh(t, f, 10*np.log10(S+1e-3), shading="auto", cmap="gray_r", vmin=10)
plt.ylim(0, 8000); plt.title(sys.argv[1]); plt.tight_layout(); plt.savefig(sys.argv[2], dpi=70)
