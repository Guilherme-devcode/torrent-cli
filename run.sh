#!/usr/bin/env bash
DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
if [ "${1:-}" = "--gui" ]; then
  shift
  exec "$DIR/.venv/bin/python" "$DIR/gui.py" "$@"
fi
exec "$DIR/.venv/bin/python" "$DIR/torrent_cli.py" "$@"
