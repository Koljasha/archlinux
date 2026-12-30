#!/usr/bin/env bash
# Иконка WM для polybar: Symbols Nerd Font (i3) / FontAwesome cube (openbox).

wm=${WM_NAME:-}
if [[ -z $wm ]]; then
    if pgrep -u "$UID" -x i3 >/dev/null 2>&1; then
        wm=i3
    elif pgrep -u "$UID" -x openbox >/dev/null 2>&1; then
        wm=openbox
    fi
fi

case $wm in
i3)
    # nf-linux-i3 U+F35A из Symbols Nerd Font (font-2)
    printf '%%{T2}\357\215\232%%{T-}'
    ;;
*)
    # Отдельного глифа нет: куб U+F1B2 из FontAwesome (font-0)
    printf '\357\206\262'
    ;;
esac
