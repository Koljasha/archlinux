#!/usr/bin/env bash

#
# Общий файл настроек: метки столов 1..10 и каталог/файл обоев.
# Включается в sway/i3 через `include ~/.config/scripts/settings.sh`
# (строки `set $name "value"` — синтаксис i3/sway). Парсится wm.sh, setbg.sh,
# Hyprland (workspaces.lua) и Qtile (groups.py). НЕ source-ить: в bash
# `set $name` меняет позиционные параметры. bash-синтаксис проверяется
# только через `bash -n`; файл не запускается.
#
# shellcheck disable=SC2034,SC2086,SC2154

set $workspace1 "1:  "
set $workspace2 "2:  "
set $workspace3 "3:  "
set $workspace4 "4:  "
set $workspace5 "5:  "
set $workspace6 "6:  "
set $workspace7 "7:  "
set $workspace8 "8:  "
set $workspace9 "9:  "
set $workspace10 "10:  "

set $WALLPAPER_DIR "/run/mount/storage/local/backgrounds"
set $WALLPAPER_DEFAULT "/usr/share/backgrounds/archlinux/simple.png"
