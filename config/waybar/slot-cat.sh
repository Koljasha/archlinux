#!/bin/sh
#
# Быстрый читатель слота Waybar: печатает готовый JSON без запуска Python
# на каждое обновление панели (taskbar: SIGRTMIN+23..+30/+9/+11,
# wsbar: SIGRTMIN+13..+22) и без fork на cat.
# Использование: slot-cat.sh taskbar|wsbar N
# Каталог повторяет Store.default() в taskbar.py/wsbar.py.
#
set -u

[ "$#" -eq 2 ] || exit 2 # ровно kind и index, лишние аргументы — ошибка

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
    # Встроенный read без fork. Возвращаем байты строки как cat: перевод строки
    # добавляем только если он реально был в файле.
    if IFS= read -r line <"$file"; then
        printf '%s\n' "$line"
    elif [ -n "${line-}" ]; then
        printf '%s' "$line" # EOF без перевода строки — обычный слот Store
    fi
else
    printf '%s\n' '{"text":"","class":[]}'
fi
