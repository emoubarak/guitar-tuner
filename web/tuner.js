import {TUNINGS, WINDOW_S, HOP_S, detect, Tracker, freqMidi, midiFreq, lowest, name, nearestString, transpose} from "./pitch.js";
const $ = (id) => document.getElementById(id);
// Framed by a page of the same origin (a hub of apps): it may impose a theme, never saved here.
if (window.top !== window) {
  document.documentElement.classList.add("in-hub");
  addEventListener("message", (e) => {
    if (e.origin !== location.origin || e.data?.hub !== "theme") return;
    if (e.data.theme === "light" || e.data.theme === "dark") document.documentElement.dataset.theme = e.data.theme;
    else delete document.documentElement.dataset.theme;
  });
  parent.postMessage({hub: "ready"}, location.origin);
}
const SHIFT = 12, OK = 3, KEY = "guitar-tuner";      // transpose range (semitones), in-tune margin (cents)
const clamp = (v, a, b) => Math.min(b, Math.max(a, v));
let conf = {};
try { conf = JSON.parse(localStorage.getItem(KEY)) || {}; } catch {}
if (!Object.hasOwn(TUNINGS, conf.tuning)) conf.tuning = "Standard";
conf.a4 = clamp(Math.round(Number(conf.a4)) || 440, 430, 450);
conf.transpose = clamp(Math.round(Number(conf.transpose)) || 0, -SHIFT, SHIFT);
const save = () => { try { localStorage.setItem(KEY, JSON.stringify(conf)); } catch {} };
let freq = null, cents = 0, target = null, locked = null, last = 0, okSince = null, needle = 0;
const done = new Set();
const strings = () => transpose(TUNINGS[conf.tuning], conf.transpose);

function colour(ok) {
  for (const id of ["note", "advice"]) $(id).className = ok == null ? "" : ok ? "intune" : "off";
}
function clear() {
  freq = target = okSince = null;
  $("note").textContent = "–"; $("advice").textContent = "Play a string"; $("detail").textContent = " ";
  colour(null); paintStrings();
}
function paintStrings() {
  const act = locked ?? (freq ? target : null);
  [...$("strings").children].forEach((b, i) => {
    b.className = i === act ? "active" : done.has(i) ? "done" : "";
    b.setAttribute("aria-pressed", String(i === locked));
  });
  const t = locked == null ? "Strings are detected automatically. Tap one to lock it."
    : `String ${6 - locked} locked. Tap it again to go back to automatic.`;
  if ($("auto").textContent !== t) $("auto").textContent = t;
}
function rebuild() {
  const n = conf.transpose;
  $("reset").textContent = n ? `${n > 0 ? "+" : "−"}${Math.abs(n)} semitone${Math.abs(n) > 1 ? "s" : ""}` : "0 semitones";
  $("reset").className = n ? "on" : ""; $("reset").disabled = !n;
  $("down").disabled = n <= -SHIFT; $("up").disabled = n >= SHIFT;
  $("strings").replaceChildren(...strings().map((m, i) => {
    const b = document.createElement("button"), s = document.createElement("small");
    b.type = "button"; s.textContent = `string ${6 - i}`; b.append(name(m), s);
    b.onclick = () => { locked = locked === i ? null : i; paintStrings(); };
    return b;
  }));
  done.clear(); clear(); save();
}
function frame(f, db) {
  $("level").style.transform = `scaleX(${clamp((db + 70) / 65, 0, 1)})`;
  const now = performance.now() / 1000;
  if (f == null) { if (freq && now - last > 1.5) clear(); return; }
  const tun = strings(), t = locked ?? nearestString(f, tun, conf.a4), goal = tun[t];
  const c = 100 * (freqMidi(f, conf.a4) - goal), ok = Math.abs(c) <= OK;
  if (t !== target) okSince = null;
  freq = f; cents = c; target = t; last = now;
  $("note").textContent = name(Math.round(freqMidi(f, conf.a4)));
  $("advice").textContent = ok ? "In tune" : c < 0 ? "Too low: tighten the string" : "Too high: loosen the string";
  const sign = (v) => (Number(v) > 0 ? "+" : "") + v;
  const gap = Math.abs(c) >= 100 ? `${sign((c / 100).toFixed(1))} semitones` : `${sign(String(Math.round(c) || 0))} cents`;
  $("detail").textContent = `${f.toFixed(1)} Hz, target ${midiFreq(goal, conf.a4).toFixed(1)} Hz (${name(goal)})   ${gap}`;
  if (ok) { okSince ??= now; if (now - okSince > 0.5) done.add(t); }
  else { okSince = null; if (Math.abs(c) < 100) done.delete(t); }
  colour(ok); paintStrings();
}

