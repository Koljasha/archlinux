#!/usr/bin/env bash

# Wayland: случайные обои через qtile set_wallpaper

set -euo pipefail

if [[ "${XDG_SESSION_TYPE:-x11}" != "wayland" ]]; then
    echo "setbg-wayland.sh: только для Wayland-сессии" >&2
    exit 0
fi

wallpaper=$(find /run/mount/storage/local/backgrounds/ -maxdepth 1 -type f \
    \( -iname '*.jpg' -o -iname '*.jpeg' -o -iname '*.png' -o -iname '*.webp' \) \
    -print 2>/dev/null | shuf -n 1 || true)
if [[ -z $wallpaper ]]; then
    echo "setbg-wayland.sh: нет изображений в /run/mount/storage/local/backgrounds/" >&2
    exit 0
fi

qtile cmd-obj -o screen -f set_wallpaper -a "$wallpaper" fill

# Запоминаем текущие обои: их использует блокировка экрана (utils.sh lock)
cache=${XDG_CACHE_HOME:-$HOME/.cache}/last-wallpaper
mkdir -p "${cache%/*}"
printf '%s\n' "$wallpaper" >"$cache"
