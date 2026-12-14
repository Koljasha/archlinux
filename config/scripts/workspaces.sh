#!/usr/bin/env bash

#
# переключение рабочих столов | перемещение на рабочий стол
#
# Использование: workspaces.sh change|move
#
# Список столов берётся у самого WM, переключение — его же средствами:
#   qtile   — группы вида "1: <иконка>" (scratchpad не рабочий стол)
#   i3      — имена из set $workspace* в конфиге
#   openbox — десктопы из wmctrl
#

set -u

HERE=$(dirname "$(readlink -f "$0")")
# shellcheck source=wm.sh
source "$HERE/wm.sh"

wm=$(wm_name) || {
    echo 'Error: unknown window manager'
    exit 2
}

mode=${1:-}
if (($# != 1)) || [[ $mode != 'change' && $mode != 'move' ]]; then
    echo 'Error: Invalid arguments [ change | move ]'
    exit 2
fi

displays=() # то, что видит пользователь в меню
targets=()  # то, чем переключает WM
current=''

while IFS=$'\t' read -r display target is_current; do
    displays+=("$display")
    targets+=("$target")
    if [[ $is_current == 1 ]]; then
        current=$display
    fi
done < <(wm_workspaces)

if ((${#displays[@]} == 0)); then
    echo "Error: workspace list is empty (wm=$wm)"
    exit 2
fi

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
