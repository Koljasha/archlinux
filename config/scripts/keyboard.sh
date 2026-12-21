#!/usr/bin/env bash

#
# показываем и меняем раскладку клавиатуры
#
# WM определяем через wm.sh (WM_NAME — override для тестов).
# LED-путь /sys/class/leds/input4::scrolllock захардкожен: на другой машине
# сверить имя устройства (inputN может отличаться).
#

HERE=$(dirname "$(readlink -f "$0")")
# shellcheck source=wm.sh
source "$HERE/wm.sh"

wm=$(wm_name 2>/dev/null || true)

if [[ $wm == sway ]]; then
    # Sway: активную раскладку отдаёт сам композитор; LED здесь не нужен.
    if [[ $1 == change ]]; then
        swaymsg input type:keyboard xkb_switch_layout next
        exit $?
    fi
    layout=$(swaymsg -t get_inputs | jq -r \
        '[.[] | select(.type=="keyboard") | .xkb_active_layout_name // empty | select(. != "")] | first // ""')
    if [[ -z $layout ]]; then
        # Резерв, если swaymsg не ответил: старый LED-индикатор.
        led=/sys/class/leds/input4::scrolllock/brightness
        if [[ -r $led ]] && [[ $(<"$led") == "1" ]]; then
            echo 'ru'
        else
            echo 'en'
        fi
        exit 0
    fi
    case $layout in
    Russian* | ru | rus) echo 'ru' ;;
    *) echo 'en' ;;
    esac
    exit 0
fi

if [[ $wm == hyprland ]]; then
    # Hyprland: активную раскладку отдаёт hyprctl devices -j; переключаем
    # через switchxkblayout <device> next. Основная клавиатура — main:true.
    if [[ $1 == change ]]; then
        name=$(hyprctl devices -j 2>/dev/null | jq -r \
            '[(.keyboards // [])[] | select(.main == true) | .name // empty] | first // empty' || true)
        if [[ -z $name ]]; then
            name=$(hyprctl devices -j 2>/dev/null | jq -r \
                '(.keyboards // [])[0].name // empty' || true)
        fi
        [[ -n $name ]] || exit 1
        hyprctl switchxkblayout "$name" next
        exit $?
    fi
    layout=$(hyprctl devices -j 2>/dev/null | jq -r \
        '[(.keyboards // [])[] | select(.main == true) | .active_keymap // empty] | first // empty' || true)
    if [[ -z $layout ]]; then
        layout=$(hyprctl devices -j 2>/dev/null | jq -r \
            '(.keyboards // [])[0].active_keymap // empty' || true)
    fi
    if [[ -z $layout ]]; then
        # Резерв, если hyprctl не ответил: старый LED-индикатор.
        led=/sys/class/leds/input4::scrolllock/brightness
        if [[ -r $led ]] && [[ $(<"$led") == "1" ]]; then
            echo 'ru'
        else
            echo 'en'
        fi
        exit 0
    fi
    case $layout in
    Russian* | *Russian* | ru | rus) echo 'ru' ;;
    *) echo 'en' ;;
    esac
    exit 0
fi

if [[ $wm == niri ]]; then
    # Niri: активную раскладку отдаёт niri msg --json keyboard-layouts;
    # переключаем через switch-layout next.
    if [[ $1 == change ]]; then
        niri msg action switch-layout next
        exit $?
    fi
    layout=$(niri msg --json keyboard-layouts 2>/dev/null |
        jq -r 'if ((.names | type) == "array") and ((.current_idx | type) == "number")
            then (.names[.current_idx] // empty) else empty end' || true)
    if [[ -z $layout ]]; then
        # Резерв, если niri не ответил: старый LED-индикатор.
        led=/sys/class/leds/input4::scrolllock/brightness
        if [[ -r $led ]] && [[ $(<"$led") == "1" ]]; then
            echo 'ru'
        else
            echo 'en'
        fi
        exit 0
    fi
    case $layout in
    Russian* | *Russian* | ru | rus) echo 'ru' ;;
    *) echo 'en' ;;
    esac
    exit 0
fi

if [[ $wm == qtile && "${XDG_SESSION_TYPE:-x11}" == wayland ]]; then
    # Qtile Wayland: set_keymap задаёт порядок раскладок и сбрасывает активную
    # группу в 0. Порядок храним в файле, LED синхронизируем сами (wlroots
    # обновляет его только после следующего нажатия клавиши).
    order_file="${XDG_RUNTIME_DIR:-/tmp}/qtile-keyboard-layout.order"
    led=/sys/class/leds/input4::scrolllock/brightness
    order=$(cat "$order_file" 2>/dev/null || true)
    # Допускаем только два известных порядка: неверные имена set_keymap не
    # проверяет, а код возврата не сигнализирует об ошибке компиляции xkb.
    [[ $order == us,ru || $order == ru,us ]] || order='us,ru'
    first=${order%%,*}
    second=${order#*,}
    led_value=$(cat "$led" 2>/dev/null || true)

    if [[ $1 == change ]]; then
        # Активна вторая раскладка при LED=1, иначе первая; нужна «другая».
        if [[ $led_value == 1 ]]; then
            active=$second
            wanted=$first
        else
            active=$first
            wanted=$second
        fi
        new_order="$wanted,$active"
        # Оба значения — в одном -k: повторный -k перезаписал бы kwargs.
        if ! qtile cmd-obj -o core -f set_keymap \
            -k layout="$new_order" \
            options="grp:alt_shift_toggle,grp_led:scroll"; then
            printf 'keyboard.sh: не удалось сменить раскладку через qtile\n' >&2
            exit 1
        fi
        tmp_file="${order_file}.tmp.$$"
        (
            umask 077
            printf '%s\n' "$new_order" >"$tmp_file"
        ) || exit 1
        mv -f "$tmp_file" "$order_file" || exit 1
        # Группа 0 после set_keymap: выставляем LED в 0 (ошибку игнорируем).
        printf '0' >"$led" 2>/dev/null || true
        exit 0
    fi

    if [[ $led_value == 1 ]]; then
        active=$second
    else
        active=$first
    fi
    case $active in
    ru | rus | Russian*) echo 'ru' ;;
    *) echo 'en' ;;
    esac
    exit 0
fi

if [[ $1 != "change" ]]; then
    if [[ "${XDG_SESSION_TYPE:-x11}" == "wayland" ]]; then
        # посмотреть cat /sys/class/leds/input4::scrolllock/brightness
        led=$(cat /sys/class/leds/input4::scrolllock/brightness)
        if [[ $led == '1' ]]; then
            echo 'ru'
        else
            echo 'en'
        fi
    else
        xkb-switch
    fi
else
    # В Wayland раскладка переключается только Alt+Shift (xkb);
    # xkb-switch управляет лишь X11, поэтому клик по индикатору — no-op.
    if [[ "${XDG_SESSION_TYPE:-x11}" != "wayland" ]]; then
        xkb-switch --next
    fi
fi
