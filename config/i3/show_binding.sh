#!/usr/bin/env bash

# Показываем все активные привязки i3wm

grep -h bindsym ~/.config/i3/config ~/.config/i3/keys.conf | grep -E -v "^#" | grep -E -v "^ " |
    sed 's/bindsym //' | sed 's/--no-startup-id //' | sed 's/exec //' | sed 's/ / -> /' |
    sed -r 's/^(.*) -> /\x1b[34m\1\x1b[0m -> /' |
    sed -r 's/ -> (.*)$/ -> \x1b[31m\1\x1b[0m/'
