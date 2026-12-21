#!/usr/bin/env bash
# clip-mirror.sh — зеркалит CLIPBOARD -> PRIMARY в X11 и Wayland.
#
# X11: событийный режим через clipnotify + тик раз в T_WAIT секунд
# (самовосстановление, если событие пропущено или X-события отвалились).
# Все блокирующие вызовы под timeout: зависший владелец selection не способен
# остановить цикл навсегда — по таймауту итерация пропускается, а не выходит:
# exit на каждом тике заставлял systemd перезапускать сервис каждые T_WAIT.
# Wayland: wl-paste --watch + wl-copy --primary (событийно, без цикла).
# Зависимости: X11 — clipnotify, xclip, timeout (coreutils), systemd-cat;
#              Wayland — wl-clipboard, systemd-cat.

set -Eeuo pipefail

HERE=$(dirname "$(readlink -f "$0")")

# Пишет все аргументы одной строкой в journald с тегом clip-mirror и
# уровнем warning; код возврата — от systemd-cat, stdout не используется.
# Лог в журнал systemd: journalctl --user -t clip-mirror -f
log() { printf '%s\n' "$*" | systemd-cat -t clip-mirror -p warning; }

# --- Wayland ---
if "$HERE/session-type.sh" wayland; then
    # Проверяет живой сокет $1 (имя WAYLAND_DISPLAY): код 0 — жив, 1 — нет;
    # stdout не используется, аргумент обязателен.
    # Живой ли сокет: wl-paste --watch висит до timeout (rc=124) только при
    # удачном подключении; мёртвый сокет даёт rc=1 сразу.
    wl_live() {
        local rc=0
        timeout 0.3 env WAYLAND_DISPLAY="$1" wl-paste --watch true >/dev/null 2>&1 || rc=$?
        ((rc == 124))
    }

    # Копирует CLIPBOARD из stdin в PRIMARY: данные через mktemp (сохраняет
    # \n и NUL), MIME — первый из wl-paste --list-types; пустой буфер пропускает.
    # Аргументов нет; при неудачном mktemp пишет в лог и выходит с кодом 1.
    mirror() {
        local tmp types type
        tmp=$(mktemp) || {
            log "mktemp не удался"
            exit 1
        }
        cat >"$tmp"
        if [[ -s $tmp ]]; then
            # MIME без xdg-mime: тот дёргает xprop -root _DT_SAVE_MODE,
            # который висит здесь из-за stale /tmp/.X11-unix/X0 без Xwayland.
            # Без конвейера: pipefail + SIGPIPE от head могли отбросить валидный тип.
            types=$(timeout 1 wl-paste --list-types 2>/dev/null || true)
            type=${types%%$'\n'*}
            [[ -n $type ]] || type="text/plain;charset=utf-8"
            wl-copy --primary --type "$type" <"$tmp" || log "wl-copy --primary не удался"
        fi
        rm -f "$tmp"
    }
    export -f log mirror

    # WAYLAND_DISPLAY в окружении systemd может быть stale (прошлая сессия):
    # сначала проверяем текущий, затем берём самый свежий живой сокет.
    if ! wl_live "${WAYLAND_DISPLAY:-}"; then
        live=""
        while IFS= read -r sock; do
            cand=$(basename "$sock")
            if wl_live "$cand"; then
                live="$cand"
                break
            fi
        done < <(find "${XDG_RUNTIME_DIR:-}" -maxdepth 1 -type s \
            -name 'wayland-*' ! -name '*.lock' -printf '%T@ %p\n' 2>/dev/null |
            sort -rn | cut -d' ' -f2-)
        if [[ -z $live ]]; then
            log "нет живого Wayland-сокета — ждём композитор"
            exit 1
        fi
        export WAYLAND_DISPLAY="$live"
    fi

    exec wl-paste --watch bash -c 'mirror'
fi

# --- X11 ---
T_WAIT=30 # макс. пауза между итерациями (событие или тик), сек
T_XCLIP=3 # таймаут на чтение/запись xclip, сек
TMP=""
PRIM=""

