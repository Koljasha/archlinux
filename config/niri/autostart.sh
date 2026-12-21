#!/usr/bin/env bash

#
# Автозапуск для niri: тонкая обёртка над общим скриптом.
# WM_NAME и бэкенд определяются в ~/.config/scripts/autostart.sh.
#

exec "$HOME/.config/scripts/autostart.sh" niri
