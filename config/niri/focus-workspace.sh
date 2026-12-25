#!/usr/bin/env bash

#
# циклический перебор непустых/активных именованных столов (Alt+Ctrl+Left/Right/H/L)
#
# Использование: focus-workspace.sh prev|next
#
# prev — предыдущий, next — следующий стол по кругу среди видимых: именованный
# стол под фокусом/активный либо с окнами. Пустые именованные столы и динамический
# #11 (без имени) пропускаются. Порядок — по idx; текущий — is_focused
# (fallback is_active). Аналог Sway prev_on_output/next_on_output,
# Hyprland m-1/m+1, Qtile prev/next_group с skip_empty=True.
#

set -euo pipefail

# Печатает в stderr справку prev|next; аргументов нет, внутри exit 2
# (завершает весь скрипт с кодом 2).
usage() {
    printf 'Использование: %s prev|next\n' "${0##*/}" >&2
}

direction="${1:-}"
if (($# != 1)); then
    usage
    exit 2
fi
case "$direction" in
next | prev) ;;
*)
    usage
    exit 2
    ;;
esac

# Сериализуем чтение состояния и действие: при быстрых нажатиях следующий
# вызов должен видеть результат предыдущего. Доступность flock проверяем,
# чтобы при её отсутствии скрипт работал как раньше (без блокировки).
runtime_dir="${XDG_RUNTIME_DIR:-}"
if [[ -z $runtime_dir || ! -d $runtime_dir || ! -w $runtime_dir ]]; then
    runtime_dir=/tmp
fi
lockfile="$runtime_dir/niri-focus-workspace.lock"
if command -v flock >/dev/null 2>&1; then
    exec {lock_fd}>"$lockfile"
    # Обычно критическая секция ~30-50 мс; 2 с — только защита от зависшего вызова.
    flock -w 2 "$lock_fd" || exit 0
fi

# shellcheck disable=SC2016 # jq-переменные внутри одиночных кавычек
JQ_FILTER='
def truthy($v):
    if $v == null or $v == false then false
    elif ($v | type) == "number" then $v != 0
    elif ($v | type) == "string" then $v != ""
    elif ($v | type) == "array" or ($v | type) == "object" then ($v | length) > 0
    else true end;
def intval($v):
    if ($v | type) == "number" and $v == ($v | floor) then $v else null end;
def idxkey($v):
    if ($v | type) == "boolean" then (if $v then 1 else 0 end)
    else (intval($v) // 255) end;

if ($ws | type) != "array" or ($win | type) != "array" then
    error("focus-workspace.sh: неверный JSON (ожидается список)")
else
    [ $win[] | select(type == "object" and (intval(.workspace_id) != null))
      | intval(.workspace_id) ] as $populated
    | [ $ws[]
        | select(type == "object" and (.name | type) == "string" and .name != "")
        | (intval(.active_window_id) != null) as $has_active_win
        | .id as $wsid
        | (intval($wsid) != null and ($populated | index(intval($wsid))) != null) as $has_windows
        | select(truthy(.is_focused) or truthy(.is_active)
                 or ($use_active and $has_active_win) or $has_windows)
        | {name: .name, focused: truthy(.is_focused), active: truthy(.is_active),
           sortkey: idxkey(.idx)}
      ] | sort_by(.sortkey) as $visible
    | if ($visible | length) < 2 then empty
      else
          ((($visible | map(.focused) | index(true))
            // ($visible | map(.active) | index(true)))) as $pos
        | if $pos == null then empty
          else $visible[($pos + (if $dir == "next" then 1 else -1 end))
                        % ($visible | length)].name
          end
      end
end
'

workspaces_json="$(timeout --kill-after=1 3 niri msg --json workspaces)" || exit 1

# Быстрый путь: active_window_id != null уже означает непустой стол;
# windows запрашиваем только если быстрый путь не дал результата.
target="$(
    jq -nr \
        --arg dir "$direction" \
        --argjson ws "$workspaces_json" \
        --argjson win '[]' \
        --argjson use_active true \
        "$JQ_FILTER"
)" || exit 1

if [[ -z $target ]]; then
    windows_json="$(timeout --kill-after=1 3 niri msg --json windows)" || exit 1
    target="$(
        jq -nr \
            --arg dir "$direction" \
            --argjson ws "$workspaces_json" \
            --argjson win "$windows_json" \
            --argjson use_active false \
            "$JQ_FILTER"
    )" || exit 1
fi

# Пустой target (меньше двух видимых, нет текущего стола) — ничего не фокусируем.
[[ -n $target ]] || exit 0

timeout --kill-after=1 3 niri msg action focus-workspace "$target"
