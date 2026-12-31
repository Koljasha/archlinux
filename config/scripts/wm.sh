#!/usr/bin/env bash

#
# WM-адаптер: единая точка, где перечислены WM и их команды.
# Только для source; не запускать как отдельный скрипт.
#
# Поддерживаемые WM: qtile, i3, openbox, sway, hyprland, niri.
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
WM_ORDER=(qtile i3 openbox sway hyprland niri)
declare -A WM_PROC=([qtile]=qtile [i3]=i3 [openbox]=openbox [sway]=sway [hyprland]=Hyprland [niri]=niri)
declare -A WM_BACKENDS=([qtile]="x11 wayland" [i3]=x11 [openbox]=x11 [sway]=wayland [hyprland]=wayland [niri]=wayland)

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

# Печатает имена работающих процессов WM одним вызовом pgrep: alternation
# вместе с -x означает точное совпадение comm с любым из перечисленных имён.
_wm_running_procs() {
    local pattern=''
    local wm
    for wm in "${WM_ORDER[@]}"; do
        [[ -n $pattern ]] && pattern+='|'
        pattern+="${WM_PROC[$wm]}"
    done
    local _ proc
    while read -r _ proc; do
        printf '%s\n' "$proc"
    done < <(pgrep -l -u "$UID" -x "$pattern" 2>/dev/null)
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
    local -a running=()
    local proc
    local found=''
    mapfile -t running < <(_wm_running_procs)
    for wm in "${WM_ORDER[@]}"; do
        for proc in "${running[@]}"; do
            if [[ $proc == "${WM_PROC[$wm]}" ]]; then
                found=$wm
                break 2
            fi
        done
    done
    [[ -n $found ]] || return 1
    printf '%s\n' "$found"
}

# Запущен ли X11-WM этого пользователя (для fallback session-type.sh).
wm_x11_running() {
    local wm proc
    local -a running=()
    mapfile -t running < <(_wm_running_procs)
    for wm in "${WM_ORDER[@]}"; do
        [[ " ${WM_BACKENDS[$wm]} " == *" x11 "* ]] || continue
        for proc in "${running[@]}"; do
            [[ $proc == "${WM_PROC[$wm]}" ]] && return 0
        done
    done
    return 1
}

# Выход из WM: qtile shutdown, i3 exit, openbox --exit, sway exit,
# hyprland — hyprctl dispatch 'hl.dsp.exit()' (Lua-диспетчер 0.57.2),
# niri — niri msg action quit --skip-confirmation (без запроса подтверждения).
wm_exit() {
    local wm
    wm=$(wm_name) || return 1
    case $wm in
    qtile) qtile cmd-obj -o cmd -f shutdown ;;
    i3) i3-msg "exit" ;;
    openbox) openbox --exit ;;
    sway) swaymsg exit ;;
    hyprland) hyprctl dispatch 'hl.dsp.exit()' ;;
    niri) niri msg action quit --skip-confirmation ;;
    *) return 1 ;;
    esac
}

# Печатает метки столов 1..10 по строке на стол из общего источника.
_wm_workspace_labels() {
    grep -E '^set [$]workspace' "$HOME/.config/scripts/settings.sh" |
        cut -d'"' -f2
}

