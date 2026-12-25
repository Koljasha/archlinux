function screen --description 'запуск GNU Screen с конфигом по мажорной версии'
    if not command -q screen
        echo "screen: не установлен" >&2
        return 127
    end
    set -l screen_major (command screen --version 2>/dev/null | string replace -r '^Screen version ([0-9]+)\..*' '$1')
    set -l screen_cfg $HOME/.config/screen/screenrc.v5
    if string match -qr '^[0-9]+$' "$screen_major"
        if test "$screen_major" -lt 5
            set screen_cfg $HOME/.config/screen/screenrc.v4
        end
    end
    # короткие подкоманды в стиле tmux: screen ls -> -ls, screen at -> -r
    if test (count $argv) -gt 0
        switch $argv[1]
            case ls
                set argv[1] -ls
            case at
                set argv[1] -r
        end
    end
    command screen -c $screen_cfg $argv
end