function draw() {
  requestAnimationFrame(draw);
  const cv = $("gauge"), w = cv.clientWidth, h = cv.clientHeight, r = devicePixelRatio || 1;
  if (!w) return;
  if (cv.width !== Math.round(w * r)) { cv.width = Math.round(w * r); cv.height = Math.round(h * r); }
  const g = cv.getContext("2d"), css = getComputedStyle(document.documentElement), v = (n) => css.getPropertyValue(n).trim();
  needle += ((freq ? clamp(cents, -50, 50) : 0) - needle) * 0.22;
  const x = (c) => w / 2 + c / 50 * (w / 2 - 24), mid = h / 2 - 12;
  g.setTransform(r, 0, 0, r, 0, 0); g.clearRect(0, 0, w, h); g.lineCap = "round";
  const line = (p, y0, y1, width, col, alpha) => {
    g.globalAlpha = alpha; g.strokeStyle = col; g.lineWidth = width;
    g.beginPath(); g.moveTo(p, y0); g.lineTo(p, y1); g.stroke();
  };
  g.globalAlpha = 0.22; g.fillStyle = v("--ok"); g.fillRect(x(-OK), 8, x(OK) - x(-OK), h - 34);
  for (let c = -50; c <= 50; c += 5) {
    const big = c % 25 === 0, l = big ? 14 : 5;
    line(x(c), mid - l, mid + l, big ? 3 : 2, v("--fg"), big ? 0.75 : 0.3);
  }
  g.globalAlpha = 0.8; g.fillStyle = v("--fg"); g.font = "14px system-ui";
  for (const [c, s, al] of [[-50, "flat", "left"], [0, "in tune", "center"], [50, "sharp", "right"]]) {
    g.textAlign = al; g.fillText(s, c < 0 ? 4 : c ? w - 4 : w / 2, h - 4);
  }
  line(x(needle), 10, h - 32, 7, v(freq ? (Math.abs(cents) <= OK ? "--ok" : "--off") : "--fg"), freq ? 1 : 0.25);
}

// Microphone: gain untouched, no browser processing; released while the page is hidden (other hub app, other tab).
let ctx = null, stream = null, timer = null, gen = 0, shown = false;
function banner(t, button = true) { $("banner").hidden = !t; $("bannerText").textContent = t || ""; $("retry").hidden = !button; }
function stop() {
  gen++; clearInterval(timer); stream?.getTracks().forEach((t) => t.stop()); ctx?.close();
  ctx = stream = null; $("level").style.transform = "scaleX(0)"; clear();
}
async function start() {
  stop();
  const me = gen;
  banner("");
  try {
    if (!navigator.mediaDevices) throw new DOMException("", "SecurityError");
    const off = {echoCancellation: false, noiseSuppression: false, autoGainControl: false, channelCount: 1};
    const get = (extra) => navigator.mediaDevices.getUserMedia({audio: {...off, ...extra}});
    const s = await get(conf.mic ? {deviceId: {exact: conf.mic}} : {}).catch((e) => {
      if (conf.mic && e.name === "OverconstrainedError") return get({});   // the chosen microphone is unplugged
      throw e;
    });
    if (me !== gen) { s.getTracks().forEach((t) => t.stop()); return; }
    stream = s;
    const track = s.getAudioTracks()[0], ac = ctx = new AudioContext();
    const an = ac.createAnalyser(); an.fftSize = 16384;
    ac.createMediaStreamSource(s).connect(an);
    const buf = new Float32Array(an.fftSize), n = Math.round(WINDOW_S * ac.sampleRate), tr = new Tracker();
    const muted = () => banner(track.muted ? "The microphone is muted." : "", false);
    track.onmute = track.onunmute = muted; muted();
    track.onended = () => { if (me === gen) start(); };
    timer = setInterval(() => {
      if (ac.state !== "running") { banner("Click Try again to start listening."); return; }
      an.getFloatTimeDomainData(buf);
      const d = detect(buf.subarray(buf.length - n), ac.sampleRate, lowest(strings(), conf.a4));
      frame(tr.push(d.f, d.db), d.db);
    }, HOP_S * 1000);
    ac.onstatechange = () => { if (ac.state === "running") muted(); };
    await list(track.getSettings().deviceId);
  } catch (e) {
    if (me !== gen) return;
    banner(e.name === "NotFoundError" ? "No microphone found. Plug one in, then try again."
      : e.name === "NotAllowedError" ? "Microphone access is blocked. Allow it in the site settings, then try again."
      : e.name === "SecurityError" ? "The microphone needs an HTTPS address." : `Microphone unavailable (${e.name}).`);
  }
}
async function list(active) {
  const ds = (await navigator.mediaDevices.enumerateDevices()).filter((d) => d.kind === "audioinput");
  $("mic").replaceChildren(...ds.map((d) => new Option(d.label || "Microphone", d.deviceId, false, d.deviceId === active)));
  $("foot").hidden = !ds.length;
}
$("mic").onchange = () => { conf.mic = $("mic").value; save(); start(); };
$("retry").onclick = start;
navigator.mediaDevices?.addEventListener("devicechange", () => { if (shown) list(stream?.getAudioTracks()[0].getSettings().deviceId); });
for (const k of Object.keys(TUNINGS)) $("tuning").add(new Option(k, k, false, k === conf.tuning));
$("tuning").onchange = () => { conf.tuning = $("tuning").value; locked = null; rebuild(); };
$("a4").value = conf.a4;
$("a4").onchange = () => { conf.a4 = clamp(Math.round(Number($("a4").value)) || 440, 430, 450); $("a4").value = conf.a4; rebuild(); };
$("down").onclick = () => { conf.transpose = Math.max(-SHIFT, conf.transpose - 1); rebuild(); };
$("up").onclick = () => { conf.transpose = Math.min(SHIFT, conf.transpose + 1); rebuild(); };
$("reset").onclick = () => { conf.transpose = 0; rebuild(); };
rebuild(); draw();
let inView = true;
function visible() {
  const v = inView && !document.hidden;
  if (v !== shown) { shown = v; if (v) start(); else stop(); }
}
new IntersectionObserver((es) => { inView = es.at(-1).isIntersecting; visible(); }).observe(document.querySelector("main"));
document.addEventListener("visibilitychange", visible);
