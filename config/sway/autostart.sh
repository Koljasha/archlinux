#!/usr/bin/env bash

#
# Автозапуск для sway: тонкая обёртка над общим скриптом.
# WM_NAME и бэкенд определяются в ~/.config/scripts/autostart.sh.
#

exec "$HOME/.config/scripts/autostart.sh" sway
