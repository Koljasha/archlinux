#!/usr/bin/env bash
# clip-mirror-wayland.sh — зеркалит CLIPBOARD -> PRIMARY в Wayland.
# X11-аналог: clip-mirror.sh (clipnotify + xclip).
# Зависимости: wl-clipboard, coreutils, systemd-cat.

set -Eeuo pipefail

log() { printf '%s\n' "$*" | systemd-cat -t clip-mirror-wayland -p warning; }

# wl-paste --watch вызывает команду на каждое изменение CLIPBOARD, содержимое
# приходит на stdin. Пишем через временный файл: сохраняются хвостовые \n и
# бинарные данные. Пустой CLIPBOARD PRIMARY не затирает (как в X11-версии).
mirror() {
    local tmp
    tmp=$(mktemp) || {
        log "mktemp не удался"
        exit 1
    }
    cat >"$tmp"
    if [[ -s $tmp ]]; then
        wl-copy --primary <"$tmp" || log "wl-copy --primary не удался"
    fi
    rm -f "$tmp"
}
export -f mirror

exec wl-paste --watch bash -c 'mirror'
