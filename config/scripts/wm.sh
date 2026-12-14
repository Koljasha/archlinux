#!/usr/bin/env bash

#
# WM-адаптер: единая точка, где перечислены WM и их команды.
# Только для source; не запускать как отдельный скрипт.
#
# Добавление новой WM:
#   1) строки в WM_ORDER, WM_PROC, WM_BACKENDS;
#   2) ветки в функциях-возможностях (case $wm) ниже;
#   3) конфиг в ~/.config/<wm>/ и wrapper autostart.sh.
#
# Контракт: функции не делают exit; stdout — только данные по описанию;
# коды возврата: 0 — успех, 1 — WM не определён/не поддерживает, 2 — ошибка
# аргумента/операции. Переопределение WM для тестов/дочерних процессов:
# WM_NAME=<wm>.
#

# Порядок детекции WM и соответствие «id → процесс, бэкенды».
WM_ORDER=(qtile i3 openbox)
declare -A WM_PROC=([qtile]=qtile [i3]=i3 [openbox]=openbox)
declare -A WM_BACKENDS=([qtile]="x11 wayland" [i3]=x11 [openbox]=x11)

# Печатает список поддерживаемых WM через пробел (для сообщений об ошибках).
wm_list() {
    printf '%s\n' "${WM_ORDER[*]}"
}

# Проверяет, поддерживается ли WM <wm>: rc0 — да, rc1 — нет.
wm_supported() {
    local wm=${1-}
    [[ -n $wm ]] || return 1
    [[ -n ${WM_PROC[$wm]-} ]]
}

# Печатает бэкенды WM <wm> через пробел: x11, wayland или x11 wayland.
wm_backends() {
    local wm=${1-}
    [[ -n $wm ]] || return 1
    [[ -n ${WM_BACKENDS[$wm]-} ]] || return 1
    printf '%s\n' "${WM_BACKENDS[$wm]}"
}

# Определяет активную WM: WM_NAME (override) или первый процесс из WM_ORDER.
# Печатает id WM; rc1 — WM не найден или override не поддерживается.
wm_name() {
    local wm
    if [[ -v WM_NAME ]]; then
        wm_supported "$WM_NAME" || return 1
        printf '%s\n' "$WM_NAME"
        return 0
    fi
    for wm in "${WM_ORDER[@]}"; do
        if pgrep -u "$UID" -x "${WM_PROC[$wm]}" >/dev/null 2>&1; then
            printf '%s\n' "$wm"
            return 0
        fi
    done
    return 1
}

# Запущен ли X11-WM этого пользователя (для fallback session-type.sh).
wm_x11_running() {
    local wm
    for wm in "${WM_ORDER[@]}"; do
        if pgrep -u "$UID" -x "${WM_PROC[$wm]}" >/dev/null 2>&1; then
            if [[ " ${WM_BACKENDS[$wm]} " == *" x11 "* ]]; then
                return 0
            fi
        fi
    done
    return 1
}

# Выход из WM: qtile shutdown, i3 exit, openbox --exit.
wm_exit() {
    local wm
    wm=$(wm_name) || return 1
    case $wm in
    qtile) qtile cmd-obj -o cmd -f shutdown ;;
    i3) i3-msg "exit" ;;
    openbox) openbox --exit ;;
    *) return 1 ;;
    esac
}

