# автопереход в каталог (функция fish)
#
function rcd --description 'смена каталога в ranger-fm'
    if test (count $argv) -gt 0
        echo "Использование: rcd" >&2
        return 2
    end
    set dir (mktemp -t ranger_cd.XXX)
    ranger --choosedir=$dir
    cd (cat $dir)
    rm $dir
    commandline -f repaint
end

# виртуальное окружение Python (virtualenv)
#
function venv --description 'создать/активировать виртуальное окружение Python'
    if test (count $argv) -gt 0
        echo "Использование: venv" >&2
        return 2
    end
    if test -e .venv
        source .venv/bin/activate.fish
    else
        python -m venv .venv; source .venv/bin/activate.fish
        pip install --upgrade pip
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
