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
BACKUP=""

cleanup() {
    if [[ -n "$TMP" ]]; then
        rm -f -- "$TMP" || :
    fi
    if [[ -n "$BACKUP" ]]; then
        rm -f -- "$BACKUP" || :
    fi
}
trap cleanup EXIT

usage() {
    printf 'Использование: %s in|out|get\n' "${0##*/}" >&2
}

# Эффективный и новый zoom за один awk-проход: файл → clamp → шаг ±0.05.
# Для get печатает одну строку, для in/out — две (effective и new).
calc_zoom() {
    local file="$1" mode="$2"
    LC_ALL=C awk -v mode="$mode" -v def="$DEFAULT_ZOOM" '
        BEGIN { v = def }
        /^[[:space:]]*zoom[[:space:]]/ && !seen {
            seen = 1
            if (match($0, /[0-9]+([.][0-9]+)?/)) {
                raw = substr($0, RSTART, RLENGTH)
                if (raw ~ /^[0-9]+([.][0-9]+)?$/) v = raw + 0
            }
        }
        END {
            if (v < 0.25) v = 0.25
            if (v > 0.75) v = 0.75
            eff = sprintf("%.2f", v)
            if (mode == "get") { print eff; exit }
            step = (mode == "in") ? 0.05 : -0.05
            n = eff + step
            if (n < 0.25) n = 0.25
            if (n > 0.75) n = 0.75
            print eff
            printf "%.2f\n", n
        }
    ' "$file" 2>/dev/null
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

# get только читает файл (запись идёт через temp + mv), поэтому не блокируем:
# Waybar опрашивает его часто. in/out сериализуем целиком — от опроса состояния
# до записи, reload и сигнала, чтобы параллельные нажатия не теряли шаги.
if [[ "$arg" != "get" ]]; then
    runtime_dir="${XDG_RUNTIME_DIR:-}"
    if [[ -z $runtime_dir || ! -d $runtime_dir || ! -w $runtime_dir ]]; then
        runtime_dir=/tmp
    fi
    lockfile="$runtime_dir/niri-overview-zoom.lock"
    if command -v flock >/dev/null 2>&1; then
        exec {lock_fd}>"$lockfile"
        # Обычно критическая секция ~30-50 мс; 2 с — только защита от зависшего вызова.
        flock -w 2 "$lock_fd" || exit 0
    fi
fi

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

# Эффективное значение: ниже минимума 0.25 считается 0.25, выше максимума — 0.75.
zoom_file="$CONFIG"
[[ -f $zoom_file ]] || zoom_file=/dev/null
calc="$(calc_zoom "$zoom_file" "$arg")" || calc=""
[[ -n $calc ]] || calc="$(calc_zoom /dev/null "$arg")"

if [[ "$arg" == "get" ]]; then
    printf '%s\n' "$calc"
    exit 0
fi

effective="${calc%%$'\n'*}"
new="${calc##*$'\n'}"

# Без изменений — не перезаписываем файл и не дёргаем reload.
if [[ "$new" == "$effective" ]]; then
    printf '%s\n' "$effective"
    exit 0
fi

# До записи сохраняем точное содержимое и права прежнего файла для отката.
HAD_OLD=false
if [[ -f $CONFIG ]]; then
    BACKUP="$(mktemp "${CONFIG}.bak.XXXXXX")"
    cp -p -- "$CONFIG" "$BACKUP"
    HAD_OLD=true
fi

write_zoom "$CONFIG" "$new"
reloaded=false
if command -v nc >/dev/null 2>&1 && [[ -n ${NIRI_SOCKET:-} ]]; then
    reply="$(printf '{"Action":{"LoadConfigFile":{}}}\n' | nc -U -N -w 1 "$NIRI_SOCKET" 2>/dev/null)" || reply=""
    if [[ $reply == *'"Ok"'* && $reply != *'"Err"'* ]]; then
        reloaded=true
    fi
fi
if [[ $reloaded == false ]]; then
    # Фолбэк: niri msg action load-config-file (при успехе rc=0, вывод пуст).
    fallback=""
    if fallback="$(timeout --kill-after=1 3 niri msg action load-config-file 2>&1)"; then
        if [[ $fallback != *'"Err"'* && $fallback != Error:* ]]; then
            reloaded=true
        fi
    fi
fi
if [[ $reloaded == false ]]; then
    # Niri не принял конфиг: откатываем файл, чтобы не расходиться с Waybar.
    if [[ $HAD_OLD == true ]]; then
        TMP="$(mktemp "${CONFIG}.XXXXXX")"
        cp -p -- "$BACKUP" "$TMP"
        mv -f -- "$TMP" "$CONFIG"
        TMP=""
    else
        rm -f -- "$CONFIG"
    fi
    printf 'Ошибка: не удалось перезагрузить конфиг Niri; масштаб обзора откачен\n' >&2
    exit 1
fi
# Сигнал 12 только при изменении: no-op и закрытый обзор выше вышли раньше.
sig=$(kill -l RTMIN+12 2>/dev/null) || sig=46
pkill -u "${UID:-$(id -u)}" -x -"$sig" waybar 2>/dev/null || true
printf '%s\n' "$new"