# Печатает столы строками display<TAB>target<TAB>is_current (0/1).
# display — метка с иконкой для меню (rofi, -select) во всех WM; target —
# нативный селектор для wm_workspace_action:
#   qtile    — имя группы «N: <иконка>» (get_groups) без завершающего пробела;
#   i3/sway  — метка из scripts/settings.sh (как и target);
#   hyprland — метка из settings.sh, target — числовой id 1..10;
#   openbox  — метка из settings.sh (фолбэк — номер), target — индекс
#              wmctrl -d; is_current сравнивает номер стола (idx + 1);
#   niri     — только 10 именованных столов из niri msg --json workspaces
#              дословно (включая завершающие пробелы меток); безымянный
#              динамический стол (#11) игнорируется; display == target.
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
            printf '%s\t%s\t%s\n' "$label" "$label" "$flag"
        done
        ;;
    i3)
        local labels label current flag
        mapfile -t labels < <(_wm_workspace_labels)
        current=$(i3-msg -t get_workspaces |
            jq -r '.[] | select(.focused) | .name' || true)
        current=${current%%:*}
        for label in "${labels[@]}"; do
            flag=0
            if [[ -n $current && ${label%%:*} == "$current" ]]; then
                flag=1
            fi
            printf '%s\t%s\t%s\n' "$label" "$label" "$flag"
        done
        ;;
    sway)
        local labels label current flag
        mapfile -t labels < <(_wm_workspace_labels)
        current=$(swaymsg -t get_workspaces |
            jq -r '.[] | select(.focused) | .name' || true)
        current=${current%%:*}
        for label in "${labels[@]}"; do
            flag=0
            if [[ -n $current && ${label%%:*} == "$current" ]]; then
                flag=1
            fi
            printf '%s\t%s\t%s\n' "$label" "$label" "$flag"
        done
        ;;
    hyprland)
        local info num label current flag
        local -a labels=()
        mapfile -t labels < <(_wm_workspace_labels)
        info=$(hyprctl activeworkspace -j 2>/dev/null) || return 1
        current=$(jq -r '.name // empty' <<<"$info" | grep -oE '^[0-9]+' || true)
        [[ -n $current ]] || current=$(jq -r '.id // empty' <<<"$info" | grep -oE '^[0-9]+' || true)
        for num in 1 2 3 4 5 6 7 8 9 10; do
            label=${labels[$((num - 1))]-}
            flag=0
            [[ -n $current && $num == "$current" ]] && flag=1
            printf '%s\t%s\t%s\n' "$label" "$num" "$flag"
        done
        ;;
    openbox)
        local desktops index current idx flag label
        local -a indices=() labels=()
        mapfile -t labels < <(_wm_workspace_labels)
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
            label=${labels[$idx]-}
            [[ -n $label ]] || label=$((idx + 1))
            printf '%s\t%s\t%s\n' "$label" "$idx" "$flag"
        done
        ;;
    niri)
        local info
        info=$(niri msg --json workspaces 2>/dev/null) || return 1
        # Пустой или битой JSON считаем ошибкой, а не пустым списком столов.
        [[ -n $info ]] || return 1
        jq -e 'type == "array" and (map(select((.name // "") != "")) | length) > 0' \
            <<<"$info" >/dev/null 2>&1 || return 1
        # Имена из конфига niri печатаем дословно (в метках есть завершающие
        # пробелы); безымянный динамический стол (#11) в меню не попадает.
        # Порядок — по idx, текущий — по is_focused; display == target.
        jq -r 'map(select((.name // "") != "")) | sort_by(.idx)[] |
            .name as $v |
            [$v, $v, (if (.is_focused // false) then "1" else "0" end)] | @tsv' <<<"$info"
        ;;
    esac
}

# Действие над столом: wm_workspace_action change|move <target>.
# change — перейти, move — перенести активное окно; rc2 — ошибка операции
# (qtile/openbox; у i3/sway — код i3-msg/swaymsg, у niri — niri msg action).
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
    sway)
        if [[ $mode == change ]]; then
            swaymsg "workspace \"$target\""
        else
            swaymsg "move container to workspace \"$target\"; workspace \"$target\""
        fi
        ;;
    hyprland)
        # 0.57.2 с Lua-конфигом: только hl.dsp.* (старые workspace/
        # movetoworkspace не сработают). target — номер 1..10 из wm_workspaces.
        # Экранируем кавычки/бэкслеши, если target — имя стола.
        local ws=${target//\\/\\\\}
        ws=${ws//\'/\\\'}
        if [[ $mode == change ]]; then
            hyprctl dispatch "hl.dsp.focus({ workspace = '$ws' })"
        else
            hyprctl dispatch "hl.dsp.window.move({ workspace = '$ws' })" || return 2
            hyprctl dispatch "hl.dsp.focus({ workspace = '$ws' })"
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
    niri)
        # target — имя стола (или idx) из wm_workspaces; перенос окна
        # не требует отдельного перехода: фокус следует за окном.
        if [[ $mode == change ]]; then
            niri msg action focus-workspace "$target"
        else
            niri msg action move-window-to-workspace "$target"
        fi
        ;;
    *) return 1 ;;
    esac
}

