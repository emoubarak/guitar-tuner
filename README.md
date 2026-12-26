<div align="center">

# guitar-tuner

**Native GTK4/PipeWire guitar tuner for the Linux desktop (plus a zero-dependency web version): auto string detection, 7 tunings, and transposition.**

[![Tests](https://github.com/emoubarak/guitar-tuner/actions/workflows/tests.yml/badge.svg)](https://github.com/emoubarak/guitar-tuner/actions/workflows/tests.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-3a9bff)](LICENSE)
![GTK4 + PipeWire](https://img.shields.io/badge/platform-GTK4%20%C2%B7%20PipeWire%20%C2%B7%20Web-30d158)

<p>
  <a href="#install">Quick Start</a> ·
  <a href="#requirements">Requirements</a>
</p>

<img src="docs/screenshot.png" alt="Guitar Tuner in dark and light mode" width="85%">

</div>

---

- **Automatic string detection:** pluck a string near your mic, or tap a string to lock it.
- **7 tunings & transposition:** transpose up to 12 semitones, adjustable reference A (430-450 Hz).
- **Desktop & browser:** native GTK4 + libadwaita app plus static web files in `web/`.

## Install

```bash
git clone https://github.com/emoubarak/guitar-tuner.git
cd guitar-tuner
./guitar-tuner install   # adds "Guitar Tuner" to your app grid
./guitar-tuner doctor
```

```
Added to the app grid.
[ok] python: 3.14
[ok] gi: found
[ok] numpy: found
[ok] cairo: found
[ok] pactl: /usr/bin/pactl
[ok] parec: /usr/bin/parec
[ok] app grid: ~/.local/share/applications/io.github.emoubarak.GuitarTuner.desktop
```

### Requirements

PipeWire (or PulseAudio) with `pactl` and `parec`, Python 3, GTK 4.12+, libadwaita 1.4+, PyGObject with cairo, NumPy.

```bash
# Fedora
sudo dnf install python3-gobject gtk4 libadwaita python3-numpy pulseaudio-utils
# Debian / Ubuntu
sudo apt install python3-gi python3-gi-cairo gir1.2-gtk-4.0 gir1.2-adw-1 python3-numpy pulseaudio-utils
```

Tested on Fedora 44 with GNOME on Wayland.

## Use

Open "Guitar Tuner" from the app grid, or run `./guitar-tuner`. Play a string.

| Command | What it does |
|---|---|
| `guitar-tuner` | opens the window |
| `guitar-tuner install`, `uninstall` | adds it to the app grid, removes it |
| `guitar-tuner doctor [--json]` | checks GTK, NumPy and the audio tools |
| `guitar-tuner config`, `status` | say that there is nothing to configure and no service |

## Features

- Detects the string you play. Tap a string to lock it.
- Seven tunings: standard, drop D, half step down, whole step down, DADGAD, open G, open D.
- Transpose: shift any tuning by up to 12 semitones, down or up.
- Reference A from 430 to 450 Hz.
- Uses your default microphone, or the one you pick in the window. If you unplug it, the app switches to another.
- Skips monitors, filters and network tunnels when it lists microphones, and leaves your gain alone.
- Follows the system light or dark theme.

## Configuration

None: the tuning, the reference and the microphone are chosen in the window.

## Web version

`web/` is the same tuner as static files, with no build step and no dependency. Browsers allow the microphone only over
HTTPS or on localhost:

```bash
python3 -m http.server -d web --bind 127.0.0.1
# then open http://localhost:8000
```

## How it works

`pitch.py` runs the McLeod pitch method on 128 ms windows, every 32 ms. A note appears when three readings out of five
agree. A low string loses its fundamental as it decays and can read an octave too high, so the app keeps the octave
until you play a new attack.

## Scope

- Owns: telling whether one string is sharp or flat, as a GTK app or a web page.
- Does not: read chords, record, or change the microphone gain.

## Works with

- Nothing else is needed. It works with PipeWire or PulseAudio, through `pactl` and `parec`.

## Data sources

- No external data: your microphone, processed on your machine.

## Tests

```bash
python3 tests/test_pitch.py   # needs NumPy
python3 tests/test_verbs.py
node web/pitch.test.mjs       # the JavaScript port, at 48 and 44.1 kHz
```

Both synthesise each string of each tuning, detuned by up to 45 cents, with a weak fundamental and noise, and fail on a
wrong octave, on noise read as a note or on an error of 2 cents or more. The largest error they print is 0.11 cents in
Python and 0.12 cents in JavaScript. The user interfaces and microphone handling have no automated test.

## Design choices

- Pitch detection (`pitch.py`) has no UI or audio dependency, so it is tested on its own. `web/pitch.js` is a port of
  it: a change to one has to be made in the other.
- Audio is captured with `parec` and microphones are listed with `pactl`, which work on PipeWire and PulseAudio.
- The microphone gain is never changed.

## Limits

- One string at a time: chords give meaningless notes.
- The desktop app needs `pactl` and `parec`.

## License

MIT
