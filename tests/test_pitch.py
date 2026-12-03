import os, sys, math
import numpy as np
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from pitch import *
rng = np.random.default_rng(1)
worst = 0; bad = 0
for tn, ms in TUNINGS.items():
    for m in ms:
        for off in (-45, -7, -2, 0, 3, 20, 45):
            for weak in (1.0, 0.15):                # 0.15: weak fundamental, like a low E through a microphone
                f = midi_freq(m) * 2 ** (off / 1200)
                t = np.arange(WINDOW) / RATE
                x = sum((weak if k == 1 else 1 / k) * np.sin(2 * np.pi * f * k * t + k) for k in range(1, 9))
                x = .05 * x + .002 * rng.standard_normal(WINDOW)
                g = detect(x)[0]
                e = abs(1200 * math.log2(g / f)) if g else 9999
                worst = max(worst, e) if e < 100 else worst
                bad += e >= 100
                if e >= 100: print("MISS", tn, m, off, weak, g, f)
noise = sum(detect(.05 * rng.standard_normal(WINDOW))[0] is not None for _ in range(300))
print("worst error (cents):", round(worst, 2), "| wrong octaves:", bad, "| noise read as a note:", noise, "/300")
assert bad == 0 and worst < 2 and noise == 0

# a decaying low E whose fundamental fades keeps its octave; a new, louder E an octave up is followed
def tone(f, n, weak, amp):
    t = np.arange(n) / RATE
    return amp * (weak * np.sin(2 * np.pi * f * t) + np.sin(4 * np.pi * f * t) + .5 * np.sin(8 * np.pi * f * t))
tr, out = Tracker(), []
sig = np.concatenate([tone(82.41, RATE, 1, .1), tone(82.41, RATE, .01, .03), tone(164.81, RATE, 1, .2)])
for i in range(0, len(sig) - WINDOW, HOP):
    f, _, db = detect(sig[i:i + WINDOW])
    out.append(tr.push(f, db))
mid = [x for x in out[36:56] if x]
assert mid and all(abs(x - 82.41) < 1 for x in mid), mid
assert abs(out[-1] - 164.81) < 1, out[-1]
for tn, ms in TUNINGS.items():
    for k in range(-12, 13):
        tun = transpose(ms, k)
        for i, m in enumerate(tun):
            for off in (-100, -30, 0, 30):
                f = midi_freq(m) * 2 ** (off / 1200)
                t = np.arange(WINDOW) / RATE
                x = .05 * sum((.3 if h == 1 else 1 / h) * np.sin(2 * np.pi * f * h * t + h) for h in range(1, 9))
                g = detect(x + .002 * rng.standard_normal(WINDOW), lowest(tun))[0]
                e = abs(1200 * math.log2(g / f)) if g else 9999
                assert e < 2, (tn, k, m, off, g, f)
                if abs(off) <= 30: assert tun[nearest_string(g, tun)] == m, (tn, k, m, off)
assert lowest(TUNINGS["Standard"]) == FMIN
noise = sum(detect(.05 * rng.standard_normal(WINDOW), 35)[0] is not None for _ in range(300))
assert noise == 0, noise
print("transpose: all tunings from -12 to +12 read, no note in noise")
print("decay: octave kept, new attack followed")
