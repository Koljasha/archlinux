#!/usr/bin/env bash
# Floating-window CLI dispatcher (toggle-all / toggle-active / layout).
set -u

dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
exec env PYTHONPATH="$dir${PYTHONPATH:+:$PYTHONPATH}" python3 -B -m wm_floating "$@"
