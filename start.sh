#!/bin/sh
# Запуск GUI одной командой: ./start.sh  (аргументы передаются дальше, напр. --port 9000)
set -eu
cd "$(dirname "$0")"
if command -v uv >/dev/null 2>&1; then
  exec uv run print-label-gui "$@"
fi
if [ ! -x .venv/bin/print-label-gui ]; then
  python3 -m venv .venv
  .venv/bin/pip install -q -e .
fi
exec .venv/bin/print-label-gui "$@"
