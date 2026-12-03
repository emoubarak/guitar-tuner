// node web/pitch.test.mjs : same checks as tests/test_pitch.py, on the JavaScript port.
import assert from "node:assert/strict";
import {detect, Tracker, TUNINGS, midiFreq, WINDOW_S, HOP_S} from "./pitch.js";
let seed = 1;
const rnd = () => { seed = (seed * 16807) % 2147483647; return seed / 2147483647 - 0.5; };
for (const RATE of [48000, 44100]) {
  const W = Math.round(WINDOW_S * RATE);
  let worst = 0, bad = 0;
  for (const [tn, ms] of Object.entries(TUNINGS)) for (const m of ms) for (const off of [-45, -7, -2, 0, 3, 20, 45]) for (const weak of [1, 0.15]) {
    const f = midiFreq(m) * 2 ** (off / 1200), x = new Float32Array(W);
    for (let i = 0; i < W; i++) {
      let s = 0;
      for (let k = 1; k <= 8; k++) s += (k === 1 ? weak : 1 / k) * Math.sin(2 * Math.PI * f * k * i / RATE + k);
      x[i] = 0.05 * s + 0.002 * rnd() * 3.46;
    }
    const g = detect(x, RATE).f, e = g ? Math.abs(1200 * Math.log2(g / f)) : 9999;
    if (e < 100) worst = Math.max(worst, e); else { bad++; console.log("MISS", RATE, tn, m, off, weak, g, f); }
  }
  let noise = 0;
  for (let t = 0; t < 100; t++) { const x = new Float32Array(W).map(() => 0.05 * rnd() * 3.46); if (detect(x, RATE).f != null) noise++; }
  console.log(RATE, "worst error (cents):", worst.toFixed(2), "| wrong octaves:", bad, "| noise read as a note:", noise, "/100");
  assert.ok(bad === 0 && worst < 2 && noise === 0);
}
// a decaying low E keeps its octave; a new, louder E an octave up is followed
const RATE = 48000, W = Math.round(WINDOW_S * RATE), H = Math.round(HOP_S * RATE);
const tone = (f, n, weak, amp) => Float32Array.from({length: n}, (_, i) => amp * (weak * Math.sin(2 * Math.PI * f * i / RATE) + Math.sin(4 * Math.PI * f * i / RATE) + 0.5 * Math.sin(8 * Math.PI * f * i / RATE)));
const sig = Float32Array.from([...tone(82.41, RATE, 1, 0.1), ...tone(82.41, RATE, 0.01, 0.03), ...tone(164.81, RATE, 1, 0.2)]);
const tr = new Tracker(), out = [];
for (let i = 0; i + W < sig.length; i += H) { const r = detect(sig.subarray(i, i + W), RATE); out.push(tr.push(r.f, r.db)); }
const mid = out.slice(36, 56).filter((x) => x);
assert.ok(mid.length && mid.every((x) => Math.abs(x - 82.41) < 1), "decay keeps the low E: " + mid);
assert.ok(Math.abs(out.at(-1) - 164.81) < 1, "new attack is followed: " + out.at(-1));
console.log("tracker ok");
