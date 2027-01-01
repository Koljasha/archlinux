#!/usr/bin/env bash

#
# Автозапуск для sway: тонкая обёртка над общим скриптом.
# WM_NAME и бэкенд определяются в ~/.config/scripts/autostart.sh.
#

# Слушатель новых окон в активном каскаде: один экземпляр на сессию
# (flock в wm_cascade/ipc.py отсекает дубли при reload).
setsid "$HOME/.config/scripts/wm-cascade.sh" listen sway </dev/null >/dev/null 2>&1 &

exec "$HOME/.config/scripts/autostart.sh" sway
