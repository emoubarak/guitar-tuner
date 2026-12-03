#!/bin/bash
# Install the launcher and icon for the current user.
set -e
ID=io.github.emoubarak.GuitarTuner
D=$(dirname "$(readlink -f "$0")"); S=${XDG_DATA_HOME:-$HOME/.local/share}
mkdir -p "$S/icons/hicolor/scalable/apps" "$S/applications"
cp "$D/$ID.svg" "$S/icons/hicolor/scalable/apps/"
cat > "$S/applications/$ID.desktop" <<X
[Desktop Entry]
Type=Application
Name=Guitar Tuner
Comment=Tune your guitar with a microphone
Keywords=guitar;tuner;tuning;microphone;
Exec=/usr/bin/python3 "$D/tuner.py"
Icon=$ID
Terminal=false
Categories=AudioVideo;Audio;Music;
StartupWMClass=$ID
X
update-desktop-database "$S/applications" 2>/dev/null || true
gtk-update-icon-cache -f -t "$S/icons/hicolor" 2>/dev/null || true
