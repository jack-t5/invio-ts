#!/bin/zsh
# Costruisce "Invio TS.app" in dist/ (macOS). Uso: ./build_app.sh
# Python: variabile PYTHON, altrimenti .venv-app o .venv del progetto. Serve Python 3.10+ con Tk 8.6 o 9.
set -e
cd "$(dirname "$0")"
PY="${PYTHON:-}"
if [[ -z "$PY" ]]; then
  for c in .venv-app/bin/python .venv/bin/python python3; do
    if [[ -x "$c" ]] || command -v "$c" >/dev/null 2>&1; then PY="$c"; break; fi
  done
fi
[[ -f assets/InvioTS.icns ]] || "$PY" tools/crea_icona.py
rm -rf build dist
"$PY" -m PyInstaller --noconfirm --clean --windowed \
  --name "Invio TS" \
  --icon assets/InvioTS.icns \
  --osx-bundle-identifier it.inviots.app \
  --add-data "invio_ts/risorse:invio_ts/risorse" \
  --exclude-module reportlab --exclude-module pytest --exclude-module PIL \
  "Invio TS.py"
rm -f "Invio TS.spec"
echo "Creata: dist/Invio TS.app"
