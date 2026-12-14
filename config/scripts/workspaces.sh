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

wm=''
for candidate in qtile i3 openbox; do
    if pgrep -x "$candidate" >/dev/null 2>&1; then
        wm=$candidate
        break
    fi
done

if [[ -z $wm ]]; then
    echo 'Error: unknown window manager'
    exit 2
fi

mode=${1:-}
if (($# != 1)) || [[ $mode != 'change' && $mode != 'move' ]]; then
    echo 'Error: Invalid arguments [ change | move ]'
    exit 2
fi

displays=() # то, что видит пользователь в меню
targets=()  # то, чем переключает WM
current=''

case $wm in
qtile)
    # имена групп: "1: <иконка>", "2: <иконка>" ...
    groups=$(qtile cmd-obj -o root -f get_groups)
    mapfile -t labels < <(jq -r 'keys[]' <<<"$groups" |
        grep -E '^[0-9]+:' | sort -n)
    for label in "${labels[@]}"; do
        displays+=("${label%%:*}")
        targets+=("$label")
    done
    # текущий стол — группа, закреплённая за экраном
    current=$(jq -r 'to_entries[] | select(.value.screen != null) | .key' <<<"$groups" |
        grep -E '^[0-9]+:' | head -1)
    current=${current%%:*}
    ;;
i3)
    # имена столов берём из конфига: "1: <иконка>", "2: <иконка>" ...
    mapfile -t labels < <(grep -E '^set [$]workspace' "$HOME/.config/i3/config" |
        cut -d'"' -f2)
    for label in "${labels[@]}"; do
        displays+=("${label%%:*}")
        targets+=("$label")
    done
    current=$(i3-msg -t get_workspaces | jq -r '.[] | select(.focused) | .name')
    current=${current%%:*}
    ;;
openbox)
    desktops=$(wmctrl -d)
    while read -r index _; do
        displays+=("$((index + 1))")
        targets+=("$index")
    done <<<"$desktops"
    current=$(awk '$2 == "*" { print $1 + 1 }' <<<"$desktops")
    ;;
esac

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

case $wm in
qtile)
    if [[ $mode == 'change' ]]; then
        qtile cmd-obj -o group "$target" -f toscreen
    else
        qtile cmd-obj -o window -f togroup -a "$target" -k switch_group=True || exit 2
    fi
    ;;
i3)
    if [[ $mode == 'change' ]]; then
        i3-msg "workspace \"$target\""
    else
        i3-msg "move container to workspace \"$target\"; workspace \"$target\""
    fi
    ;;
openbox)
    if [[ $mode == 'change' ]]; then
        wmctrl -s "$target"
    else
        wmctrl -r :ACTIVE: -t "$target" || exit 2
        wmctrl -s "$target"
    fi
    ;;
esac
