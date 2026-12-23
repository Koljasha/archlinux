# NafmanOs — установщик Arch Linux

## Только для тех, кто понимает Arch Linux → [Руководство по установке Arch Linux](https://wiki.archlinux.org/index.php/Installation_guide)

***
#### Запись ISO на USB-флешку ([Wiki](https://wiki.archlinux.org/title/USB_flash_installation_medium#Using_basic_command_line_utilities))
```
# sudo dd bs=4M if=path/to/archlinux-x86_64.iso of=/dev/sd_X_ conv=fsync oflag=direct status=progress
```

***
#### Загрузитесь с [archlinux.iso](https://archlinux.org/download/), затем:
* зеркала: `./packages` устанавливает статический `files/pacman/mirrorlist` → `/etc/pacman.d/mirrorlist` (`reflector` не ставится и не используется)
* `pacman -Sy pacman`; если ошибка, попробуйте:
    * `pacman -Scc`
    * `pacman-key --init`
    * `pacman-key --populate`
    * `pacman -Sy archlinux-keyring`
* `pacman -Sy git`
* `git clone https://github.com/koljasha/archlinux`
* `cd archlinux && ./installer`

***
#### [Руководство по установке Arch Linux](https://wiki.archlinux.org/index.php/Installation_guide)
##### рекомендуется использовать [Archinstall](https://wiki.archlinux.org/title/Archinstall) с установкой *minimal*
    * включить поддержку русского: `setfont UniCyrExt_8x16`
    * `archinstall`