# Ставит обои <file> с режимом <mode> (по умолчанию fill).
# qtile — IPC; sway/hyprland/niri — меняем swaybg этого пользователя; остальные — rc1.
# Для картинки swaybg поддерживает stretch|fit|fill|center|tile (solid_color —
# только заливка цветом). Любая ошибка — rc1, чтобы setbg.sh прервался.
wm_set_wallpaper() {
    local file=${1-}
    local mode=${2:-fill}
    local wm
    local i
    local pid
    local gone
    [[ -n $file ]] || return 1
    wm=$(wm_name) || return 1
    case $wm in
    qtile) qtile cmd-obj -o screen -f set_wallpaper -a "$file" "$mode" ;;
    sway | hyprland | niri)
        [[ -f $file && -r $file ]] || {
            printf 'wm.sh: файл обоев недоступен: %s\n' "$file" >&2
            return 1
        }
        case $mode in
        stretch | fit | fill | center | tile) ;;
        *)
            printf 'wm.sh: неизвестный режим swaybg: %s\n' "$mode" >&2
            return 1
            ;;
        esac
        command -v swaybg >/dev/null 2>&1 || {
            printf 'wm.sh: swaybg не найден в PATH\n' >&2
            return 1
        }
        # Старый swaybg этого пользователя мешает новому процессу: ждём
        # ограниченное время, чтобы не завести второй экземпляр.
        pkill -u "$UID" -x swaybg 2>/dev/null || true
        gone=1
        for ((i = 0; i < 20; i++)); do
            if ! pgrep -u "$UID" -x swaybg >/dev/null 2>&1; then
                gone=0
                break
            fi
            sleep 0.05
        done
        if ((gone)); then
            printf 'wm.sh: swaybg не завершился за 1 секунду\n' >&2
            return 1
        fi
        swaybg -i "$file" -m "$mode" >/tmp/swaybg.log 2>&1 &
        pid=$!
        sleep 0.15
        if ! kill -0 "$pid" 2>/dev/null; then
            printf 'wm.sh: swaybg не запустился, лог: /tmp/swaybg.log\n' >&2
            return 1
        fi
        return 0
        ;;
    *) return 1 ;;
    esac
}

# Переключает «показать рабочий стол» (свернуть все окна); только openbox.
# только openbox; qtile/sway/hyprland/niri — rc1 (см. проверку ниже).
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

# Вид панели: qtile (встроенный бар), polybar (i3, openbox),
# waybar (sway, hyprland, niri).
wm_bar_kind() {
    local wm
    wm=$(wm_name) || return 1
    case $wm in
    qtile) printf '%s\n' qtile ;;
    i3 | openbox) printf '%s\n' polybar ;;
    sway | hyprland | niri) printf '%s\n' waybar ;;
    *) return 1 ;;
    esac
}

# Конфиг waybar для текущей WM: у sway, hyprland и niri свои точки входа.
_wm_waybar_config() {
    local wm
    wm=$(wm_name) || return 1
    case $wm in
    sway) printf '%s\n' "$HOME/.config/waybar/config-sway" ;;
    hyprland) printf '%s\n' "$HOME/.config/waybar/config-hyprland" ;;
    niri) printf '%s\n' "$HOME/.config/waybar/config-niri" ;;
    *) return 1 ;;
    esac
}

