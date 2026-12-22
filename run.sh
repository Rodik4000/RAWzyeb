#!/usr/bin/env bash
set -eu
base="$(cd -- "$(dirname -- "$(readlink -f -- "$0")")" && pwd)"
envdir="${XDG_DATA_HOME:-$HOME/.local/share}/rawzyeb-photo/venv"
launcher="${XDG_DATA_HOME:-$HOME/.local/share}/applications/rawzyeb-photo.desktop"
if [ "${1:-}" = "--remove-launcher" ]; then
    if [ -f "$launcher" ] && grep -qx 'X-RAWzyeb-Launcher=true' "$launcher"; then
        unlink "$launcher"
    fi
    exit 0
fi
if [ ! -x "$envdir/bin/python" ]; then
    python3 -m venv "$envdir"
fi
if ! cmp -s "$base/requirements.txt" "$envdir/rawzyeb-requirements.txt"; then
    "$envdir/bin/python" -m pip install --only-binary=:all: -r "$base/requirements.txt"
    cp "$base/requirements.txt" "$envdir/rawzyeb-requirements.txt"
fi
if [ "${1:-}" = "--install" ]; then
    "$envdir/bin/python" - "$launcher" "$base" <<'PY'
from pathlib import Path
import sys
dest,base = map(Path,sys.argv[1:])
dest.parent.mkdir(parents=True,exist_ok=True)
if dest.exists() and "X-RAWzyeb-Launcher=true" not in dest.read_text().splitlines():
    sys.exit(f"Путь уже занят: {dest}")
if any(c in str(base) for c in '\n\r'):
    sys.exit("Выберите папку без перевода строки в названии")
def quote(value):
    value = str(value).replace('%','%%')
    for ch in ('\\','"',chr(36),chr(96)):
        value = value.replace(ch,'\\'+ch)
    return '"' + value.replace('\\','\\\\') + '"'
dest.write_text(f"""[Desktop Entry]
Type=Application
Name=RAWзъеб
Exec=bash {quote(base/'run.sh')} %f
Icon={base/'rawzyeb.svg'}
Terminal=false
Categories=Graphics;Photography;Viewer;
MimeType=image/jpeg;image/png;image/webp;image/bmp;image/tiff;image/avif;image/gif;image/x-adobe-dng;image/x-canon-cr2;image/x-canon-cr3;image/x-canon-crw;image/x-epson-erf;image/x-fuji-raf;image/x-hasselblad-3fr;image/x-leaf-mos;image/x-minolta-mrw;image/x-nikon-nef;image/x-nikon-nrw;image/x-olympus-orf;image/x-panasonic-rw;image/x-panasonic-rw2;image/x-pentax-pef;image/x-phaseone-iiq;image/x-samsung-srw;image/x-sigma-x3f;image/x-sony-arw;image/x-sony-sr2;image/x-sony-srf;
X-RAWzyeb-Launcher=true
""",encoding="utf-8")
print(dest)
PY
    exit 0
fi
if [ "${1:-}" = "--test" ]; then
    exec "$envdir/bin/python" "$base/test_rawzyeb.py"
fi
exec "$envdir/bin/python" "$base/rawzyeb.py" "$@"
