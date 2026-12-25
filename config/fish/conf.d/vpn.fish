function vpn-up --description 'запустить OpenVPN 3: vpn-up <config>'
    if not command -q openvpn3
        echo "vpn-up: openvpn3 не установлен" >&2
        return 127
    end
    if test (count $argv) -ne 1
        echo "Использование: vpn-up <config>" >&2
        return 2
    end
    openvpn3 session-start --config $argv[1]
end

function vpn-down --description 'остановить OpenVPN 3: vpn-down <config>'
    if not command -q openvpn3
        echo "vpn-down: openvpn3 не установлен" >&2
        return 127
    end
    if test (count $argv) -ne 1
        echo "Использование: vpn-down <config>" >&2
        return 2
    end
    openvpn3 session-manage --disconnect --config $argv[1]
end

function vpn-status --description 'показать сессии OpenVPN 3'
    if test (count $argv) -gt 0
        echo "Использование: vpn-status" >&2
        return 2
    end
    if not command -q openvpn3
        echo "vpn-status: openvpn3 не установлен" >&2
        return 127
    end
    openvpn3 sessions-list
end

function sb-up --description 'запустить sing-box, если не активен'
    if test (count $argv) -gt 0
        echo "Использование: sb-up" >&2
        return 2
    end
    if not command -q systemctl; or not command -q sudo
        echo "sb-up: systemctl/sudo не установлены" >&2
        return 127
    end
    if test (systemctl is-active sing-box.service) != "active"
        sudo systemctl start sing-box.service
    else
        echo "уже активен"
    end
end

function sb-down --description 'остановить sing-box, если активен'
    if test (count $argv) -gt 0
        echo "Использование: sb-down" >&2
        return 2
    end
    if not command -q systemctl; or not command -q sudo
        echo "sb-down: systemctl/sudo не установлены" >&2
        return 127
    end
    if test (systemctl is-active sing-box.service) = "active"
        sudo systemctl stop sing-box.service
    else
        echo "уже неактивен"
    end
end

function sb-status --description 'показать статус sing-box'
    if test (count $argv) -gt 0
        echo "Использование: sb-status" >&2
        return 2
    end
    if not command -q systemctl; or not command -q sudo
        echo "sb-status: systemctl/sudo не установлены" >&2
        return 127
    end
    systemctl is-active sing-box.service
end
