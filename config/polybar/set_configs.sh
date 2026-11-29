#!/usr/bin/bash

#
# Polybar : изменяем значения конфига для eth, wifi
#
# Имена интерфейсов подставляем в общий base.ini: i3.conf и openbox.conf
# только подключают его через include-file.
#

# интерфейс ethernet
ethernet=$(nmcli device | grep 'ethernet' | awk '{ print $1 }')
if [[ -n $ethernet ]]; then
    sed -i "/^\[module\/eth\]/,/^\[/ s/^interface = .*/interface = $ethernet/" \
        ~/.config/polybar/base.ini
fi

# интерфейс wifi
wifi=$(nmcli device | grep 'wifi' | awk '{ print $1 }')
if [[ -n $wifi ]]; then
    sed -i "/^\[module\/wlan\]/,/^\[/ s/^interface = .*/interface = $wifi/" \
        ~/.config/polybar/base.ini
fi
