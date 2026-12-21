#!/usr/bin/env bash

#
# Масштаб обзора Niri (W-Space): W+minus / W+equal меняют zoom на ∓0.05.
# Диапазон 0.25..0.75 с шагом 0.05, по умолчанию 0.50; значение ниже 0.25
# считается 0.25 и ниже минимума в файл не пишется.
# Работает ТОЛЬКО при открытом обзоре: если обзор закрыт или niri
# недоступен, скрипт молча выходит без записи файла и без reload конфига.
# Состояние обзора и reload — напрямую через nc (NIRI_SOCKET), фолбэк — niri msg.
# При реальном изменении значения шлёт Waybar сигнал 12 (custom/zoom).
#
# Использование: overview-zoom.sh in|out|get
#   in  — +0.05 (W+equal, увеличить zoom)
#   out — -0.05 (W+minus, уменьшить zoom)
#   get — напечатать текущее значение
#

set -euo pipefail

CONFIG="$HOME/.config/niri/overview-zoom.kdl"
DEFAULT_ZOOM="0.50"
TMP=""

cleanup() {
    if [[ -n "$TMP" ]]; then
        rm -f -- "$TMP" || :
    fi
}
trap cleanup EXIT

usage() {
    printf 'Использование: %s in|out|get\n' "${0##*/}" >&2
}

# Текущий zoom: из файла, 0.50 при отсутствии файла или «мусорном» значении.
read_zoom() {
    local file="$1" value
    if [[ ! -f "$file" ]]; then
        printf '%s\n' "$DEFAULT_ZOOM"
        return 0
    fi
    value="$(LC_ALL=C awk '
        /^[[:space:]]*zoom[[:space:]]/ {
            if (match($0, /[0-9]+([.][0-9]+)?/)) {
                print substr($0, RSTART, RLENGTH)
                exit
            }
        }
    ' "$file" 2>/dev/null)" || value=""
    [[ "$value" =~ ^[0-9]+([.][0-9]+)?$ ]] || value="$DEFAULT_ZOOM"
    printf '%s\n' "$value"
}

# Атомарная перезапись: комментарии и отступы сохраняются, значение — %.2f.
write_zoom() {
    local file="$1" value="$2"
    TMP="$(mktemp "${file}.XXXXXX")"
    if [[ -f "$file" ]]; then
        LC_ALL=C awk -v v="$value" '
            /^[[:space:]]*zoom[[:space:]]/ {
                if (match($0, /[0-9]+([.][0-9]+)?/))
                    $0 = substr($0, 1, RSTART - 1) v substr($0, RSTART + RLENGTH)
                else {
                    match($0, /^[[:space:]]*zoom[[:space:]]*/)
                    $0 = substr($0, 1, RLENGTH) v
                }
            }
            { print }
        ' "$file" >"$TMP"
    else
        printf '%s\n' \
            '// Масштаб обзора (W-Space): 0.25 — максимально сжать, 0.75 — почти без сжатия.' \
            '// Меняется только горячими клавишами W+minus / W+equal через overview-zoom.sh;' \
            '// при закрытом обзоре значение не меняется. По умолчанию — 0.50.' \
            'overview {' \
            "    zoom $value" \
            '}' >"$TMP"
    fi
    chmod 644 "$TMP"
    mv -f -- "$TMP" "$file"
    TMP=""
}

arg="${1:-}"
case "$arg" in
in | out | get) ;;
*)
    usage
    exit 2
    ;;
esac

# Обзор открыт? Иначе молча выходим без записи и без reload.
command -v niri >/dev/null 2>&1 || exit 0
re_open='"is_open"[[:space:]]*:[[:space:]]*true'
re_closed='"is_open"[[:space:]]*:[[:space:]]*false'
raw=""
if command -v nc >/dev/null 2>&1 && [[ -n ${NIRI_SOCKET:-} ]]; then
    raw="$(printf '"OverviewState"\n' | nc -U -N -w 1 "$NIRI_SOCKET" 2>/dev/null)" || raw=""
fi
is_open=""
if [[ $raw == *'"OverviewState"'* ]]; then
    if [[ $raw =~ $re_open ]]; then
        is_open=true
    elif [[ $raw =~ $re_closed ]]; then
        is_open=false
    fi
fi
if [[ -z $is_open ]]; then
    # Фолбэк: штатный niri msg --json overview-state + awk.
    state="$(timeout --kill-after=2 5 niri msg --json overview-state 2>/dev/null)" || exit 0
    is_open="$(LC_ALL=C awk '
        match($0, /"is_open"[[:space:]]*:[[:space:]]*true/) { print "true"; exit }
    ' <<<"$state")"
fi
[[ "$is_open" == "true" ]] || exit 0

current="$(read_zoom "$CONFIG")"

# Эффективное значение: ниже минимума 0.25 считается 0.25, выше максимума — 0.75.
effective="$(LC_ALL=C awk -v v="$current" '
    BEGIN {
        if (v < 0.25) v = 0.25
        if (v > 0.75) v = 0.75
        printf "%.2f\n", v
    }
')"

if [[ "$arg" == "get" ]]; then
    printf '%s\n' "$effective"
    exit 0
fi

if [[ "$arg" == "in" ]]; then
    step="0.05"
else
    step="-0.05"
fi

new="$(LC_ALL=C awk -v cur="$effective" -v step="$step" '
    BEGIN {
        v = cur + step
        if (v < 0.25) v = 0.25
        if (v > 0.75) v = 0.75
        printf "%.2f\n", v
    }
')"

# Без изменений — не перезаписываем файл и не дёргаем reload.
if [[ "$new" == "$effective" ]]; then
    printf '%s\n' "$effective"
    exit 0
fi

write_zoom "$CONFIG" "$new"
if command -v nc >/dev/null 2>&1 && [[ -n ${NIRI_SOCKET:-} ]]; then
    reply="$(printf '{"Action":{"LoadConfigFile":{}}}\n' | nc -U -N -w 1 "$NIRI_SOCKET" 2>/dev/null)" || reply=""
    if [[ $reply != *'"Ok"'* || $reply == *'"Err"'* ]]; then
        niri msg action load-config-file >/dev/null 2>&1 || true
    fi
else
    niri msg action load-config-file >/dev/null 2>&1 || true
fi
# Сигнал 12 только при изменении: no-op и закрытый обзор выше вышли раньше.
sig=$(kill -l RTMIN+12 2>/dev/null) || sig=46
pkill -u "${UID:-$(id -u)}" -x -"$sig" waybar 2>/dev/null || true
printf '%s\n' "$new"
