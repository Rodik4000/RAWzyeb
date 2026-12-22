#!/usr/bin/env bash
set -eu
cd "$(dirname "$0")"
data="${XDG_DATA_HOME:-$HOME/.local/share}"
dest="$data/rawzyeb-photo/app"
icons="$data/icons/hicolor"
mkdir -p "$dest" "$HOME/.local/bin" "$icons/scalable/apps"
install -m644 engine.py metadata.py widgets.py rawzyeb.py rawzyeb.svg requirements.txt test_rawzyeb.py "$dest/"
install -m755 run.sh "$dest/"
"$dest/run.sh" --test
install -m644 rawzyeb.svg "$icons/scalable/apps/rawzyeb-photo.svg"
for n in 16 24 32 48 64 128 256 512; do
    mkdir -p "$icons/${n}x$n/apps"
    rsvg-convert -w "$n" -h "$n" rawzyeb.svg -o "$icons/${n}x$n/apps/rawzyeb-photo.png"
done
"$dest/run.sh" --install
entry="$data/applications/rawzyeb-photo.desktop"
sed -i "s|^Icon=.*|Icon=$icons/256x256/apps/rawzyeb-photo.png|" "$entry"
sed -i '/^Icon=/a Keywords=RAWzyeb;RAW;Фото;Редактор;\nStartupWMClass=rawzyeb-photo' "$entry"
ln -sfn "$dest/run.sh" "$HOME/.local/bin/rawzyeb"
update-desktop-database "$data/applications"
if command -v gtk-update-icon-cache >/dev/null; then gtk-update-icon-cache -ft "$icons"; fi
