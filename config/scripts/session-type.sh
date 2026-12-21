#!/usr/bin/env bash

#
# Определение типа активной сессии: x11 или wayland.
#
# Зачем: X11-only сервис clipmenud нельзя пускать в Wayland-сессии — там
# работают qtile-wayland, sway и niri, но X-буфера обмена нет. clip-mirror — один
# юнит на обе сессии, скрипт сам выбирает ветку по типу сессии.
# Один скрипт с аргументом заменяет два прежних is-{x11,wayland}-session.sh.
#
# Почему loginctl: тип сессии берём у logind. В этой системе /proc/<wm>/environ
# читается пустым (1402 NUL-байта), поэтому старая проверка по WAYLAND_DISPLAY
# в environ врёт — всегда давала «X11» и запускала X11-сервисы прямо в Wayland.
# Если logind недоступен, падаем к сокету wayland-* и затем к pgrep WM.
#
# Коды возврата:
#   0 — тип активной сессии совпадает с аргументом
#   1 — тип не совпадает или сессия не определена
#   2 — неверный аргумент (в сообщении usage на stderr)
#

set -u

HERE=$(dirname "$(readlink -f "$0")")
# shellcheck source=wm.sh
source "$HERE/wm.sh"

# Печатает в stderr справку x11|wayland и завершает скрипт с кодом 2;
# аргументов нет.
usage() {
    printf 'Использование: %s x11|wayland\n' "${0##*/}" >&2
    exit 2
}

case ${1-} in
x11 | wayland) want=$1 ;;
*) usage ;;
esac

# 1) Авторитетно: тип активной сессии из logind.
if command -v loginctl >/dev/null 2>&1; then
    sid=$(loginctl show-user "${USER:-$(id -un)}" -p Display --value 2>/dev/null || true)
    if [[ -n $sid ]]; then
        t=$(loginctl show-session "$sid" -p Type --value 2>/dev/null || true)
        if [[ $t == x11 || $t == wayland ]]; then
            [[ $t == "$want" ]]
            exit
        fi
    fi
fi

# 2) Фолбэк: сокет Wayland-композитора.
rt=${XDG_RUNTIME_DIR:-}
if [[ -n $rt ]] && compgen -G "$rt/wayland-*" >/dev/null; then
    [[ $want == wayland ]]
    exit
fi

# 3) Фолбэк: запущен X11-оконный менеджер.
if wm_x11_running; then
    [[ $want == x11 ]]
    exit
fi

exit 1
