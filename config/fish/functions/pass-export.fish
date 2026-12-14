# экспорт паролей pass
#
function pass-export --description 'экспорт паролей pass'
    if test -d ~/.password-store
        mkdir passwords
        cp -r ~/.password-store/. passwords/
        tar czvf pass.tar.gz passwords/
        gpg -r $(whoami) -e pass.tar.gz
        rm -rf pass.tar.gz passwords/
        echo "Файл экспорта создан"

        # копирование в zip-источник
        cp pass.tar.gz.gpg /run/mount/storage/zip/Koljasha/zip/pass.tar.gz.gpg

        rm pass.tar.gz.gpg
    else
        echo "Нет хранилища pass"
    end
end

