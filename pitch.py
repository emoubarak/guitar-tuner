"""Pitch detection (McLeod method, NSDF) and notes. No UI, testable on its own."""
import math
from collections import deque
import numpy as np

RATE = 48000
WINDOW = 6144          # 128 ms: 10 periods of the low E (82 Hz)
HOP = 1536             # 32 ms
FMIN, FMAX = 65.0, 1100.0
CLARITY = 0.90         # minimum periodicity; room noise sits well below
MIN_DB = -62.0         # nothing is shown below this level
NOTES = ["C", "C♯", "D", "E♭", "E", "F", "F♯", "G", "A♭", "A", "B♭", "B"]
TUNINGS = {            # MIDI notes, from the lowest string to the highest
    "Standard": [40, 45, 50, 55, 59, 64],
    "Drop D": [38, 45, 50, 55, 59, 64],
    "Half step down": [39, 44, 49, 54, 58, 63],
    "Whole step down": [38, 43, 48, 53, 57, 62],
    "DADGAD": [38, 45, 50, 55, 57, 62],
    "Open G": [38, 43, 50, 55, 59, 62],
    "Open D": [38, 45, 50, 54, 57, 62],
}

_t = np.arange(-64, 65)
_FIR = np.sinc(2 * 1600 / RATE * _t) * np.hamming(129)
_FIR /= _FIR.sum()


def midi_freq(m, a4=440.0):
    return a4 * 2 ** ((m - 69) / 12)


def freq_midi(f, a4=440.0):
    return 69 + 12 * math.log2(f / a4)


def name(m):
    return NOTES[m % 12]


def lowest(tuning, a4=440.0):
    """Lowest frequency to look for: FMIN, or lower for a tuning that goes down to it."""
    return min(FMIN, midi_freq(min(tuning) - 2.5, a4))


def detect(x, fmin=FMIN):
    """Return (frequency or None, periodicity, level in dBFS)."""
    x = np.nan_to_num(np.asarray(x, dtype=np.float64), posinf=0, neginf=0)
    x = x - x.mean()
    db = 10 * math.log10(float((x * x).mean()) + 1e-15)
    if db < MIN_DB:
        return None, 0.0, db
    x = np.convolve(x, _FIR, "valid")
    n = len(x)
    X = np.fft.rfft(x, 2 * n)
    r = np.fft.irfft(np.abs(X) ** 2)[:n]
    c = np.concatenate(([0.0], np.cumsum(x * x)))
    lag = np.arange(n)
    m = c[n - lag] + c[n] - c[lag]
    d = 2 * r / np.maximum(m, 1e-12)
    lo, hi = int(RATE / FMAX), int(RATE / fmin)
    neg = np.flatnonzero(d[:hi] < 0)
    if not len(neg):
        return None, 0.0, db
    start = max(lo, int(neg[0]))
    s = d[start:hi + 1]
    p = np.flatnonzero((s[1:-1] > s[:-2]) & (s[1:-1] >= s[2:]) & (s[1:-1] > 0)) + 1 + start
    if not len(p):
        return None, 0.0, db
    best = d[p].max()
    if best < CLARITY:
        return None, float(best), db
    k = int(p[np.flatnonzero(d[p] >= 0.975 * best)[0]])
    a, b, e = d[k - 1], d[k], d[k + 1]
    den = a - 2 * b + e
    tau = k + (0.5 * (a - e) / den if den else 0)
    return RATE / tau, float(b), db


class Tracker:
    """Smooth the readings: a note comes out only when three readings out of five agree."""
    def __init__(self):
        self.h, self.db = deque(maxlen=5), deque(maxlen=6)
        self.ref = None                 # note currently ringing
        self.quiet = 0

    def push(self, f, db=0.0):
        # A low string loses its fundamental as it decays and the reading jumps an octave up: without a new
        # attack (rising level), it is still the same string.
        attack = bool(self.db) and db > min(self.db) + 3
        self.db.append(db)
        if f is None:
            self.quiet += 1
            if self.quiet > 10:
                self.ref = None
        else:
            self.quiet = 0
            if self.ref and not attack and abs(1200 * math.log2(f / self.ref / 2)) < 40:
                f /= 2
        self.h.append(f)
        v = [x for x in self.h if x]
        if len(v) < 3 or f is None:
            return None
        med = float(np.median(v))
        near = [x for x in v if abs(1200 * math.log2(x / med)) < 40]
        if len(near) < 3:
            return None
        self.ref = float(np.mean(near))
        return self.ref


def transpose(tuning, semitones):
    return [m + semitones for m in tuning]


def nearest_string(f, tuning, a4=440.0):
    m = freq_midi(f, a4)
    return min(range(len(tuning)), key=lambda i: abs(m - tuning[i]))
