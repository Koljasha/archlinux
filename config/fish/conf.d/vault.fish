# экспорт паролей pass
#
function pass-export --description 'экспорт паролей pass'
    if test (count $argv) -gt 0
        echo "Использование: pass-export" >&2
        return 2
    end
    if test -d ~/.password-store
        mkdir passwords
        cp -r ~/.password-store/. passwords/
        tar czvf pass.tar.gz passwords/
        gpg -r $(whoami) -e pass.tar.gz
        rm -rf pass.tar.gz passwords/
        echo "Файл экспорта создан"

    else
        echo "Нет хранилища pass"
    end
end

# импорт паролей pass
#
function pass-import --description 'импорт паролей pass'
    if test (count $argv) -gt 0
        echo "Использование: pass-import" >&2
        return 2
    end
    if test -f pass.tar.gz.gpg
        gpg --decrypt pass.tar.gz.gpg > pass.tar.gz
        if test $status -eq 0
            tar xvf pass.tar.gz
            if test -d ~/.password-store
                rm -rf ~/.password-store/*
                rm -rf ~/.password-store/.*
            else
                mkdir ~/.password-store
            end
            cp -r passwords/. ~/.password-store/
            rm -rf pass.tar.* passwords/
            echo "Пароли импортированы"
        else
            echo "Ошибка расшифровки"
        end
    else
        echo "Нет файла импорта"
    end
end

function pass-gen --description 'сгенерировать 5 паролей по 45 символов'
    if test (count $argv) -gt 0
        echo "Использование: pass-gen" >&2
        return 2
    end
    if command -q pwgen
        pwgen -s 45 -N 5 -1 -y -r'{}()[]\\`|'
    else
        for i in (seq 1 5)
            openssl rand -base64 256 | tr -dc 'A-Za-z0-9!@#%&*+-_=?' | cut -c1-45
        end
    end
end

# экспорт SSH-ключей и конфигов
#
function ssh-export --description 'экспорт SSH-ключей и конфигов'
    if test (count $argv) -gt 0
        echo "Использование: ssh-export" >&2
        return 2
    end
    if test -d ~/.ssh
        mkdir ssh_keys
        cp -r ~/.ssh/. ssh_keys/
        rm -rf ssh_keys/known_hosts*
        tar czvf ssh_keys.tar.gz ssh_keys/
        gpg -r $(whoami) -e ssh_keys.tar.gz
        rm -rf ssh_keys.tar.gz ssh_keys/
        echo "Файл экспорта создан"

    else
        echo "Нет каталога SSH"
    end
end

# импорт SSH-ключей и конфигов
#
function ssh-import --description 'импорт SSH-ключей и конфигов'
    if test (count $argv) -gt 0
        echo "Использование: ssh-import" >&2
        return 2
    end
    if test -f ssh_keys.tar.gz.gpg
        gpg --decrypt ssh_keys.tar.gz.gpg > ssh_keys.tar.gz
        if test $status -eq 0
            tar xvf ssh_keys.tar.gz
            if test -d ~/.ssh
                rm -rf ~/.ssh/*
            else
                mkdir ~/.ssh
                chmod 700 ~/.ssh
            end
            cp -r ssh_keys/. ~/.ssh/
            rm -rf ssh_keys.tar.* ssh_keys/
            echo "SSH-ключи импортированы"
        else
            echo "Ошибка расшифровки"
        end
    else
        echo "Нет файла импорта"
    end
end
