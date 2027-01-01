#!/usr/bin/env bash

# Общая логика — ~/.config/scripts/autostart.sh

# Слушатель новых окон в активном каскаде: один экземпляр на сессию
# (flock в wm_cascade/ipc.py отсекает дубли при reload).
setsid "$HOME"/.config/scripts/wm-cascade.sh listen i3 </dev/null >/dev/null 2>&1 &

exec "$HOME"/.config/scripts/autostart.sh i3