# Общий запуск waybar (sway/hyprland/niri): вотчеры taskbar/wsbar и (у niri)
# layout_watch стартуют параллельно; затем ждутся маркеры готовности, и только
# после этого поднимается waybar. Защита от дубля waybar — общая.
_wm_waybar_launch() {
    local config
    local wm
    wm=$(wm_name) || return 1
    config=$(_wm_waybar_config) || return 1

    # Маркеры готовности (watch.pid пишется после начального снимка вотчера).
    # Пути считаем заранее, чтобы запустить все вотчеры до ожидания.
    local watch_dir ws_dir lw_dir
    if [[ -n ${XDG_RUNTIME_DIR-} ]]; then
        watch_dir="${XDG_RUNTIME_DIR}/waybar-taskbar"
        ws_dir="${XDG_RUNTIME_DIR}/waybar-wsbar"
        lw_dir="${XDG_RUNTIME_DIR}/niri-layout-watch"
    else
        watch_dir="${XDG_CACHE_HOME:-$HOME/.cache}/waybar-taskbar"
        ws_dir="${XDG_CACHE_HOME:-$HOME/.cache}/waybar-wsbar"
        lw_dir="${XDG_CACHE_HOME:-$HOME/.cache}/niri-layout-watch"
    fi

    local have_taskbar=0
    local have_wsbar=0
    local have_layout=0
    local i

    # Custom-таскбар: watcher до waybar, отдельно от вызывающего процесса;
    # flock внутри taskbar.py защищает от дублей. Если скрипта нет — waybar
    # стартует как обычно. Явный TASKBAR_BACKEND=$wm защищает от устаревших
    # socket-переменных/WM_NAME вызывающего процесса (например, stale SWAYSOCK под Niri).
    if [[ -x "$HOME/.config/waybar/taskbar.py" ]]; then
        have_taskbar=1
        TASKBAR_BACKEND="$wm" setsid nohup "$HOME/.config/waybar/taskbar.py" watch \
            </dev/null >>/tmp/waybar-taskbar.log 2>&1 &
    fi
    # Столы sway/hyprland/niri: watcher wsbar до waybar; flock внутри wsbar.py
    # защищает от дублей. Явный WSBAR_BACKEND=$wm — защита от устаревшего env.
    if [[ -x "$HOME/.config/waybar/wsbar.py" ]]; then
        have_wsbar=1
        WSBAR_BACKEND="$wm" setsid nohup "$HOME/.config/waybar/wsbar.py" watch \
            </dev/null >>/tmp/waybar-wsbar.log 2>&1 &
    fi
    # Niri: динамические ширины колонок (не зависит от Waybar; flock внутри
    # layout_watch.py защищает от дублей; W-r вотчер не перезапускает,
    # чистый рестарт вотчера — по W-C-r).
    if [[ $wm == niri && -x "$HOME/.config/niri/layout_watch.py" ]]; then
        have_layout=1
        setsid nohup "$HOME/.config/niri/layout_watch.py" watch \
            </dev/null >>/tmp/niri-layout-watch.log 2>&1 &
    fi

    # Ждём маркеры вотчеров: лимиты — 5 с (100×0.05) для taskbar/wsbar и 1 с
    # (20×0.05) для layout_watch. Сигналы модулей идут только после
    # SigCgt-guard (сигнал до обработчика убил бы свежий waybar); у niri
    # сигнал 10 (раскладка) шлёт layout.sh, транспорт по сокетам быстрый.
    if ((have_taskbar)); then
        for ((i = 0; i < 100; i++)); do
            [[ -e ${watch_dir}/watch.pid ]] && break
            sleep 0.05
        done
    fi
    if ((have_wsbar)); then
        for ((i = 0; i < 100; i++)); do
            [[ -e ${ws_dir}/watch.pid ]] && break
            sleep 0.05
        done
    fi
    if ((have_layout)); then
        for ((i = 0; i < 20; i++)); do
            [[ -e ${lw_dir}/watch.pid ]] && break
            sleep 0.05
        done
    fi

    if ! pgrep -u "$UID" -x waybar >/dev/null 2>&1; then
        setsid nohup waybar -c "$config" >/tmp/waybar.log 2>&1 </dev/null &
    fi
}