# Печатает список столов строками display<TAB>target<TAB>is_current (0/1).
# qtile — группы «N:…», i3 — метки из конфига, openbox — wmctrl -d.
wm_workspaces() {
    local wm
    wm=$(wm_name) || return 1
    case $wm in
    qtile)
        local groups labels label current flag
        groups=$(qtile cmd-obj -o root -f get_groups) || return 1
        mapfile -t labels < <(jq -r 'keys[]' <<<"$groups" |
            grep -E '^[0-9]+:' | sort -n)
        current=$(jq -r 'to_entries[] | select(.value.screen != null) | .key' <<<"$groups" |
            grep -E '^[0-9]+:' | head -1 || true)
        current=${current%%:*}
        for label in "${labels[@]}"; do
            flag=0
            if [[ -n $current && ${label%%:*} == "$current" ]]; then
                flag=1
            fi
            printf '%s\t%s\t%s\n' "${label%%:*}" "$label" "$flag"
        done
        ;;
    i3)
        local labels label current flag
        mapfile -t labels < <(grep -E '^set [$]workspace' "$HOME/.config/i3/config" |
            cut -d'"' -f2)
        current=$(i3-msg -t get_workspaces |
            jq -r '.[] | select(.focused) | .name' || true)
        current=${current%%:*}
        for label in "${labels[@]}"; do
            flag=0
            if [[ -n $current && ${label%%:*} == "$current" ]]; then
                flag=1
            fi
            printf '%s\t%s\t%s\n' "${label%%:*}" "$label" "$flag"
        done
        ;;
    openbox)
        local desktops index current idx flag
        local -a indices=()
        desktops=$(wmctrl -d) || return 1
        while read -r index _; do
            [[ $index =~ ^[0-9]+$ ]] || continue
            indices+=("$index")
        done <<<"$desktops"
        current=$(awk '$2 == "*" { print $1 + 1 }' <<<"$desktops" || true)
        for idx in "${indices[@]}"; do
            flag=0
            if [[ $current == "$((idx + 1))" ]]; then
                flag=1
            fi
            printf '%s\t%s\t%s\n' "$((idx + 1))" "$idx" "$flag"
        done
        ;;
    esac
}

# Действие над столом: wm_workspace_action change|move <target>.
# change — перейти, move — перенести активное окно; rc2 — ошибка операции
# (qtile/openbox; у i3 — код i3-msg).
wm_workspace_action() {
    local mode=${1-}
    local target=${2-}
    local wm
    case $mode in
    change | move) ;;
    *) return 2 ;;
    esac
    wm=$(wm_name) || return 1
    case $wm in
    qtile)
        if [[ $mode == change ]]; then
            qtile cmd-obj -o group "$target" -f toscreen
        else
            qtile cmd-obj -o window -f togroup -a "$target" -k switch_group=True || return 2
        fi
        ;;
    i3)
        if [[ $mode == change ]]; then
            i3-msg "workspace \"$target\""
        else
            i3-msg "move container to workspace \"$target\"; workspace \"$target\""
        fi
        ;;
    openbox)
        if [[ $mode == change ]]; then
            wmctrl -s "$target"
        else
            wmctrl -r :ACTIVE: -t "$target" || return 2
            wmctrl -s "$target"
        fi
        ;;
    *) return 1 ;;
    esac
}

# Ставит обои <file> с режимом <mode> (по умолчанию fill); только qtile.
wm_set_wallpaper() {
    local file=${1-}
    local mode=${2:-fill}
    local wm
    [[ -n $file ]] || return 1
    wm=$(wm_name) || return 1
    [[ $wm == qtile ]] || return 1
    qtile cmd-obj -o screen -f set_wallpaper -a "$file" "$mode"
}

# Переключает «показать рабочий стол» (свернуть все окна); только openbox.
wm_show_desktop() {
    local wm
    local status
    wm=$(wm_name) || return 1
    [[ $wm == openbox ]] || return 1

    status=$(wmctrl -m | grep "showing the desktop" | awk -F ": " '{ print $2 }')
    if [[ $status == "OFF" ]]; then
        wmctrl -k on
    else
        wmctrl -k off
    fi
}

# Вид панели: qtile (встроенный бар) или polybar (i3, openbox).
wm_bar_kind() {
    local wm
    wm=$(wm_name) || return 1
    case $wm in
    qtile) printf '%s\n' qtile ;;
    i3 | openbox) printf '%s\n' polybar ;;
    *) return 1 ;;
    esac
}

# Запускает панель/док в фоне: polybar для i3/openbox, для qtile — no-op.
wm_bar_start() {
    local wm
    wm=$(wm_name) || return 1
    case $wm in
    qtile) return 0 ;;
    i3) ~/.config/polybar/polybar.sh i3 & ;;
    openbox)
        ~/.config/polybar/polybar.sh openbox &
        plank &
        ;;
    *) return 1 ;;
    esac
    return 0
}

# Обновляет виджет обновлений: qtile checkupdates force_update, polybar restart.
wm_bar_refresh_updates() {
    local wm
    wm=$(wm_name) || return 1
    case $wm in
    qtile) qtile cmd-obj -o widget checkupdates -f force_update ;;
    i3 | openbox) polybar-msg cmd restart ;;
    *) return 1 ;;
    esac
}
