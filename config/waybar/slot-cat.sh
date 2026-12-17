#!/bin/sh
#
# Быстрый читатель слота Waybar: печатает готовый JSON без запуска Python
# на каждое обновление панели (SIGRTMIN+9/+11).
# Использование: slot-cat.sh taskbar|wsbar N
# Каталог повторяет Store.default() в taskbar.py/wsbar.py.
#
set -u

kind=${1-}
index=${2-}
case $kind in
taskbar | wsbar) ;;
*) exit 2 ;;
esac
case $index in
'' | *[!0-9]*) exit 2 ;;
esac

runtime=${XDG_RUNTIME_DIR-}
if [ -n "$runtime" ] && [ -d "$runtime" ] && [ -w "$runtime" ]; then
    dir=$runtime/waybar-$kind
else
    dir=${XDG_CACHE_HOME:-$HOME/.cache}/waybar-$kind
fi
file=$dir/slot-$index.json

if [ -r "$file" ] && [ ! -L "$file" ]; then
    cat "$file" 2>/dev/null || printf '%s\n' '{"text":"","class":[]}'
else
    printf '%s\n' '{"text":"","class":[]}'
fi
