#
# Настройки Fish
#

# не показывать приветственное сообщение
set fish_greeting

# vi-подобные привязки, наследующие emacs-подобные
function fish_hybrid_key_bindings \
    --description "Vi-привязки, наследующие emacs-привязки"
    for mode in default insert visual
        fish_default_key_bindings -M $mode
    end
    fish_vi_key_bindings --no-erase
end
set -g fish_key_bindings fish_hybrid_key_bindings

# сохранить текущий каталог (нужно для тайловых менеджеров вроде i3, qtile)
function prompt_command \
    --on-event fish_prompt \
    --description 'сохранить текущий каталог'
    pwd > /tmp/whereami
end


# Базовые псевдонимы
alias ll="ls -lahv --group-directories-first"
alias grep="grep --color=auto"
alias cp="cp -av"
alias mv="mv -v"
alias rm="rm -v"
if command -q vim
    alias view="vim -R"
else if not command -q view
    function view
        echo "view: vim не установлен" >&2
        return 127
    end
end

# Дополнительные утилиты (если установлены)

# ll
if command -q eza
    alias ll="eza -lahg --group-directories-first"
end

# rm
if command -q trash
    alias rm="trash -v"
end

# cat / less (bat|bat-extras)
if command -q bat
    alias cat="bat"
    alias ccat="bat -pp"
    alias less="bat --pager 'less -iR'"
else if command -q batcat
    alias cat="batcat"
    alias ccat="batcat -pp"
    alias less="batcat --pager 'less -iR'"
end
if test -x /usr/bin/less
    alias lless="/usr/bin/less -i"
end

# grep
if command -q batgrep
    alias grep="batgrep --ignore-case"
end
if test -x /usr/bin/grep
    alias ggrep="/usr/bin/grep --color=auto"
end

# rg
if command -q rg
    alias rg="rg --hidden --follow --no-ignore --ignore-case"
    alias rgrep="rg"
else
    function rg
        echo "rg: утилита не установлена" >&2
        return 127
    end
    alias rgrep="grep -r --color=auto"
end

# fd
if command -q fd
    alias fd="fd --hidden --follow --no-ignore"
else if command -q fdfind
    alias fd="fdfind --hidden --follow --no-ignore"
else
    function fd
        echo "fd: утилита не установлена" >&2
        return 127
    end
end

# man
if command -q batman
    alias man="batman"
end

# diff
if command -q batdiff; and command -q delta
    alias diff="batdiff --delta"
end

# rsync
if command -q rsync
    alias rsync="rsync -avP"
else
    function rsync
        echo "rsync: утилита не установлена" >&2
        return 127
    end
end

# pass-gen
if command -q pwgen
    alias pass-gen="pwgen -s 45 -N 5 -1 -y -r'{}()[]\\`|'"
else
    function pass-gen --description 'сгенерировать 5 паролей по 45 символов'
        for i in (seq 1 5)
            openssl rand -base64 256 | tr -dc 'A-Za-z0-9!@#%&*+-_=?' | cut -c1-45
        end
    end
end

# Обновление системы

# псевдоним для Debian apt|nala
if test -f /usr/bin/apt
    if test -f /usr/bin/nala
        alias apt.update="sudo nala upgrade && sudo nala autopurge"
    else
        alias apt.update="sudo apt update && sudo apt full-upgrade -V && sudo apt autoremove -V"
    end
end

# псевдоним для grub-update
if command -q sudo; and command -q grub-mkconfig
    alias update-grub="sudo grub-mkconfig -o /boot/grub/grub.cfg"
end

#
# VPN
#

# псевдонимы для Sing-Box
if command -q systemctl; and command -q sudo
    function sb-up --description 'запустить sing-box, если не активен'
        if test (systemctl is-active sing-box.service) != "active"
            sudo systemctl start sing-box.service
        else
            echo "уже активен"
        end
    end
    function sb-down --description 'остановить sing-box, если активен'
        if test (systemctl is-active sing-box.service) = "active"
            sudo systemctl stop sing-box.service
        else
            echo "уже неактивен"
        end
    end
    function sb-status --description 'показать статус sing-box'
        systemctl is-active sing-box.service
    end
else
    function sb-up
        echo "sb-up: systemctl/sudo не установлены" >&2
        return 127
    end
    function sb-down
        echo "sb-down: systemctl/sudo не установлены" >&2
        return 127
    end
    function sb-status
        echo "sb-status: systemctl/sudo не установлены" >&2
        return 127
    end
end

# псевдонимы для OpenVpn версии 3
if command -q openvpn3
    alias vpn-up="openvpn3 session-start --config $argv[1]"
    alias vpn-down="openvpn3 session-manage --disconnect --config $argv[1]"
    alias vpn-status="openvpn3 sessions-list"
else
    function vpn-up
        echo "vpn-up: openvpn3 не установлен" >&2
        return 127
    end
    function vpn-down
        echo "vpn-down: openvpn3 не установлен" >&2
        return 127
    end
    function vpn-status
        echo "vpn-status: openvpn3 не установлен" >&2
        return 127
    end
end

# псевдонимы для WireGuard
# alias wg-up="sudo wg-quick up wg0"
# alias wg-down="sudo wg-quick down wg0"
# function wg-status --description 'показать статус WireGuard'
    # if test -z (sudo wg | sed -n 1p)
        # echo 'Нет соединения WireGuard'
    # else
        # echo -e 'Подключение WireGuard\n'
        # sudo wg
    # end
# end

# псевдонимы для OpenVpn версии 2 из NetworkManager
# alias vpn-up="nmcli connection up $argv[1]"
# alias vpn-down="nmcli connection down $argv[1]"
# function vpn-status --description 'показать статус OpenVpn'
    # nmcli connection show | /usr/bin/grep vpn
# end


# псевдоним для distrobox
# alias distrobox_create="distrobox create --volume /run/mount/storage:/run/mount/storage:rw"

