#!/usr/bin/env bash

#
# переключение рабочих столов | перемещение на рабочий стол
#
# Использование: workspaces.sh change|move|move-prev|move-next
#
# change/move      — выбор стола в меню rofi (прежнее поведение);
# move-prev/next   — перенести активное окно на соседний из 10 именованных
#                    столов по кругу и перевести фокус, без меню.
#
# Список столов и метки — из wm.sh: display с иконкой для меню/-select,
# target — нативный селектор WM; переключение — средствами WM:
#   qtile    — группы "1: <иконка>" (get_groups; scratchpad не стол)
#   i3/sway  — метки из scripts/settings.sh (общий источник)
#   hyprland — метки из settings.sh, target — числовой id 1..10
#   niri     — имена/idx из niri msg --json workspaces (имена дословно)
#   openbox  — десктопы wmctrl, метки из settings.sh
#

set -u

HERE=$(dirname "$(readlink -f "$0")")
# shellcheck source=wm.sh
source "$HERE/wm.sh"

wm=$(wm_name) || {
    echo 'Error: unknown window manager'
    exit 2
}
export WM_NAME="$wm"

mode=${1:-}
if (($# != 1)) || [[ $mode != 'change' && $mode != 'move' &&
    $mode != 'move-prev' && $mode != 'move-next' ]]; then
    echo 'Error: Invalid arguments [ change | move | move-prev | move-next ]'
    exit 2
fi

displays=() # то, что видит пользователь в меню
targets=()  # то, чем переключает WM
current=''
current_index=-1

while IFS=$'\t' read -r display target is_current; do
    displays+=("$display")
    targets+=("$target")
    if [[ $is_current == 1 ]]; then
        current=$display
        current_index=$((${#displays[@]} - 1))
    fi
done < <(wm_workspaces)

if ((${#displays[@]} == 0)); then
    echo "Error: workspace list is empty (wm=$wm)"
    exit 2
fi

# Соседний стол: заворот по кругу, без rofi; переносим активное окно.
case $mode in
move-prev | move-next)
    if ((current_index < 0)); then
        echo "Error: current workspace not found (wm=$wm)"
        exit 1
    fi
    count=${#targets[@]}
    if [[ $mode == move-prev ]]; then
        idx=$(((current_index - 1 + count) % count))
    else
        idx=$(((current_index + 1) % count))
    fi
    wm_workspace_action move "${targets[$idx]}"
    ;;
*)
    options=()
    for display in "${displays[@]}"; do
        options+=("$display\0icon\x1fvideo-display")
    done

    if [[ $mode == 'change' ]]; then
        prompt='Workspaces'
    else
        prompt='Move to Workspaces'
    fi

    rofi_args=(-dmenu -l 3 -p "$prompt")
    [[ -n $current ]] && rofi_args+=(-select "$current")

    choice=$(printf '%b\n' "${options[@]}" | rofi "${rofi_args[@]}" 2>/dev/null)

    [[ -z $choice ]] && exit 0

    target=''
    for i in "${!displays[@]}"; do
        if [[ ${displays[$i]} == "$choice" ]]; then
            target=${targets[$i]}
            break
        fi
    done

    if [[ -z $target ]]; then
        echo "Error: unknown workspace: $choice"
        exit 2
    fi

    wm_workspace_action "$mode" "$target" || exit $?
    ;;
esac
