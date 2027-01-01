# NafmanOs — установщик Arch Linux

## Только для тех, кто понимает Arch Linux → [Руководство по установке Arch Linux](https://wiki.archlinux.org/index.php/Installation_guide)

***
#### Запись ISO на USB-флешку ([Wiki](https://wiki.archlinux.org/title/USB_flash_installation_medium#Using_basic_command_line_utilities))
```
# sudo dd bs=4M if=path/to/archlinux-x86_64.iso of=/dev/sd_X_ conv=fsync oflag=direct status=progress
```

***
#### Загрузитесь с [archlinux.iso](https://archlinux.org/download/), затем:
* `pacman -Sy pacman`; если ошибка, попробуйте:
    * `pacman -Scc`
    * `pacman-key --init`
    * `pacman-key --populate`
    * `pacman -Sy archlinux-keyring`
* `pacman -Sy git`
* `git clone https://github.com/koljasha/archlinux`
* `cd archlinux && ./installer` (от root в live-среде)

***
#### [Руководство по установке Arch Linux](https://wiki.archlinux.org/index.php/Installation_guide)
##### рекомендуется использовать [Archinstall](https://wiki.archlinux.org/title/Archinstall) с установкой *minimal*
    * включить поддержку русского: `setfont UniCyrExt_8x16`
    * `archinstall`
    * после перезагрузки войти обычным пользователем и клонировать репозиторий
      до полной настройки: `git clone https://github.com/koljasha/archlinux`
      (`./packages` работает только от обычного пользователя из клонированного репозитория)
