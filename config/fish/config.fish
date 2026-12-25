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

# bat / bat-extras (cat, less, grep, man, diff)
if command -q bat
    alias cat="bat"
    alias ccat="bat -pp"
    alias less="bat --pager 'less -iR'"
else if command -q batcat
    alias cat="batcat"
    alias ccat="batcat -pp"
    alias less="batcat --pager 'less -iR'"
end
if command -q batgrep
    alias grep="batgrep --ignore-case"
end
if command -q batman
    alias man="batman"
end
if command -q batdiff; and command -q delta
    alias diff="batdiff --delta"
end

# системные less / grep
if test -x /usr/bin/less
    alias lless="/usr/bin/less -i"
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

# rsync
if command -q rsync
    alias rsync="rsync -avP"
else
    function rsync
        echo "rsync: утилита не установлена" >&2
        return 127
    end
end

