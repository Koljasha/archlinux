#!/usr/bin/env bash

#
# Проверка: активна ли Wayland-сессия (зеркало is-x11-session.sh).
#
# Нужна для Wayland-only сервисов (clip-mirror-wayland).
#
# 0 — Wayland
# 1 — X11 или сессия не определена
#

set -u

# 1) Авторитетно: тип активной сессии из logind.
sid=$(loginctl show-user "$USER" -p Display --value 2>/dev/null)
if [[ -n ${sid:-} ]]; then
    t=$(loginctl show-session "$sid" -p Type --value 2>/dev/null)
    [[ $t == wayland ]]
    exit
fi

# 2) Фолбэк: сокет Wayland-композитора.
rt=${XDG_RUNTIME_DIR:-}
[[ -n $rt ]] && compgen -G "$rt/wayland-*" >/dev/null
