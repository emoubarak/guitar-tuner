"""Microphone choice and capture through PipeWire. Never changes the gain."""
import os, re, subprocess, threading
import numpy as np
from pitch import FMIN, RATE, WINDOW, HOP, detect, Tracker

ENV = dict(os.environ, LC_ALL="C.UTF-8")


def pactl(*args):
    return subprocess.run(["pactl", *args], capture_output=True, text=True, env=ENV, timeout=5, check=True).stdout


def parse(text):
    """Text output of `pactl list sources`; its JSON output turns non-ASCII descriptions into "(null)"."""
    res = []
    for block in re.split(r"(?m)^Source #\d+\n", text)[1:]:
        def field(pattern):
            m = re.search(pattern, block, re.M)
            return m.group(1).strip() if m else ""
        res.append({"name": field(r"^\tName: (.*)$"), "description": field(r"^\tDescription: (.*)$"),
                    "mute": field(r"^\tMute: (.*)$") == "yes", "bus": field(r'^\t\tdevice\.bus = "(.*)"$'),
                    "form": field(r'^\t\tdevice\.form_factor = "(.*)"$')})
    return res


def rank(src, default):
    """The system default first, then USB microphones, other inputs, webcams last."""
    webcam = src["form"] == "webcam" or "webcam" in src["description"].lower()
    return (src["name"] != default, webcam, src["bus"] != "usb")


def sources():
    """[(name, label, muted)] of the hardware microphones, preferred first (no monitors, filters or tunnels)."""
    default = pactl("get-default-source").strip()
    real = [s for s in parse(pactl("list", "sources"))
            if s["name"].startswith(("alsa_input.", "bluez_input.")) and not s["name"].endswith(".monitor")]
    return [(s["name"], re.sub(r" (Mono|(Analog|Digital) Stereo)$", "", s["description"] or s["name"]), s["mute"])
            for s in sorted(real, key=lambda s: rank(s, default))]


def choose(srcs, wanted):
    names = [s[0] for s in srcs]
    return wanted if wanted in names else (names[0] if names else None)


class Mic:
    """on_frame(frequency or None, dB) and on_state(sources, active, error) are called off the GTK thread."""
    def __init__(self, on_frame, on_state, wanted=None):
        self.on_frame, self.on_state, self.wanted = on_frame, on_state, wanted
        self.fmin = FMIN
        self.proc, self.active, self.stop, self.lock = None, None, False, threading.Lock()
        self.wake = threading.Event()

    def start(self):
        threading.Thread(target=self._watch, daemon=True).start()

    def set_wanted(self, w):
        self.wanted = w
        self.wake.set()

    def close(self):
        with self.lock:
            self.stop = True
            self._kill()
        self.wake.set()

    def _kill(self):
        if self.proc:
            self.proc.terminate()
            self.proc.wait()
            self.proc = None

    def _watch(self):
        while not self.stop:
            try:
                srcs, err = sources(), None
                target = choose(srcs, self.wanted)
                with self.lock:
                    if self.stop:
                        return
                    if target != self.active or not self.proc or self.proc.poll() is not None:
                        self._kill()
                        self.active = target
                        if target:
                            self.proc = subprocess.Popen(
                                ["parec", "-d", target, "--format=float32le", f"--rate={RATE}", "--channels=1",
                                 "--raw", "--latency-msec=20", "--client-name=Guitar Tuner",
                                 "--stream-name=Guitar Tuner"],
                                stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, env=ENV)
                            threading.Thread(target=self._read, args=(self.proc,), daemon=True).start()
                if not target:
                    err = "No microphone found. Plug one in."
            except Exception as e:
                srcs, err = [], f"System audio is not responding ({type(e).__name__}). Retrying."
            self.on_state(srcs, self.active, err)
            self.wake.wait(2)
            self.wake.clear()

    def _read(self, proc):
        buf, tr = np.zeros(WINDOW, np.float32), Tracker()
        skip = 8                        # some USB microphones return garbage when the stream opens
        while True:
            raw = proc.stdout.read(HOP * 4)
            if len(raw) < HOP * 4:
                return
            buf = np.concatenate((buf[HOP:], np.frombuffer(raw, "<f4")))
            if skip:
                skip -= 1
                continue
            f, _, db = detect(buf, self.fmin)
            if proc is self.proc:
                self.on_frame(tr.push(f, db), db)
