# Пульт docker.service / docker.socket: одноклавишное меню или аргументы
# start|stop|restart|status|logs.
# stop останавливает сначала docker.socket, затем docker.service, чтобы сокет
# не реактивировал демон.
# Чтение статуса (show/is-enabled) без sudo; действия — через sudo systemctl;
# логи — через command journalctl без sudo (при отказе — подсказка: группа systemd-journal или sudo вручную).
# Коды возврата: 0 — ок, 1 — юнит не найден, 2 — аргументы, 3 — systemd/действие.
function docker-service --description 'пульт docker.service/docker.socket (меню | start|stop|restart|status|logs)'
    set -l unit docker.service
    set -l title Docker
    set -l units docker.service docker.socket
    set -l start_units docker.service
    set -l stop_units docker.socket docker.service
    set -l log_lines 10
    set -l usage 'Использование: docker-service [start|stop|restart|status|logs]'

    switch (count $argv)
        case 0
        case 1
            switch $argv[1]
                case -h --help
                    echo $usage
                    echo '  без аргументов — меню одной клавишей (нужен tty)'
                    echo '  активен: [1] перезапустить / [2] остановить / [3] логи / [0] выход'
                    echo '  остановлен: [1] запустить / [2] логи / [0] выход'
                    return 0
                case start stop restart status logs
                case '*'
                    echo "Неизвестный аргумент: $argv[1]" >&2
                    echo $usage >&2
                    return 2
            end
        case '*'
            echo 'Слишком много аргументов' >&2
            echo $usage >&2
            return 2
    end

    set -l use_color 0
    if test -t 1; and test -z "$NO_COLOR"; and test "$TERM" != dumb
        set use_color 1
    end
    set -l c_reset (set_color --reset)
    set -l c_green (set_color -o green)
    set -l c_red (set_color -o red)
    set -l c_yellow (set_color -o yellow)
    set -l c_cyan (set_color -o cyan)
    set -l c_dim (set_color --dim)
    if test $use_color -eq 0
        set c_reset ''
        set c_green ''
        set c_red ''
        set c_yellow ''
        set c_cyan ''
        set c_dim ''
    end

    set -l load (command systemctl show $unit --property=LoadState 2>/dev/null | string replace 'LoadState=' '')
    if test -z "$load"
        echo "$c_red""Ошибка: systemd недоступен$c_reset" >&2
        return 3
    end
    if test "$load" = not-found
        echo "$c_red""Ошибка: юнит $unit не найден$c_reset" >&2
        return 1
    end

    set -l mode menu
    set -l interactive 1
    if test (count $argv) -eq 1
        set mode $argv[1]
        set interactive 0
    end

    while true
        echo ''
        echo "  $c_cyan$title$c_reset"" $c_dim""· systemd$c_reset"
        set -l main_state ''
        for u in $units
            set -l st (command systemctl show $u --property=ActiveState 2>/dev/null | string replace 'ActiveState=' '')
            set -l en (command systemctl is-enabled $u 2>/dev/null)
            if test -z "$en"
                set en неизвестно
            end
            set -l mark "$c_red""○$c_reset"
            set -l label остановлен
            switch $st
                case active
                    set mark "$c_green""●$c_reset"
                    set label активен
                case activating reloading deactivating
                    set mark "$c_yellow""↻$c_reset"
                    set label "$st"
                case failed
                    set mark "$c_red""✖$c_reset"
                    set label ошибка
                case ''
                    set mark "$c_red""?$c_reset"
                    set label 'статус недоступен'
            end
            if test "$u" = "$unit"
                set main_state "$st"
            end
            echo "  $mark $u$c_dim"" · $label · автозапуск: $en$c_reset"
        end
        echo ''

        if test "$mode" = status
            return 0
        end

        set -l act ''
        if test $interactive -eq 0
            set act "$mode"
        else
            if not isatty stdin; or not isatty stdout
                echo "  $c_dim""Меню требует tty: $usage$c_reset"
                return 0
            end
            set -l running 0
            switch $main_state
                case active activating reloading deactivating
                    set running 1
            end
            if test $running -eq 1
                echo '  [1] Перезапустить   [2] Остановить   [3] Логи   [0] Выход'
                printf '  Выбор: '
                set -l choice (read -l -P '' -n 1)
                echo ''
                switch "$choice"
                    case 1
                        set act restart
                    case 2
                        set act stop
                    case 3
                        set act logs
                    case '*'
                        echo "  $c_dim""Выход$c_reset"
                        return 0
                end
            else
                echo '  Сервис остановлен.'
                echo '  [1] Запустить   [2] Логи   [0] Выход'
                printf '  Выбор: '
                set -l choice (read -l -P '' -n 1)
                echo ''
                switch "$choice"
                    case 1 y Y д Д
                        set act start
                    case 2
                        set act logs
                    case '*'
                        echo "  $c_dim""Выход$c_reset"
                        return 0
                end
            end
        end

        switch $act
            case start
                echo "  $c_cyan""Запускаем…$c_reset"
                sudo systemctl start $start_units
            case stop
                echo "  $c_cyan""Останавливаем…$c_reset"
                sudo systemctl stop $stop_units
            case restart
                echo "  $c_cyan""Перезапускаем…$c_reset"
                sudo systemctl restart $unit
            case logs
                echo "  $c_dim""── Последние $log_lines строк лога ──$c_reset"
                command journalctl -u $unit -n $log_lines --no-pager
        end
        set -l rc $status
        if test $rc -ne 0
            echo "$c_red""Не удалось выполнить: $act $unit$c_reset" >&2
            if test "$act" = logs
                echo "  $c_dim""Подсказка: добавьте пользователя в группу systemd-journal или выполните sudo journalctl -u $unit -n $log_lines --no-pager вручную$c_reset" >&2
            end
            return 3
        end

        if test "$act" = logs
            if test $interactive -eq 0
                return 0
            end
            continue
        end

        set interactive 0
        set mode status
    end
