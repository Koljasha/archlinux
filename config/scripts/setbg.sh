#!/usr/bin/env bash

#
# Обои для X11 и Wayland.
# Использование:
#   ./setbg.sh          - случайные обои из WALLPAPER_DIR
#   ./setbg.sh default  - обои по умолчанию (WALLPAPER_DEFAULT)
#
# Каталог и файл по умолчанию — в settings.sh. Текущие обои пишутся в
# ~/.cache/last-wallpaper: их использует блокировка экрана (utils.sh lock).
#

set -euo pipefail

HERE=$(dirname "$(readlink -f "$0")")
# shellcheck source=settings.sh
source "$HERE/settings.sh"
# shellcheck source=wm.sh
source "$HERE/wm.sh"

cache=${XDG_CACHE_HOME:-$HOME/.cache}/last-wallpaper

if [[ ${1:-} == "default" ]]; then
    wallpaper=$WALLPAPER_DEFAULT
else
    wallpaper=$(find "$WALLPAPER_DIR" -maxdepth 1 -type f \
        \( -iname '*.jpg' -o -iname '*.jpeg' -o -iname '*.png' -o -iname '*.webp' \) \
        -print 2>/dev/null | shuf -n 1 || true)
    [[ -n $wallpaper ]] || wallpaper=$WALLPAPER_DEFAULT
fi

if [[ ! -f $wallpaper ]]; then
    echo "setbg.sh: файл обоев не найден: $wallpaper" >&2
    exit 1
fi

session=${XDG_SESSION_TYPE:-}
# В сессии переменная задана; вне её (ручной запуск из голого окружения) —
# спрашиваем session-type.sh.
if [[ -z $session ]]; then
    if "$HERE/session-type.sh" wayland; then session=wayland; else session=x11; fi
fi

if [[ $session == wayland ]]; then
    wm_set_wallpaper "$wallpaper" fill || {
        echo "setbg.sh: Wayland: WM не смог установить обои" >&2
        exit 1
    }
else
    feh --bg-scale "$wallpaper"
fi

mkdir -p "${cache%/*}"
printf '%s\n' "$wallpaper" >"$cache"