##### старый вариант
    * `./installer` — установка системы как в [Руководстве по установке Arch Linux](https://wiki.archlinux.org/index.php/Installation_guide):
      один скрипт выполняет разметку/монтирование, `pacstrap` и настройку в `arch-chroot`
        * режимы: `auto` (целевой диск проверяется через `lsblk` — только целый
          и не занятый диск, по умолчанию `/dev/vda`; запускается `cfdisk` с явными
          подсказками по метке и типам разделов, затем `partprobe`/`udevadm settle`
          и проверка `PTTYPE`/`PARTTYPE`: UEFI — gpt, p1 `EFI System` FAT32
          `/boot/efi`, p2 swap, p3 root ext4; BIOS — dos, p1 swap `0x82`,
          p2 root `0x83`) и `manual` (чек-лист + `bash`, затем проверка точек монтирования)
        * загрузчик: только GRUB (UEFI/BIOS; для BIOS диск определяется по целевому
          диску/родителю `/mnt` или через `--grub-disk`)
        * по умолчанию: часовой пояс `Europe/Moscow`, имя хоста `archlinux`,
          пользователь с правами `wheel`, локали `en_US.UTF-8`/`ru_RU.UTF-8`,
          `LANG=ru_RU.UTF-8`, `KEYMAP=ru`, `FONT=cyr-sun16`
        * флаги (`--opt=value` или `--opt value`): `--help`, `--dry-run`,
          `--mode=auto|manual`, `--disk=DEV`, `--kernel=linux|linux-lts|linux-zen|linux-hardened`,
          `--bootloader=grub|none`, `--grub-disk=DEV` (BIOS), `--timezone=TZ`,
          `--hostname=NAME`, `--username=USER`; без флагов недостающие значения запрашиваются
        * внутренние/pass-through флаги: `--stage=chroot` (вызывается из live-этапа
          через `arch-chroot /mnt /root/archlinux/installer --stage=chroot ...`;
          на рабочей системе без маркера `.installer-chroot-armed` не запускается,
          исключение — `--dry-run`) и `--table=UEFI|BIOS` (определяется автоматически,
          live передаёт значение в chroot)
        * после перезагрузки: `cd ~/archlinux && ./packages` (репозиторий копируется
          в домашний каталог созданного пользователя)
#### NafmanOs требует установленного [Git](https://wiki.archlinux.org/title/Git)
* `./packages` — установка рабочих столов, пакетов и их настройка
    * без флагов безопасно для чистой и уже рабочей системы: отличающиеся конфиги
      не перезаписываются молча — вопрос по каждому отличию: `K` оставить
      (по умолчанию), `R` заменить, `A` заменить все, `S` оставить все;
      на чистой системе для применения наших конфигов отвечать `R`/`A`
    * симлинки по умолчанию пропускаются с WARN (`SYMLINK_POLICY=skip`);
      на чистой системе выполняется `pacman -Syu`, на рабочей — пропускается
      (`--upgrade` — принудительно); перезагрузка не выполняется (`--reboot`)
    * флаги: `--dry-run`, `--config-policy=ask|keep|replace`,
      `--symlink-policy=skip|replace|follow`, `--upgrade|--no-upgrade`,
      `--de=...`, `--driver=...`, `--reboot`, `--help`
    * Openbox, i3wm, Qtile, Sway, Hyprland, Niri + Waybar → мои настройки
    * остальные → настройки по умолчанию
        * **Qtile**, **i3wm**, **Openbox**, **Sway**, **Hyprland**, **Niri**
        * **Xfce**
        * **Lxde**
        * **Lxqt**
        * **Enlightenment**
        * **Mate**
        * **Cinnamon**
        * **Gnome**
        * **Budgie**
        * **Pantheon**
        * **Kde Plasma**
        * **Deepin**
        * **Cosmic**
    * для `koljasha_wm`: VNC — `wayvnc` / `x11vnc` (5900/tcp только из LAN);
      в VM добавляются гостевые агенты (Oracle / KVM / QEMU)
* `./swapfile` — создать swap-файл в рабочей системе
* `./links` — необязательный пост-шаг рабочей системы (для меня: диск Koljasha):
  спрашивает подтверждение, реальные каталоги/файлы в `~/.config` и домашние
  каталоги заменяет симлинками на Storage (без `.bak`; при отсутствии цели
  переносит данные на Storage), корректные симлинки не трогает

***
#### для пользователей SSD
* по умолчанию включён [Periodic TRIM](https://wiki.archlinux.org/title/Solid_state_drive#Periodic_TRIM)
    * `systemctl status fstrim.timer`
* если **NVME** зависает — [Troubleshooting](https://wiki.archlinux.org/title/Solid_state_drive/NVMe#Troubleshooting)
    * в `/etc/default/grub` добавить в `GRUB_CMDLINE_LINUX_DEFAULT`: `nvme_core.default_ps_max_latency_us=5500`
    * посмотреть изменения после перезагрузки: `cat /sys/module/nvme_core/parameters/default_ps_max_latency_us`
***

#### Настройка трекбола
1. **Xorg**:
    * `files/xorg.conf.d/70-trackball.conf` → `/etc/X11/xorg.conf.d/`
    * список: `xinput list`
    * информация: `xinput list-props <id>`
2. **Xorg**, **Wayland**: [evsieve](https://github.com/KarsMulder/evsieve)
3. **Xorg**, **Wayland**: [Input Remapper](https://github.com/sezanzeb/input-remapper/)
4. **Xorg**, **Wayland** *(сложный способ)*:
    * `files/hwdb.d/70-mouse-remap.hwdb` → `/etc/udev/hwdb.d/`
    * список: `sudo libinput list-devices`
    * информация: `sudo udevadm info /dev/input/event<id>`
    * нажатия кнопок: `sudo evtest`
    * включить: `sudo systemd-hwdb update` и `sudo udevadm trigger`
5. *другой способ*: [Arch Wiki](https://wiki.archlinux.org/title/Input_remap_utilities)
***

#### Нормальные зеркала в России (глобальные медленные — оператор режет скорость)
`sudo vim /etc/pacman.d/mirrorlist`
```
Server = https://mirror.yandex.ru/archlinux/$repo/os/$arch
Server = https://mirror.truenetwork.ru/archlinux/$repo/os/$arch
Server = https://mirror.nw-sys.ru/archlinux/$repo/os/$arch
Server = https://mirror.surf/archlinux/$repo/os/$arch

Server = https://geo.mirror.pkgbuild.com/$repo/os/$arch
```
***

#### Для разработчиков

* обновить кэш иконок для нового значка: `sudo gtk-update-icon-cache -f /usr/share/icons/hicolor/`
***
***

## Что не попадает в слепок

Слепок собирается **явным списком файлов**, а не копированием каталогов.
Эти пути в репозиторий не кладутся:

- `config/fish/functions/`: личные функции доступа к хостам (RDP/SSH/VPN)
  и приватные обёртки; остальные функции и `config.fish` — в слепке;
- `config/fish/conf.d/`, `config/fish/completions/`,
  `config/fish/fish_variables` — генерируются Oh My Fish;
- `config/qutebrowser/quickmarks`, `config/gtk-3.0/bookmarks` — личные ссылки;
- `config/herdr/sessions*`, `config/herdr/.plugins.lock`,
  `config/herdr/plugins.json` — состояние приложения;
- `config/zellij/*.bak*`, `config/nvim/lazy-lock.json`,
  `config/htop/htop_history`, `config/qutebrowser/bookmarks*` —
  рантайм и резервные копии;
- `config/systemd/user/*.wants/`, `config/systemd/user/gigaam-dictate.service`
  — симлинки включения;
- `config/tmux/plugins/`, `config/ranger/plugins/devicons2/` — сторонний код
  (внутри свои `.git`, ставится `packages`); `config/ranger/plugins/clear_preview.py`
  отслеживается в репозитории.

Отдельные правила:

- файлы с подстановками держатся в исходном виде и рендерятся во временные
  копии до сравнения с живым конфигом: `config/vim/colors.vim` —
  `colorscheme desert` → `PaperColor`, `config/plank/.../terminator.dockitem`,
  `files/sudo/sudo_*`, `files/username` — `username` → имя пользователя;
- `config/qt5ct/`, `config/qt6ct/` — в слепке, включая `geometry` в `[SettingsWindow]`.

Проверка перед коммитом: для приватных путей
`git log --all --oneline -- <путь>` должен быть пуст.
