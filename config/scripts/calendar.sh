#!/usr/bin/env bash

#
# Календарь под часами.
# Использование:
#   ./calendar.sh   - показать календарь
#
# Календарь рисуется в rofi-dmenu с темой cal.rasi: обычное окно в Wayland не
# может задать себе позицию (её выбирает композитор), а rofi может — поэтому
# вид и позиция одинаковы в X11 и Wayland (в sway/hyprland/niri сдвиг учитывает
# exclusive zone Waybar).
#
HERE=$(dirname "$(readlink -f "$0")")
# shellcheck source=wm.sh
source "$HERE/wm.sh"

# Wayland: повторный клик по часам закрывает открытый календарь; открытое меню
# перед показом календаря убираем, чтобы не висели два rofi. Проверка один раз
# до цикла — переключение месяцев внутри цикла остаётся прежним. В X11 ничего
# не меняем.
if [[ ${XDG_SESSION_TYPE:-x11} == wayland ]]; then
    wm_user=${USER:-$(id -un)}
    if pgrep -u "$wm_user" -f 'rofi .*cal\.rasi' >/dev/null 2>&1; then
        pkill -u "$wm_user" -f 'rofi .*cal\.rasi' >/dev/null 2>&1 || true
        exit 0
    fi
    pkill -u "$wm_user" -f 'rofi .*menu\.rasi' >/dev/null 2>&1 || true
fi

month=$(date +%-m)
year=$(date +%Y)

while true; do
    lines=()
    # rofi не понимает ANSI: инверсию cal (сегодня) переводим в разметку Pango,
    # которую включает флаг -markup-rows ниже.
    while IFS= read -r line; do
        [[ -z ${line// /} ]] && continue
        lines+=("${line}\0nonselectable\x1ftrue")
    done < <(cal --color=always -m "$month" "$year" |
        sed -E $'s/\x1b\[7m/<span background="#e5e9f0" foreground="#2b303b">/g; s/\x1b\[0m/<\/span>/g')
    lines+=("\u25c0 предыдущий\0icon\x1fgo-previous")
    lines+=("\u25b6 следующий\0icon\x1fgo-next")

    # В sway/hyprland/niri Waybar через layer-shell учитывает высоту бара
    # (exclusive zone): y-offset=0 ставит календарь вплотную под бар. В Qtile
    # Wayland/X11, i3, openbox берём 25px из cal.rasi (иначе календарь залезает
    # на бар).
    rofi_extra=()
    wm=$(wm_name 2>/dev/null || true)
    if [[ ${XDG_SESSION_TYPE:-x11} == wayland ]] &&
        [[ $wm == sway || $wm == hyprland || $wm == niri ]]; then
        rofi_extra=(-theme-str 'window { y-offset: 0px; }')
    fi

    choice=$(printf '%b\n' "${lines[@]}" |
        rofi -dmenu -i -no-custom -markup-rows -me-select-entry "" -me-accept-entry MousePrimary -l "${#lines[@]}" -p "Calendar: " \
            -icon-theme Adwaita -theme "$HOME/.config/rofi/cal.rasi" \
            "${rofi_extra[@]}") || exit 0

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
