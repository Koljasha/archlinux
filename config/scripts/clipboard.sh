#!/usr/bin/env bash

# Wayland: история буфера через cliphist и wl-copy

set -euo pipefail

if [[ "${XDG_SESSION_TYPE:-x11}" != "wayland" ]]; then
    echo "clipboard.sh: только для Wayland-сессии" >&2
    exit 0
fi

selection=$(cliphist list | rofi -dmenu -p clipboard -l 10 || true)
if [[ -z $selection ]]; then
    exit 0
fi

printf '%s\n' "$selection" | cliphist decode | wl-copy
