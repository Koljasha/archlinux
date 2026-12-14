#!/usr/bin/env bash

#
# Календарь под часами.
# Использование:
#   ./calendar.sh   - показать календарь
#
# Календарь рисуется в rofi-dmenu с темой cal.rasi: обычное окно в Wayland не
# может задать себе позицию (её выбирает композитор), а rofi может — поэтому
# вид и позиция одинаковы в X11 и Wayland.
#
month=$(date +%-m)
year=$(date +%Y)

while true; do
    lines=()
    while IFS= read -r line; do
        [[ -z ${line// /} ]] && continue
        lines+=("${line}\0nonselectable\x1ftrue")
    done < <(cal -m "$month" "$year")
    lines+=("\u25c0 предыдущий\0icon\x1fgo-previous")
    lines+=("\u25b6 следующий\0icon\x1fgo-next")

    choice=$(printf '%b\n' "${lines[@]}" |
        rofi -dmenu -i -no-custom -me-select-entry "" -me-accept-entry MousePrimary -l "${#lines[@]}" -p "Calendar: " \
            -icon-theme Adwaita -theme "$HOME/.config/rofi/cal.rasi") || exit 0

    case $choice in
    *"предыдущий")
        month=$((month - 1))
        if ((month == 0)); then
            month=12
            year=$((year - 1))
        fi
        ;;
    *"следующий")
        month=$((month + 1))
        if ((month == 13)); then
            month=1
            year=$((year + 1))
        fi
        ;;
    *)
        exit 0
        ;;
    esac
done
