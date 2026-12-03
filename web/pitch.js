// Pitch detection (McLeod method, NSDF) and notes: port of ../pitch.py, no UI, runs in the browser and in Node.
export const WINDOW_S = 0.128, HOP_S = 0.032;   // 10 periods of the low E (82 Hz) per window
export const FMIN = 65, FMAX = 1100;
export const CLARITY = 0.90;                    // minimum periodicity; room noise sits well below
export const MIN_DB = -62;                      // nothing is shown below this level
export const NOTES = ["C", "C♯", "D", "E♭", "E", "F", "F♯", "G", "A♭", "A", "B♭", "B"];
export const TUNINGS = {                        // MIDI notes, lowest string first
  "Standard": [40, 45, 50, 55, 59, 64],
  "Drop D": [38, 45, 50, 55, 59, 64],
  "Half step down": [39, 44, 49, 54, 58, 63],
  "Whole step down": [38, 43, 48, 53, 57, 62],
  "DADGAD": [38, 45, 50, 55, 57, 62],
  "Open G": [38, 43, 50, 55, 59, 62],
  "Open D": [38, 45, 50, 54, 57, 62],
};
export const midiFreq = (m, a4 = 440) => a4 * 2 ** ((m - 69) / 12);
export const freqMidi = (f, a4 = 440) => 69 + 12 * Math.log2(f / a4);
export const name = (m) => NOTES[((m % 12) + 12) % 12];
export const lowest = (tuning, a4 = 440) => Math.min(FMIN, midiFreq(Math.min(...tuning) - 2.5, a4));
export const transpose = (tuning, n) => tuning.map((m) => m + n);
export const nearestString = (f, tuning, a4 = 440) => {
  const m = freqMidi(f, a4);
  let best = 0;
  tuning.forEach((t, i) => { if (Math.abs(m - t) < Math.abs(m - tuning[best])) best = i; });
  return best;
};

const firCache = new Map();
function fir(rate) {                            // low-pass at 1600 Hz, 129 taps, Hamming
  if (!firCache.has(rate)) {
    const h = new Float64Array(129);
    let s = 0;
    for (let i = 0; i < 129; i++) {
      const t = i - 64, a = Math.PI * 2 * 1600 / rate * t;
      h[i] = (t === 0 ? 1 : Math.sin(a) / a) * (0.54 - 0.46 * Math.cos(2 * Math.PI * i / 128));
      s += h[i];
    }
    for (let i = 0; i < 129; i++) h[i] /= s;
    firCache.set(rate, h);
  }
  return firCache.get(rate);
}

// Returns {f: frequency or null, clarity, db}. x: Float32Array of one window.
export function detect(x, rate, fmin = FMIN) {
  const N = x.length;
  let mean = 0;
  for (let i = 0; i < N; i++) mean += x[i];
  mean /= N;
  let pw = 0;
  const y = new Float64Array(N);
  for (let i = 0; i < N; i++) { const v = Number.isFinite(x[i]) ? x[i] - mean : 0; y[i] = v; pw += v * v; }
  const db = 10 * Math.log10(pw / N + 1e-15);
  if (db < MIN_DB) return {f: null, clarity: 0, db};
  const h = fir(rate), n = N - 128, z = new Float64Array(n);
  for (let i = 0; i < n; i++) { let s = 0; for (let k = 0; k < 129; k++) s += y[i + k] * h[128 - k]; z[i] = s; }
  const lo = Math.floor(rate / FMAX), hi = Math.min(n - 2, Math.floor(rate / fmin));
  const c = new Float64Array(n + 1);
  for (let i = 0; i < n; i++) c[i + 1] = c[i] + z[i] * z[i];
  const d = new Float64Array(hi + 2);
  for (let lag = 0; lag <= hi + 1; lag++) {
    let r = 0;
    for (let i = 0; i + lag < n; i++) r += z[i] * z[i + lag];
    d[lag] = 2 * r / Math.max(c[n - lag] + c[n] - c[lag], 1e-12);
  }
  let first = -1;
  for (let i = 0; i < hi; i++) if (d[i] < 0) { first = i; break; }
  if (first < 0) return {f: null, clarity: 0, db};
  const start = Math.max(lo, first), peaks = [];
  let best = 0;
  for (let i = start + 1; i < hi; i++) {
    if (d[i] > d[i - 1] && d[i] >= d[i + 1] && d[i] > 0) { peaks.push(i); best = Math.max(best, d[i]); }
  }
  if (!peaks.length) return {f: null, clarity: 0, db};
  if (best < CLARITY) return {f: null, clarity: best, db};
  const k = peaks.find((p) => d[p] >= 0.975 * best);
  const a = d[k - 1], b = d[k], e = d[k + 1], den = a - 2 * b + e;
  const tau = k + (den ? 0.5 * (a - e) / den : 0);
  return {f: rate / tau, clarity: b, db};
}

const median = (v) => { const s = [...v].sort((p, q) => p - q), m = s.length >> 1; return s.length % 2 ? s[m] : (s[m - 1] + s[m]) / 2; };
const cents = (r) => 1200 * Math.log2(r);

// Smooths the readings: a note comes out only when three readings out of five agree.
export class Tracker {
  constructor() { this.h = []; this.db = []; this.ref = null; this.quiet = 0; }
  push(f, db = 0) {
    // A low string loses its fundamental as it decays and the reading jumps an octave up: without a new
    // attack (rising level), it is still the same string.
    const attack = this.db.length > 0 && db > Math.min(...this.db) + 3;
    this.db.push(db); if (this.db.length > 6) this.db.shift();
    if (f == null) {
      if (++this.quiet > 10) this.ref = null;
    } else {
      this.quiet = 0;
      if (this.ref && !attack && Math.abs(cents(f / this.ref / 2)) < 40) f /= 2;
    }
    this.h.push(f); if (this.h.length > 5) this.h.shift();
    const v = this.h.filter((x) => x);
    if (v.length < 3 || f == null) return null;
    const med = median(v), near = v.filter((x) => Math.abs(cents(x / med)) < 40);
    if (near.length < 3) return null;
    this.ref = near.reduce((p, q) => p + q, 0) / near.length;
    return this.ref;
  }
}
