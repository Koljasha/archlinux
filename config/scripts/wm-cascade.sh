#!/usr/bin/env bash
# Cascade CLI dispatcher (listen / bar-state / hypr-open / focus-next).
set -u

dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
exec env PYTHONPATH="$dir${PYTHONPATH:+:$PYTHONPATH}" python3 -B -m wm_cascade "$@"
