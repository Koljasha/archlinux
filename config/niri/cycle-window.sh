#!/usr/bin/env bash

#
# циклический перебор окон активного стола (Alt+Tab)
#
# Использование: cycle-window.sh next|prev
#
# next — следующее окно по кругу (1-2-3-4-1), prev — предыдущее (4-3-2-1).
# Порядок: тайловые окна по позиции в scrolling-раскладке, затем плавающие
# по id. Текущее окно — из is_focused в списке окон (фолбэк — workspaces).
#

set -euo pipefail

# Печатает в stderr справку next|prev; аргументов нет, код 0
# (вызывающий сам завершается с кодом 2).
usage() {
    printf 'Использование: %s next|prev\n' "${0##*/}" >&2
}

direction="${1:-}"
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
lockfile="$runtime_dir/niri-cycle-window.lock"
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
def num($v):
    if ($v | type) == "number" then $v else 0 end;
def helper($w):
    ((($w.title // "") | tostring | ascii_downcase | startswith("ueberzugpp_"))
     or (($w.app_id // "") | tostring | ascii_downcase | startswith("ueberzugpp_")));
def order_key($w):
    ($w.layout // {}) as $layout
    | ($layout.pos_in_scrolling_layout // null) as $pos
    | if (truthy($w.is_floating) or ($pos | type) != "array" or ($pos | length) < 2)
        then [1, 0, 0, ($w.id // 0)]
        else [0, num($pos[0]), num($pos[1]), ($w.id // 0)]
      end;
def pick($wins; $active_ws; $current):
    [ $wins[]
      | select(type == "object" and .workspace_id == $active_ws and (helper(.) | not)) ]
    | sort_by(order_key(.)) as $candidates
    | ($candidates | map(.id)) as $ids
    | if ($ids | length) <= 1 then empty
      else
        (if ($ids | index($current)) == null
           then ($candidates | map(select(truthy(.is_focused)) | .id) | .[0])
           else $current end) as $cur
        | if ($ids | index($cur)) != null then
            ($ids | index($cur)) as $idx
            | $ids[($idx + (if $dir == "next" then 1 else -1 end)) % ($ids | length)]
          else
            (if $dir == "next" then $ids[0] else $ids[-1] end)
          end
      end;
input as $wins
| if ($wins | type) != "array" or ($ws != null and ($ws | type) != "array") then
    error("cycle-window.sh: неверный JSON (ожидается список)")
  else
    [ $wins[] | select(type == "object" and truthy(.is_focused)) ] as $focused
    | if ($focused | length) > 0 then
        pick($wins; $focused[0].workspace_id; $focused[0].id)
      elif $ws == null then
        "FALLBACK"
      else
        ([ $ws[] | select(type == "object" and truthy(.is_focused)) | .id ] | .[0]) as $active_ws
        | if $active_ws == null then empty else pick($wins; $active_ws; null) end
      end
  end
'

windows_json="$(timeout --kill-after=1 3 niri msg --json windows)" || exit 1
target="$(printf '%s' "$windows_json" | jq -nr --arg dir "$direction" --argjson ws null "$JQ_FILTER")" || exit 1

# Нет фокусного окна: активный стол берём из workspaces (как раньше).
if [[ $target == FALLBACK ]]; then
    workspaces_json="$(timeout --kill-after=1 3 niri msg --json workspaces)" || exit 1
    target="$(
        printf '%s' "$windows_json" |
            jq -nr --arg dir "$direction" --argjson ws "$workspaces_json" "$JQ_FILTER"
    )" || exit 1
fi

# Пустой target (одно окно, нет окон, нет активного стола) — ничего не фокусируем.
[[ -n $target ]] || exit 0

timeout --kill-after=1 3 niri msg action focus-window --id "$target"
