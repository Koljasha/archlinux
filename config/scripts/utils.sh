#!/usr/bin/env bash

#
# разные утилиты
#

if [[ $1 == 'desktop' ]]; then

    # свернуть|развернуть приложения на рабочем столе (для Openbox)

    status=$(wmctrl -m | grep "showing the desktop" | awk -F ": " '{ print $2 }')
    if [[ $status == "OFF" ]]; then
        wmctrl -k on
    else
        wmctrl -k off
    fi

    exit 0
fi

if [[ $1 == 'lock' ]]; then

    # блокировка экрана; фон — текущие обои (кэш пишет setbg-wayland.sh)
    wallpaper_file=${XDG_CACHE_HOME:-$HOME/.cache}/last-wallpaper
    wallpaper=""
    [[ -s $wallpaper_file ]] && wallpaper=$(<"$wallpaper_file")
    [[ -f $wallpaper ]] || wallpaper=/usr/share/backgrounds/archlinux/simple.png

    if [[ ${XDG_SESSION_TYPE:-x11} == "wayland" ]]; then
        # i3lock — X11-локер, Wayland-сессию он не блокирует.
        # swaylock читает PNG и JPEG сам.
        if [[ -f $wallpaper ]]; then
            swaylock -i "$wallpaper"
        else
            swaylock -c 000000
        fi
    else
        # i3lock читает только PNG: jpeg/webp конвертируем в кэш.
        lock_image=""
        if [[ $wallpaper == *.png ]]; then
            lock_image=$wallpaper
        elif [[ -f $wallpaper ]] && command -v magick >/dev/null 2>&1; then
            lock_image=${XDG_CACHE_HOME:-$HOME/.cache}/lock-wallpaper.png
            magick "$wallpaper" "$lock_image" 2>/dev/null || lock_image=""
        fi
        if [[ -n $lock_image && -f $lock_image ]]; then
            i3lock -n -i "$lock_image"
        else
            i3lock -c 000000 -n
        fi
    fi

    exit 0
fi

if [[ $1 == 'picom' ]]; then

    # перезапускаем Picom

    killall picom 2>/dev/null
    sleep 0.5
    picom -b

    exit 0
fi