##### старый вариант
    * `./installer` — установка системы как в [Руководстве по установке Arch Linux](https://wiki.archlinux.org/index.php/Installation_guide):
      один скрипт выполняет разметку/монтирование, `pacstrap` и настройку в `arch-chroot`
        * режимы: `auto` (целевой диск проверяется через `lsblk` — только целый
          и не занятый диск, по умолчанию `/dev/vda`; запускается `cfdisk` с явными
          подсказками по метке и типам разделов, затем `partprobe`/`udevadm settle`
          и проверка `PTTYPE`/`PARTTYPE`: UEFI — gpt, p1 `EFI System` FAT32
          `/boot/efi`, p2 swap, p3 root ext4; BIOS — dos, p1 swap `0x82`,
          p2 root `0x83`) и `manual` (чек-лист + `bash`, затем проверка точек монтирования)
        * загрузчик: GRUB (UEFI/BIOS; для BIOS диск определяется по целевому
          диску/родителю `/mnt` или через `--grub-disk`) или `--bootloader=none`
        * по умолчанию: часовой пояс `Europe/Moscow`, имя хоста `archlinux`,
          пользователь с правами `wheel`, локали `en_US.UTF-8`/`ru_RU.UTF-8`,
          `LANG=ru_RU.UTF-8`, `KEYMAP=ru`, `FONT=cyr-sun16`; ядро —
          `linux-zen` (рекомендуется, в запросе — пустой ответ/Enter)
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
* `./packages` — полная установка рабочих столов, пакетов и их настройка;
  запускается только обычным пользователем из клонированного репозитория
    * зеркала: устанавливает статический `files/pacman/mirrorlist` →
      `/etc/pacman.d/mirrorlist` (`reflector` не ставится и не используется)
    * дисковые утилиты: `smartmontools` и `hdparm` (нужен для правила
      `69-hdparm.rules` из `./tweaks`)
    * без флагов безопасно для чистой и уже рабочей системы: отличающиеся конфиги
      не перезаписываются молча — вопрос по каждому отличию: `K` оставить
      (по умолчанию), `R` заменить, `A` заменить все, `S` оставить все;
      на чистой системе для применения наших конфигов отвечать `R`/`A`
    * симлинки по умолчанию пропускаются с WARN (`--symlink-policy=skip`);
      новая система определяется по отсутствию маркера
      `~/.local/state/nafmanos-packages.done` и управляемых конфигов: только на
      ней автоматически выполняется `pacman -Syu` (на рабочей пропускается;
      `--upgrade` — принудительно, `--no-upgrade` — запретить); маркер пишется
      после успешного запуска, в `--dry-run` — нет; перезагрузка не выполняется
      (`--reboot` — принудительно)
    * флаги: `--dry-run`, `--config-policy=ask|keep|replace`,
      `--symlink-policy=skip|replace|follow`, `--upgrade|--no-upgrade`,
      `--de=1..13|имя`, `--driver=other|1..4|xf86-video-*`, `--reboot`, `--help`;
      `--config-policy=keep` также запрещает добавление недостающих строк
      в `/etc/hosts`; `--dry-run` не задаёт вопросов и не запрашивает пароль
      sudo (для точной проверки root-файлов выполните `sudo -v` заранее) и
      берёт `koljasha_wm`/`other`; без TTY запуск без `--dry-run` завершается
      ошибкой (нужен TTY для подтверждения, флаги `--de`/`--driver` это не
      отменяют); в интерактиве пустой ответ на запрос отличий = `K` (оставить)
    * `koljasha_wm` (`--de=1`): Qtile, i3wm, Openbox, Sway, Hyprland, Niri
      + Waybar → мои настройки
    * остальные → настройки по умолчанию (`--de=2..13` или имя):
        * `xfce`, `lxde`, `lxqt`, `efl` (Enlightenment), `mate`, `cinnamon`, `gnome`
        * `budgie`, `pantheon`, `kde` (KDE Plasma), `deepin`, `cosmic`
    * для `koljasha_wm`: VNC — `wayvnc` / `x11vnc` (`5900/tcp` только из LAN
      `192.168.0.0/24`); в VM добавляются гостевые агенты (Oracle / KVM / QEMU)
    * **безопасность / осознанное исключение**: `files/sudo/sudo_pacman` и
      `sudo_wireguard` дают пользователю `NOPASSWD` на `/usr/bin/pacman`,
      `/usr/bin/wg`, `/usr/bin/wg-quick` — это сознательный компромисс для
      домашней машины, но по факту **root-equivalent** (любая установка пакетов
      и изменение маршрутов без пароля). Для ужесточения замените прямые
      команды root-owned wrapper'ами с ограничением аргументов или уберите
      `NOPASSWD`; также проверяйте `visudo -cf` перед установкой sudoers
* `./swapfile` — отдельный скрипт создания swap-файла, если нет swap-раздела:
  запрашивает размер (по умолчанию 4G), проверяет свободное место на `/`,
  создаёт `/swapfile`, включает swap и добавляет запись в `/etc/fstab` (от root);
  `--size=2G` / `--size 2G` задаёт размер без запроса, `--dry-run` показывает
  план без изменений (не требует TTY), `--help` — справка;
  существующий swap-файл не пересоздаётся и его размер не меняется
* `./links` — необязательный пост-шаг рабочей системы (от обычного пользователя,
  для меня: диск Koljasha), требует смонтированную Storage с ожидаемым UUID:
    * спрашивает подтверждение; если записи в `/etc/fstab` нет — второе
      подтверждение, затем создаёт точку монтирования, добавляет запись
      `UUID=...` и монтирует Storage (`/run/mount/storage`)
    * реальные каталоги/файлы в `~/.config` и домашние каталоги заменяет
      симлинками на Storage без `.bak`; корректные симлинки не трогает;
      недостающие цели создаёт; если цели на Storage нет — переносит данные;
      если локальный путь и цель уже есть и различаются — отказ без изменений
    * доп. конфиги X11 из `files/xorg.conf.d` копируются только при отличии;
      `/etc/X11/xorg.conf.d/70-trackball.conf` — симлинк на Storage

#### Твики и замеры производительности
* `./tweaks` — от root применяет согласованные оптимизации (идемпотентно,
  с автоматическим откатом при ошибке; перезагрузку не выполняет):
    * `/etc/sysctl.d/99-performance.conf` + `sysctl -p` (проверка чтением значений);
    * udev-правила `/etc/udev/rules.d/{50-sata,60-ioschedulers,61-writeback-limits,69-hdparm}.rules`
      (перезагрузка правил и точечный trigger; `69-hdparm.rules` пропускается
      без пакета `hdparm`);
    * `/etc/fstab`: `relatime` → `noatime` только на строках ext4/btrfs + remount;
    * `/etc/systemd/journald.conf.d/00-journal-size.conf` (`SystemMaxUse=250M`)
      + restart `systemd-journald` и `vacuum-size=250M`;
    * флаги: `--dry-run` (план и diff без изменений, работает без root),
      `--yes`/`-y` (без подтверждения), `--help`; без `--dry-run` нужен root;
    * оригиналы изменённых файлов сохраняются в `/var/backups/tweaks-<время>-<pid>-.../`,
      ручной откат описан в `--help`; при запуске от root лог дописывается
      в `/var/log/tweaks.log`;
    * предупреждения (только чтение, не мешают работе): состояние swap
      (`vm.swappiness=100` без swap не даёт эффекта, сам swap скрипт не создаёт),
      батарея `BAT*` (настройки SATA ALPM / hdparm рассчитаны на десктоп),
      отсутствие `linux-zen`, отсутствие записей ext4/btrfs в `/etc/fstab`,
      конфликтующие sysctl (`/etc` > `/run` > `/usr`); при откате `-S 0` hdparm
      не сбрасывается (восстанавливается только APM `-B`)
* `files/perf/perf_measure.py` (помощник `files/perf/perf_bench.py`) — замеры
  «до/после» применения `./tweaks`; скрипты переносимы, не привязаны к конкретной
  машине и не меняют конфиги/сервисы (только временные файлы при бенчмарке).
  Держите копию каталога `files/perf` в рабочем каталоге на **реальном HDD**
  (не tmpfs): результаты и временные файлы создаются рядом со скриптом
  (`perf-<label>.json` / `perf-<label>.txt`), повторный запуск с тем же
  `--label` перезаписывает файлы:
    * условия сравнения: одна и та же сессия/WM, ~60 секунд после входа,
      не запускать тяжёлые приложения (редакторы, браузер, Docker и т. п.),
      между прогонами менять только применение `./tweaks`, перезагружаться
      перед baseline и после твиков:
      ```bash
      # скопируйте files/perf в ~/tmp/perf (на реальном HDD) и перейдите туда
      # после перезагрузки, в том же WM
      sudo python3 ./perf_measure.py all --label before
      sudo <путь к репозиторию>/tweaks --dry-run
      sudo <путь к репозиторию>/tweaks
      systemctl reboot
      # после перезагрузки, в том же WM
      sudo python3 ./perf_measure.py all --label after
      ```
    * режимы: `snapshot`, `bench`, `all` (`all` — снимок + оба бенчмарка),
      `--label NAME`, `--help`; `perf_bench.py` импортируется автоматически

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
2. **Xorg**, **Wayland**: `evdev-remap` (Python + `python-evdev`, рабочий демон):
    * `config/evdev-remap/` → `~/.config/evdev-remap/` (launcher, код, тесты)
    * `files/udev/rules.d/80-evdev-remap.rules` → `/etc/udev/rules.d/`
    * группа: `sudo groupadd -f evdev-remap`, `sudo usermod -aG evdev-remap "$USER"`
    * `config/systemd/user/evdev-remap.service` → `~/.config/systemd/user/`
    * включить: `systemctl --user enable --now evdev-remap.service`
    * хорд `Super+Ctrl+ЛКМ` меняет размер плавающих окон; `70-trackball.conf` не меняется
3. **Xorg**, **Wayland**: [evsieve](https://github.com/KarsMulder/evsieve)
4. **Xorg**, **Wayland**: [Input Remapper](https://github.com/sezanzeb/input-remapper/)
5. **Xorg**, **Wayland** *(сложный способ)*:
    * `files/hwdb.d/70-mouse-remap.hwdb` → `/etc/udev/hwdb.d/`
    * список: `sudo libinput list-devices`
    * информация: `sudo udevadm info /dev/input/event<id>`
    * нажатия кнопок: `sudo evtest`
    * включить: `sudo systemd-hwdb update` и `sudo udevadm trigger`
6. *другой способ*: [Arch Wiki](https://wiki.archlinux.org/title/Input_remap_utilities)
***

#### Нормальные зеркала в России (глобальные медленные — оператор режет скорость)
`sudo vim /etc/pacman.d/mirrorlist`
```
Server = https://fastly.mirror.pkgbuild.com/$repo/os/$arch
Server = https://geo.mirror.pkgbuild.com/$repo/os/$arch

Server = https://mirror.yandex.ru/archlinux/$repo/os/$arch
Server = https://mirror.truenetwork.ru/archlinux/$repo/os/$arch
Server = https://mirror.nw-sys.ru/archlinux/$repo/os/$arch
Server = https://repository.su/archlinux/$repo/os/$arch
Server = https://mirror.cachy-arch.ru/archlinux/$repo/os/$arch
```

***

## Что не попадает в слепок

Слепок собирается **явным списком файлов**, а не копированием каталогов.
Эти пути в репозиторий не кладутся:

- `config/fish/completions/`, `config/fish/fish_variables`,
  `config/fish/conf.d/omf.fish`, `config/fish/conf.d/fish_frozen_theme.fish` —
  генерируются fish/Oh My Fish;
- `config/fish/config.fish`, `config/fish/functions/screen.fish`,
  `config/fish/conf.d/` — в слепке только общие файлы; локальные файлы и
  строки с пометкой «НЕ для GitHub-репозитория» в репозиторий не переносятся;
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
  белый список `render_source` для `/home/username` → реальный дом:
  waybar (`base.jsonc`, `config-{niri,sway,hyprland}`),
  rofi (`{menu,cal,cheatsheet}.rasi`), `config/jgmenu/append.csv`;
  `jgmenu` исключён из манифеста установки `koljasha_configs`, поэтому
  запись про `append.csv` — на будущее включение; живые установленные
  копии из манифеста содержат отрендеренный реальный путь;
- устанавливаемые конфиги не хардкодят `/home/<user>` и не используют
  относительные пути к дому: только шаблон `/home/username` (рендер
  `./packages`/`render_source`) либо нативный `$HOME`/`~`/Python
  `os.path.expanduser`/`Path.home()`; новый шаблон требует записи в whitelist
  `render_source`;
- `config/qt5ct/`, `config/qt6ct/` — в слепке, включая `geometry` в `[SettingsWindow]`.

Проверка перед коммитом: для приватных путей
`git log --all --oneline -- <путь>` должен быть пуст.