end

# Пульт samba-service для smb.service: одноклавишное меню или аргументы start|stop|restart|status|logs.
# Чтение статуса (show/is-enabled) без sudo; действия — через sudo systemctl;
# логи — через command journalctl без sudo (при отказе — подсказка: группа systemd-journal или sudo вручную).
# Коды возврата: 0 — ок, 1 — юнит не найден, 2 — аргументы, 3 — systemd/действие.
function samba-service --description 'пульт smb.service (меню | start|stop|restart|status|logs)'
    set -l unit smb.service
    set -l title Samba
    set -l units smb.service
    set -l start_units smb.service
    set -l stop_units smb.service
    set -l log_lines 10
    set -l usage 'Использование: samba-service [start|stop|restart|status|logs]'

    switch (count $argv)
        case 0
        case 1
            switch $argv[1]
                case -h --help
                    echo $usage
                    echo '  без аргументов — меню одной клавишей (нужен tty)'
                    echo '  активен: [1] перезапустить / [2] остановить / [3] логи / [0] выход'
                    echo '  остановлен: [1] запустить / [2] логи / [0] выход'
                    return 0
                case start stop restart status logs
                case '*'
                    echo "Неизвестный аргумент: $argv[1]" >&2
                    echo $usage >&2
                    return 2
            end
        case '*'
            echo 'Слишком много аргументов' >&2
            echo $usage >&2
            return 2
    end

    set -l use_color 0
    if test -t 1; and test -z "$NO_COLOR"; and test "$TERM" != dumb
        set use_color 1
    end
    set -l c_reset (set_color --reset)
    set -l c_green (set_color -o green)
    set -l c_red (set_color -o red)
    set -l c_yellow (set_color -o yellow)
    set -l c_cyan (set_color -o cyan)
    set -l c_dim (set_color --dim)
    if test $use_color -eq 0
        set c_reset ''
        set c_green ''
        set c_red ''
        set c_yellow ''
        set c_cyan ''
        set c_dim ''
    end

    set -l load (command systemctl show $unit --property=LoadState 2>/dev/null | string replace 'LoadState=' '')
    if test -z "$load"
        echo "$c_red""Ошибка: systemd недоступен$c_reset" >&2
        return 3
    end
    if test "$load" = not-found
        echo "$c_red""Ошибка: юнит $unit не найден$c_reset" >&2
        return 1
    end

    set -l mode menu
    set -l interactive 1
    if test (count $argv) -eq 1
        set mode $argv[1]
        set interactive 0
    end

    while true
        echo ''
        echo "  $c_cyan$title$c_reset"" $c_dim""· systemd$c_reset"
        set -l main_state ''
        for u in $units
            set -l st (command systemctl show $u --property=ActiveState 2>/dev/null | string replace 'ActiveState=' '')
            set -l en (command systemctl is-enabled $u 2>/dev/null)
            if test -z "$en"
                set en неизвестно
            end
            set -l mark "$c_red""○$c_reset"
            set -l label остановлен
            switch $st
                case active
                    set mark "$c_green""●$c_reset"
                    set label активен
                case activating reloading deactivating
                    set mark "$c_yellow""↻$c_reset"
                    set label "$st"
                case failed
                    set mark "$c_red""✖$c_reset"
                    set label ошибка
                case ''
                    set mark "$c_red""?$c_reset"
                    set label 'статус недоступен'
            end
            if test "$u" = "$unit"
                set main_state "$st"
            end
            echo "  $mark $u$c_dim"" · $label · автозапуск: $en$c_reset"
        end
        echo ''

        if test "$mode" = status
            return 0
        end

        set -l act ''
        if test $interactive -eq 0
            set act "$mode"
        else
            if not isatty stdin; or not isatty stdout
                echo "  $c_dim""Меню требует tty: $usage$c_reset"
                return 0
            end
            set -l running 0
            switch $main_state
                case active activating reloading deactivating
                    set running 1
            end
            if test $running -eq 1
                echo '  [1] Перезапустить   [2] Остановить   [3] Логи   [0] Выход'
                printf '  Выбор: '
                set -l choice (read -l -P '' -n 1)
                echo ''
                switch "$choice"
                    case 1
                        set act restart
                    case 2
                        set act stop
                    case 3
                        set act logs
                    case '*'
                        echo "  $c_dim""Выход$c_reset"
                        return 0
                end
            else
                echo '  Сервис остановлен.'
                echo '  [1] Запустить   [2] Логи   [0] Выход'
                printf '  Выбор: '
                set -l choice (read -l -P '' -n 1)
                echo ''
                switch "$choice"
                    case 1 y Y д Д
                        set act start
                    case 2
                        set act logs
                    case '*'
                        echo "  $c_dim""Выход$c_reset"
                        return 0
                end
            end
        end

        switch $act
            case start
                echo "  $c_cyan""Запускаем…$c_reset"
                sudo systemctl start $start_units
            case stop
                echo "  $c_cyan""Останавливаем…$c_reset"
                sudo systemctl stop $stop_units
            case restart
                echo "  $c_cyan""Перезапускаем…$c_reset"
                sudo systemctl restart $unit
            case logs
                echo "  $c_dim""── Последние $log_lines строк лога ──$c_reset"
                command journalctl -u $unit -n $log_lines --no-pager
        end
        set -l rc $status
        if test $rc -ne 0
            echo "$c_red""Не удалось выполнить: $act $unit$c_reset" >&2
            if test "$act" = logs
                echo "  $c_dim""Подсказка: добавьте пользователя в группу systemd-journal или выполните sudo journalctl -u $unit -n $log_lines --no-pager вручную$c_reset" >&2
            end
            return 3
        end

        if test "$act" = logs
            if test $interactive -eq 0
                return 0
            end
            continue
        end

        set interactive 0
        set mode status
    end
end

# перезагрузить сетевое соединение NetworkManager (off -> on) с проверкой и ожиданием
function nm-reload --description 'перезагрузить сетевое соединение NetworkManager'
    if test (count $argv) -gt 0
        echo "Использование: nm-reload" >&2
        return 2
    end
    if not command -q nmcli
        echo "nm-reload: nmcli не установлен" >&2
        return 127
    end

    set -l state (nmcli networking connectivity 2>/dev/null)
    if test -n "$state"
        echo "До: $state"
    end

    if not nmcli networking off
        echo "nm-reload: не удалось отключить сеть" >&2
        return 1
    end
    sleep 1
    if not nmcli networking on
        echo "nm-reload: не удалось включить сеть" >&2
        return 1
    end

    set state unknown
    for i in (seq 1 15)
        set state (nmcli networking connectivity 2>/dev/null)
        if test -n "$state"; and test "$state" != unknown
            echo "После: $state"
            return 0
        end
        sleep 1
    end

    echo "nm-reload: не удалось дождаться подключения (состояние: $state)" >&2
    return 1
end
