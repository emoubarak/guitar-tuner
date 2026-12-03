# guitar-tuner

A guitar tuner for the Linux desktop. Plug in a microphone, play a string, and the app tells you to tighten or loosen it.

![The tuner in dark and light mode: a low E nine cents flat, then a low D in tune with the tuning transposed two semitones down](docs/screenshot.png)

- Detects the string you play. Tap a string to lock it.
- Seven tunings: standard, drop D, half step down, whole step down, DADGAD, open G, open D.
- Transpose: shift any tuning by up to 12 semitones, down or up.
- Reference A from 430 to 450 Hz.
- Uses your default microphone, or the one you pick in the window. If you unplug it, the app switches to another.
- Skips monitors, filters and network tunnels when it lists microphones, and leaves your gain alone.
- Follows the system light or dark theme.

## Requirements

PipeWire (or PulseAudio) with `pactl` and `parec`, Python 3, GTK 4.12+, libadwaita 1.4+, PyGObject with cairo, NumPy.

```bash
# Fedora
sudo dnf install python3-gobject gtk4 libadwaita python3-numpy pulseaudio-utils
# Debian / Ubuntu
sudo apt install python3-gi python3-gi-cairo gir1.2-gtk-4.0 gir1.2-adw-1 python3-numpy pulseaudio-utils
```

Tested on Fedora 44 with GNOME on Wayland.

## Install

```bash
git clone https://github.com/emoubarak/guitar-tuner.git
cd guitar-tuner
./install.sh        # adds "Guitar Tuner" to your app grid
```

Or run `python3 tuner.py`.

## Web version

`web/` is the same tuner for a browser: static files, no build, no dependency. Serve the folder over HTTPS or from localhost (browsers refuse the microphone otherwise): `python3 -m http.server -d web --bind 127.0.0.1`, then open http://localhost:8000. Tests: `node web/pitch.test.mjs`.

## How it works

`pitch.py` runs the McLeod pitch method on 128 ms windows, every 32 ms. A note appears when three readings out of five
agree. A low string loses its fundamental as it decays and can read an octave too high, so the app keeps the octave
until you play a new attack.

`python3 tests/test_pitch.py` checks each string of each tuning on synthetic tones, detuned up to 45 cents, with a weak
fundamental and noise. Worst error: 0.11 cents.

Play one string at a time: chords give meaningless notes.

## License

MIT