# Удаляет $TMP и $PRIM после итерации и обнуляет переменные; аргументов нет,
# код возврата 0 (ошибки rm подавлены).
# Сброс временных файлов после итерации
reset_tmps() {
    rm -f "$TMP" "$PRIM"
    TMP=""
    PRIM=""
}

# На EXIT убивает дочерний clipnotify и удаляет temps $TMP/$PRIM; аргументов
# нет, ошибки подавлены (код 0).
# clipnotify — прямой потомок этого скрипта; при выходе убираем его, иначе зависнет сиротой.
cleanup() {
    pkill -P "$$" clipnotify 2>/dev/null || true
    [[ -n "${TMP:-}" ]] && rm -f "$TMP" 2>/dev/null || true
    [[ -n "${PRIM:-}" ]] && rm -f "$PRIM" 2>/dev/null || true
}
trap cleanup EXIT
trap 'exit 0' INT TERM

while true; do
    # Блокируется до изменения CLIPBOARD; максимум T_WAIT секунд, дальше тик.
    # Тик нужен только чтобы цикл не залипал навечно (X-обрыв, зависший
    # clipnotify): он НЕ зеркалит, иначе зеркало перезаписывает PRIMARY
    # поверх свежих выделений пользователя и дёргает clipmenud каждые 30с.
    # Зеркалит только реальное событие (rc=0).
    # timeout возвращает 124 по тику — это норма: при `set -e` вызов должен
    # быть в условии, иначе скрипт выходит и systemd перезапускает его
    # каждые T_WAIT секунд.
    if ! timeout "$T_WAIT" clipnotify -s clipboard >/dev/null 2>&1; then
        continue
    fi

    TMP="$(mktemp)"
    PRIM="$(mktemp)"

    # Через файл, а не shell-переменную: сохраняются trailing \n и NUL-байты,
    # плюс не упираемся в размер переменной на больших копипастах.
    # Любая неудача чтения (таймаут зависшего владельца или владельца нет)
    # не фатальна: пропускаем итерацию, повтор на следующем тике. exit 1
    # здесь запрещён: рестарт сервиса убивает fork-демона xclip, державшего
    # PRIMARY, и следующий инстанс читает PRIMARY у умирающего владельца —
    # получаем вечный цикл рестартов вместо зеркала.
    if ! timeout "$T_XCLIP" xclip -selection clipboard -o >"$TMP" 2>/dev/null; then
        log "xclip clipboard -o не ответил за ${T_XCLIP}s — повтор на следующем тике"
        reset_tmps
        continue
    fi

    # Пустой CLIPBOARD PRIMARY не затирает.
    if [[ ! -s "$TMP" ]]; then
        reset_tmps
        continue
    fi

    # Сверка с живым PRIMARY, а не с кэшем LAST:
    # выделение текста затирает PRIMARY, и повторный Ctrl+C того же
    # содержимого обязан перезеркалить. Иначе Shift-Ins вставляет stale.
    # Если владельца PRIMARY нет (rc=1), PRIM остаётся пустым — это норма,
    # дальше cmp покажет различие и запишет PRIMARY. Таймаут (rc=124) —
    # другое дело: пропускаем итерацию.
    prim_rc=0
    timeout "$T_XCLIP" xclip -selection primary -o >"$PRIM" 2>/dev/null || prim_rc=$?
    if ((prim_rc == 124)); then
        log "xclip primary -o не ответил за ${T_XCLIP}s — повтор на следующем тике"
        reset_tmps
        continue
    fi

    if cmp -s -- "$PRIM" "$TMP"; then
        reset_tmps
        continue
    fi

    # xclip -i становится владельцем PRIMARY; прежний владелец получает SelectionClear
    # и завершается сам — процессы не копятся. (Сам демон xclip -i живёт до
    # следующей смены владельца — это нормально; timeout контролирует лишь сам вызов.)
    if ! timeout "$T_XCLIP" xclip -selection primary <"$TMP" >/dev/null 2>&1; then
        log "xclip primary -i не смог установить PRIMARY — повтор на следующем тике"
    fi
    reset_tmps
done
