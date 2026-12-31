#!/usr/bin/env bash
# Шпаргалка клавиш активной WM в rofi. Повторный вызов закрывает открытое окно
# (включая отмену генерации строк), не запуская второй экземпляр.
set -u

runtime_dir="${XDG_RUNTIME_DIR:-$HOME/.cache}"
pid_file="$runtime_dir/wm-cheatsheet.pid"
lock_file="$runtime_dir/wm-cheatsheet.lock"
rows_file=''
child_pid=''
owns_lock=0

# shellcheck disable=SC2329 # вызывается через trap EXIT
cleanup() {
    [[ $owns_lock == 1 ]] || return 0
    if [[ -n $child_pid ]]; then
        kill -TERM "$child_pid" 2>/dev/null || :
    fi
    rm -f -- "$pid_file" "$rows_file"
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
trap 'exit 129' HUP

# Проверить, что PID принадлежит именно нашему экземпляру wrapпера.
valid_wrapper_pid() {
    local pid=$1 comm=''
    [[ $pid =~ ^[0-9]+$ && $pid != "$$" ]] || return 1
    [[ -r "/proc/$pid/comm" ]] || return 1
    IFS= read -r comm <"/proc/$pid/comm" || return 1
    [[ $comm == bash ]] || return 1
    local -a argv=()
    mapfile -d '' -t argv <"/proc/$pid/cmdline" 2>/dev/null || return 1
    [[ " ${argv[*]} " == *wm-cheatsheet.sh* ]]
}

# Повторный вызов: SIGTERM строго в PID первого wrapпера, без pkill/pgrep.
toggle_off() {
    local pid='' i
    for ((i = 0; i < 10; i++)); do
        if [[ -r $pid_file ]]; then
            IFS= read -r pid <"$pid_file" || :
            break
        fi
        sleep 0.05
    done
    if valid_wrapper_pid "$pid"; then
        kill -TERM "$pid" 2>/dev/null || :
    fi
    return 0
}

mkdir -p -- "$runtime_dir" || {
    echo "wm-cheatsheet: нет каталога $runtime_dir" >&2; exit 1
}
exec 9>"$lock_file" || {
    echo "wm-cheatsheet: не открыть $lock_file" >&2; exit 1
}
if ! flock -n 9; then
    toggle_off
    exit 0
fi
owns_lock=1
# PID записывается сразу после захвата блокировки, ещё до генерации строк.
printf '%s\n' "$$" >"$pid_file"

source "$HOME/.config/scripts/wm.sh" || {
    echo "wm-cheatsheet: не загружен wm.sh" >&2; exit 1
}
wm="$(wm_name)" || {
    echo "wm-cheatsheet: не удалось определить WM" >&2; exit 1
}
case "$wm" in
i3) wm_title='i3' ;;
sway) wm_title='Sway' ;;
hyprland) wm_title='Hyprland' ;;
qtile) wm_title='Qtile' ;;
niri) wm_title='Niri' ;;
openbox) wm_title='Openbox' ;;
*) wm_title="$wm" ;;
esac

rows_file="$(mktemp "${runtime_dir}/wm-cheatsheet.XXXXXX")" || {
    echo "wm-cheatsheet: не создать временный файл" >&2
    exit 1
}
PYTHONPATH="$HOME/.config/scripts" python3 -B -m wm_cheatsheet --wm "$wm" --format rofi >"$rows_file" &
child_pid=$!
if ! wait "$child_pid"; then
    echo "wm-cheatsheet: не удалось собрать клавиши для $wm" >&2
    exit 1
fi
child_pid=''

rofi -dmenu -i -no-custom -markup-rows \
    -theme "$HOME/.config/rofi/cheatsheet.rasi" \
    -p "Клавиши $wm_title: " \
    -mesg '<b>W</b>=Super  <b>A</b>=Alt  <b>C</b>=Ctrl  <b>S</b>=Shift  ·  <b>Esc</b> — закрыть' \
    -l 25 <"$rows_file" >/dev/null 2>&1 &
child_pid=$!
wait "$child_pid" || :
child_pid=''
# Небольшая пауза против click-through при повторном клике по панели.
sleep 0.2
exit 0