# Запускает панель/док в фоне: polybar для i3/openbox, waybar для sway/hyprland/niri,
# для qtile — no-op. Защита от дубля — только у waybar; рестарт по W-r —
# в wm_bar_restart (без повторного запуска plank).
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
    sway | hyprland | niri) _wm_waybar_launch ;;
    *) return 1 ;;
    esac
    return 0
}

# Перезапускает панель (W-r; вотчер Niri рестартует отдельно по W-C-r)
# в текущей WM: polybar (i3, openbox) — через IPC
# либо повторный запуск polybar.sh; waybar (sway, hyprland, niri) — kill + ожидание
# до 1 с и _wm_waybar_launch (если панели не было — просто запуск). У qtile бар
# живёт в процессе WM: no-op, W-r там не биндится.
wm_bar_restart() {
    local wm
    local i
    local gone
    wm=$(wm_name) || return 1
    case $wm in
    qtile) return 0 ;;
    i3 | openbox)
        if pgrep -u "$UID" -x polybar >/dev/null 2>&1; then
            # IPC включён в polybar/base.ini; рестарт не трогает plank.
            if polybar-msg cmd restart >/dev/null 2>&1; then
                return 0
            fi
        fi
        # Панели нет или IPC недоступен: polybar.sh сам завершает старые
        # экземпляры. Не зовём wm_bar_start — он запустил бы лишний plank.
        "$HOME/.config/polybar/polybar.sh" "$wm" &
        return 0
        ;;
    sway | hyprland | niri)
        if pgrep -u "$UID" -x waybar >/dev/null 2>&1; then
            pkill -u "$UID" -x waybar 2>/dev/null || true
            gone=1
            for ((i = 0; i < 20; i++)); do
                if ! pgrep -u "$UID" -x waybar >/dev/null 2>&1; then
                    gone=0
                    break
                fi
                sleep 0.05
            done
            if ((gone)); then
                printf 'wm.sh: waybar не завершился за 1 секунду\n' >&2
                return 1
            fi
        fi
        # _wm_waybar_launch поднимет вотчеры (если нет) и waybar с конфигом WM;
        # его pgrep-гард не допускает дубля, лог — /tmp/waybar.log.
        _wm_waybar_launch
        ;;
    *) return 1 ;;
    esac
}

# Обновляет виджет обновлений: qtile checkupdates force_update, polybar restart,
# waybar — сигнал SIGRTMIN+8 (signal: 8 в custom/updates). В фолбэке ждём
# завершения старого waybar, иначе новый не стартует из-за дубля.
wm_bar_refresh_updates() {
    local wm
    local sig
    local i
    local gone
    local config
    wm=$(wm_name) || return 1
    case $wm in
    qtile) qtile cmd-obj -o widget checkupdates -f force_update ;;
    i3 | openbox) polybar-msg cmd restart ;;
    sway | hyprland | niri)
        config=$(_wm_waybar_config) || return 1
        sig=$(kill -l RTMIN+8 2>/dev/null) || sig=42
        if pgrep -u "$UID" -x waybar >/dev/null 2>&1; then
            if pkill -u "$UID" -x -"$sig" waybar 2>/dev/null; then
                return 0
            fi
            pkill -u "$UID" -x waybar 2>/dev/null || true
            gone=1
            for ((i = 0; i < 20; i++)); do
                if ! pgrep -u "$UID" -x waybar >/dev/null 2>&1; then
                    gone=0
                    break
                fi
                sleep 0.05
            done
            if ((gone)); then
                printf 'wm.sh: waybar не завершился за 1 секунду\n' >&2
                return 1
            fi
            # Прямой запуск вместо wm_bar_start: тот ещё раз вызвал бы pgrep
            # и мог увидеть умирающий процесс.
            waybar -c "$config" >/tmp/waybar.log 2>&1 &
        fi
        ;;
    *) return 1 ;;
    esac
}
