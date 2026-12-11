# WM parity: как настроить новую WM в этой системе

Документ для агента, который в новой сессии настраивает ещё один оконный менеджер.
Цель — сохранить привычное поведение, структуру конфигов и слой скриптов, а не
изобрести новую сборку.

Актуально на: ноябрь 2026. Проверять факты о целевой WM по её живой версии и
документации, а не по памяти.

---

## 0. Как пользоваться

1. Дать агенту этот файл и название новой WM.
2. Агент читает этот документ **и** существующие конфиги (они — источник деталей).
3. Сначала план и список того, что в новой WM невозможно/заменяется, затем правки.
4. Рабочий шаблон запроса — в разделе 8.

### 0.1 Жёсткие запреты

- **Агент не устанавливает пакеты.** `sudo`, `pacman -S/-U`, AUR-хелперы,
  `pip install`, `cargo install` и любые установки — запрещены. Агент только
  выдаёт точные команды, пользователь выполняет их сам.
- **Установка чего-либо вне `/tmp` для проверок запрещена.** Эксперименты —
  только в `/tmp`; система и пакеты меняются исключительно пользователем.
- `sudo` не запускать вообще, даже «посмотреть».
- После команд установки агент ждёт подтверждения пользователя и только
  потом пишет конфиги.

---

## 1. Контекст системы

- Arch Linux, Python 3.14, дисплей-менеджер **LightDM**.
- Конфиги — в `~/.config` (это и есть рабочие файлы; правка там применяется сразу).
- Репозиторий `~/tmp/archlinux` — ручной слепок. **Не менять без отдельной
  явной команды**; после работы сообщать список изменённых файлов для переноса.
- Версии: qtile 0.37.1, i3 4.25.1, openbox 3.6.1, polybar 3.7.2,
  alacritty 0.17, terminator 2.1.6, rofi 2.1.1 (сборка с wayland), dunst.
- Сессии: X11 — i3, openbox, qtile; Wayland — qtile.
- Пакетные файлы в `/usr/share` не перезаписывать. Session-файл — свой,
  с `Exec=` напрямую (см. раздел 6).

### 1.1 Текущая сборка заточена под X11

Это важно для выбора новой WM и для честного плана:

- все три WM сегодня — X11 (qtile дополнительно умеет Wayland, но базово);
- весь обвес рассчитан на X11: polybar, picom, dunst, clipmenu,
  `xdotool`, `xbindkeys`, `xinput`, `feh`, `numlockx/xset`;
- autostart имеет X11-ветку как основную, Wayland-ветка — минимальная
  (gammastep, nm-applet --indicator, `wl-paste --watch cliphist store`,
  обои qtile);
- X11-only сервисы (`clipmenud`, `clip-mirror`, `setbg`) включаются по
  `is-x11-session.sh`; в Wayland им соответствуют `cliphist` и
  `clip-mirror-wayland` (по `is-wayland-session.sh`);
- env для нативных Wayland-приложений (`XKB_*`, `QT_QPA_PLATFORM`,
  `MOZ_ENABLE_WAYLAND`) задаётся в `~/.profile` (см. раздел 6).

Следствие: при выборе **Wayland-WM** половина привычек требует замен
(раздел 5), и это нужно проговорить до правок, а не после.

### 1.2 Wayland: что придётся добавлять

Выбор Wayland-WM — это не только новый конфиг, но и **дополнения** общего
слоя. Правило: X11-путь не ломаем, добавляем ветки и аналоги рядом.

- `scripts/autostart.sh` — добавить Wayland-ветки (gammastep, nm-applet
  --indicator, обои WM) и условия, при которых X11-часть не запускается;
- `scripts/workspaces.sh` — добавить ветку IPC нового WM (hyprctl/swaymsg),
  без `xdotool`;
- `scripts/mouse_utils.sh`, `kblock.py`, `utils.sh lock` — X11-only
  (`xinput`, `Xlib`, `i3lock`): добавить Wayland-аналоги или честно
  зафиксировать «не работает» — но существующее не выпиливать;
- `scripts/screenshot.sh` — Wayland-ветка уже есть (grim/slurp/swappy),
  при необходимости дополнить;
- `scripts/is-x11-session.sh` — добавить распознавание нового WM, если
  X11-only сервисы должны гаснуть;
- systemd: `clipmenud`, `clip-mirror`, `setbg` остаются X11-only; аналоги для
  Wayland — отдельными юнитами (`clip-mirror-wayland` уже есть);
- панель: **добавить** waybar/hyprpanel (модули и палитра — те же), polybar
  не трогать;
- уведомления: добавить mako/swaync; буфер: добавить cliphist + wl-clipboard;
- env: `XKB_*`, `QT_QPA_PLATFORM`, `MOZ_ENABLE_WAYLAND` — способ, при котором
  они попадают в процесс WM (LightDM сорсит `~/.profile`, см. раздел 6);
- `xbindkeys`/`xdotool`-биндинги — добавить эквиваленты в биндингах WM.

Без этого Wayland-сессия «запустится», но половина привычных действий
будет молча не работать.

---

## 2. Инварианты (обязаны сохраниться)

### 2.1 Клавиши: канонический слой

`W` = Super, `A` = Alt. Это эталон i3/qtile; отличия openbox — в разделе 3.3.

| Действие | Клавиши |
|---|---|
| Закрыть окно | `W-S-q` |
| Reload / restart WM | `W-S-r` / `W-C-r` (Wayland: только `W-S-r`) |
| Меню питания / выход | `W-S-p` / `W-C-p` |
| Picom restart (X11) | `W-p` |
| Голосовой ввод | `W-Insert`, `W-F1` |
| Блокировка клавиатуры | `W-Pause` |
| Сменить обои | `W-C-b` |
| xkill / reboot | `C-A-Delete` / `W-C-A-Delete` |
| Мышь: рука / кнопка скролла | `W-C-m` / `W-S-m` |
| dmenu / jgmenu | `W-d` / `W-grave` |
| rofi: drun / run / window | `W-a` / `W-S-a` / `W-Tab` |
| Яркость / температура | `W-S-z` / `W-C-t` |
| Буфер обмена | `W-c` |
| Пароль / сгенерировать | `W-s` / `W-S-s` |
| Громкость | `W-z` |
| Меню столов: перейти / перенести | `W-x` / `W-S-x` |
| Громкость XF86 | `XF86AudioRaiseVolume/LowerVolume/Mute` |
| Скриншот: весь / область / edit | `Print` / `W-Print` / `W-S-Print` |
| Уведомления: закрыть / история | `W-S-n` / `W-C-n` |
| VPN / обновления | `W-S-v` / `W-S-u` |
| Терминал / второй / ranger | `W-Return` / `W-S-Return` / `W-C-Return` |
| Браузер / htop | `W-b` / `W-t` |
| Fn-клавиши | `XF86Explorer/HomePage/Mail/Tools/Calculator` |
| Фокус | `W-arrows`, `W-hjkl` |
| Переместить окно | `W-S-arrows`, `W-S-hjkl` |
| Размер окна | `W-C-arrows`, `W-C-hjkl` |
| Режим ресайза | `W-S-space` |
| Режим отступов (gaps) | `W-C-space` |
| Следующее окно | `A-Tab` |
| Плавающий / fullscreen | `W-S-f` / `W-C-f` |
| Свернуть (если есть) | `W-m` |
| Столы 1..10 / перенести | `W-1..W-0` / `W-S-1..W-S-0` |
| Соседний стол | `A-C-Left/Right`, `A-C-h/l` |
| Скретчпад | `W-BackSpace` (показать/скрыть) |
| Мышь с клавиатуры | `W-Home` (режим) |

Если в новой WM клавиша невозможна — заменить минимально и **явно перечислить**
замены в отчёте.

### 2.2 Рабочие столы

10 столов с номерами и иконками: `1: … 10: ` (иконка — приватный глиф Nerd Font).
Меню столов — общий скрипт `scripts/workspaces.sh change|move`.

### 2.3 Скрипты: контракт

Все действия — через `~/.config/scripts/*`, не инлайном:

| Скрипт | Аргументы / поведение |
|---|---|
| `workspaces.sh` | `change\|move`; список столов берёт у WM (qtile/i3/openbox) |
| `screenshot.sh` | `full\|region\|edit`; X11 и Wayland |
| `volume.sh` | без аргумента — вывод для бара; `change` — меню |
| `brightness.sh` | без аргумента — вывод; `change` — яркость; `temperature` — redshift |
| `power.sh`, `password.sh` | меню (`password.sh generate`) |
| `vpn_singbox.sh` | без аргумента — статус; `change` — toggle |
| `updates.sh` | без аргумента — статус (polybar); `change` — окно |
| `shell.sh` | `alacritty\|terminator`, каталог из `/tmp/whereami` |
| `mouse_utils.sh` | `left_right\|scroll_button` |
| `utils.sh` | `picom\|lock\|desktop` |
| `kblock.py` | блокировка клавиатуры |
| `keyboard.sh` | без аргумента — раскладка; `change` — следующая (Wayland: no-op, переключение только `Alt+Shift`) |
| `autostart.sh` | `<wm>`; общий запуск сессии |
| `is-x11-session.sh` | rc 0 только в X11 (для X11-only сервисов); тип сессии — из `loginctl` |
| `is-wayland-session.sh` | rc 0 только в Wayland (для Wayland-only сервисов) |

Новая WM добавляет свою ветку в `workspaces.sh` (IPC WM) и, при необходимости,
в `autostart.sh`; остальные скрипты переиспользуются.

### 2.4 Палитра

Единственный источник — `~/.config/colorschemes/palette.ini`, секция `[colors]`:

`yellow #ffb52a`, `red #bd2c40`, `green #55aa55`, `light_blue #99d3ff`,
`blue #215578`, `gray #757575` (рамки/фокус), `panel_gray #444444` (акценты
панели), `light_gray #f3f4f5` (стек), `dark_gray #222222`, `white #dfdfdf`,
`black #000000`.

polybar подключает файл через `include-file`, qtile читает `configparser`.
i3 не умеет читать INI — там 5 строк продублированы с комментарием sync.

### 2.5 Панель

Панель — отдельный слой, о нём нельзя забыть при переносе.

- **X11:** polybar.
  - `polybar/base.ini` — палитра через `include-file`, `[bar/base]`, все модули;
  - `polybar/<wm>.conf` — ~10 строк: `include-file = base.ini`,
    `[bar/polybar]`, `inherit = bar/base`, `modules-left`;
  - запуск: `polybar/polybar.sh <wm>` из autostart;
  - `set_configs.sh` подставляет имена интерфейсов в `base.ini`.
- **Модули (смысл сохранять):**
  - слева — jgmenu + рабочие столы/раскладка (i3: `i3_workspaces`,
    `i3_layout`, `i3_mode`; openbox: `minimize`, `ewmh`);
  - центр — `polywins`;
  - справа — `xkeyboard`, `pulseaudio`, `brightness`, `temperature`,
    `memory_htop`, `filesystem`, `singbox`, `yay_update`, `date_click`;
  - трей — справа.
- **Клики:** столы — `workspaces.sh change|move`; громкость — mute/меню/шаг;
  часы — gsimplecal; память — htop; диск — ncdu.
- **Новая X11 WM:** добавить `<wm>.conf` (10 строк) + ветку в `polybar.sh`
  и в autostart. Если у WM свой бар (как у qtile) — решить явно: свой или
  polybar, не держать два.
- **Wayland WM:** polybar не использовать; добавить waybar/hyprpanel
  (модули те же, палитра из `palette.ini`, клики через IPC нового WM).
  polybar для X11-сессий не трогать.
- **Трей:** polybar — X11 tray; qtile в Wayland — `widget.StatusNotifier`
  (ядро qtile, extras не нужен), `Systray` только в X11;
  в waybar — модуль `tray` (StatusNotifier).

### 2.6 Автозапуск

`~/.config/scripts/autostart.sh <wm>`: общие апплеты, X11-ветка (picom,
polybar по WM, feh, redshift, клип-сервисы) и Wayland-ветка (gammastep,
nm-applet --indicator, `wl-paste --watch cliphist store`). WM-локальные
файлы — тонкие обёртки. `gammastep` живёт только в Wayland: X11-ветка
убирает оставшийся процесс (`pkill -x gammastep`), Wayland-ветка делает то
же перед запуском, чтобы не копить дубли между сессиями.

### 2.7 Терминалы и приложения

alacritty — основной, terminator — второй (split). Firefox, htop,
`W-C-Return` = ranger. В openbox исторически основной был terminator;
сейчас alacritty на `W-Return`, terminator на `W-S-Return`.

### 2.8 Сервисы (systemd --user)

`clipmenud`, `clip-mirror` — только X11 (`ExecCondition=is-x11-session.sh`).
`clip-mirror-wayland` — зеркало CLIPBOARD → PRIMARY для Wayland
(`ExecCondition=is-wayland-session.sh`): `wl-paste --watch` + `wl-copy --primary`,
нужно для вставки `Shift+Insert` после копирования из TUI (OSC 52 пишет только
в CLIPBOARD). `setbg` — `feh`, только X11. `yay_update`,
`firefox-bookmarks-backup`, `gigaam-dictate` — от WM не зависят.

---

## 3. Существующие WM: что уникально

### 3.1 qtile (X11 и Wayland)

- Python, разбит на блоки: `config.py` (entry, hooks, screens, wm-переменные),
  `common.py` (mod/alt, палитра, scripts, lazy-функции), `keys.py`,
  `groups.py` (группы+ScratchPad, layouts, floating), `bar.py` (виджеты и бар).
- Столы — `Group("1: ")…`, ScratchPad исключён из нумерации; переключение —
  `group.toscreen()`; перенос — `togroup(..., switch_group=True)`.
- Свой бар (не polybar): `widget.Systray` в X11, `widget.StatusNotifier`
  в Wayland (трей через SNI).
- Wayland: `wl_input_rules` (раскладка, ускорение, кнопка скролла), обои в
  `Screen`, backend встроен (python-pywlroots не нужен).
- Проверка: `qtile check -c <config>`; reload перезагружает и подмодули.
- IPC: `qtile cmd-obj`; каждый вызов — отдельный процесс (~0,85 с), поэтому
  в скриптах минимизировать число вызовов.

### 3.2 i3

- Разбит: `config` (entry: `$mod`, `$alt`, имена `$workspace1..10`, font,
  `floating_modifier`, include, exec), `appearance.conf`, `keys.conf`,
  `apps.conf` (assign/for_window).
- Важно: переменные, определённые в include, **не видны в родителе** —
  поэтому `$mod`/`$workspace*` живут в entry, а include'ы только используют.
- Режимы (resize/gaps/мышь) — в `keys.conf`.
- Проверка: `i3 -C -c config`; IPC `i3-msg`.
- `move_window.sh` и `workspaces.sh` читают `set $workspace` из `config`;
  `show_binding.sh` грепает `config` и `keys.conf` — при переименовании файлов
  обновить.

### 3.3 openbox (только плавающий, отдельная история)

- `rc.xml` — entry + мелкие секции + `<xi:include>` на `theme.xml`,
  `keyboard.xml`, `mouse.xml`, `applications.xml`. Один элемент на файл,
  каждый фрагмент — самостоятельный XML с `xmlns`.
- 4 десктопа; `W-1..4` и `W-S-1..4` (SendToDesktop с follow), `W-F1..F4` —
  алиасы. `W-space` — показать рабочий стол, `W-S-space` — окно на 100 %,
  `W-S-arrows` — привязка к половинам экрана.
- Нет `W-m`, `W-S-m`, скретчпада и resize-режима — это нормально для плавающего WM.
- Терминалы: `W-Return` = alacritty, `W-S-Return` = `terminator -m`.
- `menu.xml` генерируется `menu_maker.sh` (sed по номерам строк — хрупко;
  при перегенерации проверять).
- Автозапуск: `openbox-autostart` умеет `autostart.sh`; XDG-autostart
  (`/etc/xdg/autostart`) тоже срабатывает, дубли гасятся самими приложениями.
- Проверка: `xmllint --noout --xinclude rc.xml`; `openbox --reconfigure`.

### 3.4 polybar

- `base.ini`: цвета через include, `[bar/base]`, модули; мёртвые
  (`cpu/memory/vpn/openvpn/wireguard/date`) — в конце, закомментированы.
- `i3.conf`/`openbox.conf` — только `modules-left`; `set_configs.sh`
  подставляет имена интерфейсов в `base.ini`.
- `wm-restack` выключен (полноэкранное видео не перекрывается).

### 3.5 Цвета

`colorschemes/palette.ini` — источник. Задел: файл можно заменить симлинком
на другую схему, конфиги не меняются.

---

## 4. Алгоритм для новой WM

### 4.1 Пакеты — до конфигов

Агент сначала выдаёт команды установки и только после подтверждения
пользователя пишет конфиги.

Правила:
- проверить, что уже установлено (`pacman -Q`), и не предлагать лишнего;
- имена пакетов — точные для Arch, проверенные (`pacman -Ss`/`-Si`), без
  выдуманных названий; AUR — помечать отдельно;
- **AUR-пакеты согласуются отдельно и сводятся к минимуму**; в плане
  Wayland их ноль;
- разделить «обязательно» и «опционально»; объяснить, зачем каждый;
- **агент не устанавливает ничего сам**: выдаёт готовые команды
  (`sudo pacman -S ...`), пользователь выполняет их и подтверждает;
- после подтверждения — проверка версии/наличия и только затем конфиги.

Минимальный набор для проверки:
- WM/композитор и его session-файл;
- порталы: `xdg-desktop-portal` + backend (hyprland/gtk);
- панель: waybar/hyprpanel (Wayland) или polybar (X11, уже есть);
- уведомления (mako/swaync), буфер (cliphist + wl-clipboard);
- lock/idle (hyprlock/hypridle), обои (hyprpaper/swaybg);
- polkit-агент, шрифты/иконки (Nerd Font), `qt5/6-wayland`;
- `xorg-xwayland`, если нужны X11-приложения;
- из уже имеющегося: rofi (wayland), grim/slurp/swappy, pactl,
  brightnessctl, gammastep — не дублировать.

Пример для Hyprland (проверить актуальность): `hyprland`,
`xdg-desktop-portal-hyprland`, `waybar`, `mako`, `cliphist`, `wl-clipboard`,
`hyprlock`, `hypridle`, `hyprpaper`, `hyprpolkitagent`, `qt5-wayland`,
`qt6-wayland`, `xorg-xwayland`.

### 4.2 Порядок работ

1. Прочитать этот файл и конфиги трёх WM.
2. Проверить версию/доки целевой WM **живьём** (синтаксис, IPC, фичи).
3. Выдать команды установки (4.1) и дождаться, пока пользователь установит
   и подтвердит.
4. Определить backend (X11/Wayland) и составить таблицу:
   «каноническая фича → возможно / заменяется на X / невозможно».
5. Разбить конфиг по блокам, зеркально текущим:
   entry → appearance → keys → rules/apps → **bar** → session/startup.
   Бар: X11 — добавить `<wm>.conf` к polybar; Wayland — waybar/hyprpanel
   с той же палитрой и модулями.
6. Переиспользовать скрипты; добавить WM-ветки в `workspaces.sh`,
   `autostart.sh`, при X11-only сервисах — `is-x11-session.sh`.
7. Session-файл: `Exec=` напрямую (не через systemd-юнит, если юнитов нет),
   не перезаписывать пакетные файлы в `/usr/share`.
8. Wayland: env для порталов и нативных приложений (`XKB_*`, `QT_QPA_PLATFORM`,
   `MOZ_ENABLE_WAYLAND`), проверять по `/proc/<pid>/environ`, а не на веру.
9. Прогнать критерии приёмки (раздел 7).
10. Отчёт: пакеты, что изменено, что заменено, что не работает;
    репо — только по команде.

---

## 5. Замены для Wayland

| X11 | Wayland-аналог |
|---|---|
| picom | композитор WM (встроен) |
| polybar | waybar / hyprpanel |
| dunst | mako / swaync |
| clipmenu | cliphist + wl-clipboard |
| xdotool (мышь) | `hyprctl`/`ydotool` (ограниченно) |
| xkill | закрытие окна средствами WM |
| feh (обои) | обои WM (hyprpaper/swaybg/qtile) |
| xbindkeys | биндинги WM |
| i3lock | hyprlock/swaylock |
| redshift | gammastep / hyprsunset |
| xinput (мышь) | конфиг устройства WM |

---

## 6. Подводные камни (проверено на этой системе)

- Пакетный `qtile.desktop` в Arch 0.37.1 — обычный `Exec=qtile start`;
  systemd-лаунчер из другой сборки требует `qtile.service`/`qtile-session.target`,
  которых нет, и сессия мгновенно умирает. Использовать прямые `Exec=`.
- `pacman` перезаписывает файлы в `/usr/share` — свои session-файлы держать
  вне пакетных путей (например, `/usr/share/lightdm/sessions/`).
- i3: переменные из include не видны в родителе.
- openbox: XInclude вставляет один элемент; обёртки-группы не годятся.
- qtile reload перезагружает подмодули каталога конфига.
- LightDM сорсит `$HOME/.profile` в обеих сессиях: `/etc/lightdm/Xsession`,
  строки 29-30 и 38-39. `XDG_SESSION_DESKTOP=qtile-wayland` совпадает с regex
  `(qtile|i3|openbox)`, поэтому Wayland-ветка env применяется. Параметр
  `XDG_CURRENT_DESKTOP` пакетным `qtile-wayland.desktop` не задаётся —
  он экспортируется в `~/.profile`.
- `XDG_SESSION_TYPE` не задан при `startx`: autostart трактует это как X11
  (`is_x11` по умолчанию), иначе X11-команды не запустились бы.
- `/proc/<qtile>/environ` в Wayland читается пустым (NUL-байты без пар
  `VAR=value`), поэтому проверка сессии по `WAYLAND_DISPLAY` в environ всегда
  давала «X11» и поднимала X11-only сервисы в Wayland. Тип сессии берём у
  `loginctl show-session`, а сокет `wayland-*` — только как фолбэк.
- dunst на Wayland работает через D-Bus + XWayland: уведомления приходят
  по D-Bus, а не через X11; `dunstctl` рабочий — замена на mako/swaync
  не обязательна.
- Моста буфера X11↔Wayland в qtile-Wayland нет: X11↔X11 и Wayland↔Wayland
  работают, кросс-буфер — нет. Поэтому обязателен Wayland-менеджер буфера
  (cliphist + wl-clipboard) вместо clipmenu.
- X11-only: `xdotool`, `xkill`, `clipmenu`, `feh`, `xbindkeys`, `xinput`,
  `numlockx`, `xset`.

### 6.1 Qtile: Wayland

Сделано в живых конфигах: трей — `widget.StatusNotifier()` из ядра qtile
(extras не нужен), буфер — `cliphist` + `wl-copy` на `W-c`, обои —
`qtile cmd-obj -o screen -f set_wallpaper -a <file> fill`, температура —
`gammastep -P -O <temp>`, пароли — `wl-copy -n`.

Зеркало CLIPBOARD → PRIMARY для `Shift+Insert` — `clip-mirror-wayland.service`
(`wl-paste --watch` + `wl-copy --primary`, пустой буфер PRIMARY не затирает);
X11-аналог `clip-mirror` работает через `clipnotify`/`xclip`.

Раскладка: переключение — `Alt+Shift` через xkb (`grp:alt_shift_toggle`).
Индикатор в баре читает ScrollLock LED USB-клавиатуры
(`/sys/class/leds/input4::scrolllock/brightness`): wlroots сам обновляет LED
при смене модификаторов (`wlr_keyboard_notify_modifiers` →
`keyboard_led_update`), поэтому индикатор показывает реальную группу,
пока активна эта клавиатура. Клик по индикатору в Wayland — no-op
(`keyboard.sh change` выходит без действий): `xkb-switch` работает только
с X11, а `wtype` не подходит — у каждого `wlr_keyboard` свой xkb-state
(keyboard_group в qtile нет), и событие виртуальной клавиатуры меняет группу
только у неё. `set_keymap` применяется ко всем клавиатурам, но LED не
обновляет, поэтому клик через него оставлял бы индикатор врущим. Патч qtile
не делаем — решено не пересобирать пакет.

`restart` (`W-C-r`) в Wayland не поддерживается бэкендом
(`supports_restarting = False`, `CommandError`), поэтому клавиша не
объявлена; перезагрузка конфига — `W-S-r`.

Календарь: `gsimplecal` (XWayland) в Wayland открывался по центру экрана —
qtile игнорирует X11-запрос позиции окна. В `config.py` добавлен хук
`client_managed`, который через 0.2 с ставит окно под виджетом часов
(`clock.offsetx`, `bar.height + 15`). Матчинг по имени окна: `wm_class`
на момент хука ещё пуст. `gsimplecal` без аргумента при повторном запуске
останавливает уже открытый экземпляр (start/stop, так в его `--help`).

Невозможно или не переносится: скругления и тени (picom), `xkill`,
`kblock`, `xinput` в рантайме, «мышь на клавиатуре» (`xdotool`), блокировка
экрана, мост буфера X11↔Wayland. Понятия `restart` в Wayland нет
(композитор не перезапускается; для перезагрузки конфига — `reload_config`,
клавиша `W-C-r` не объявлена). Пакет `wtype` после отказа от клика
по раскладке не используется.

---

## 7. Критерии приёмки

- [ ] терминалы: `W-Return`, `W-S-Return`, `W-C-Return`;
- [ ] меню: `W-d`, `W-a`, `W-S-a`, `W-Tab`, `W-grave`;
- [ ] столы: `W-1..0`, `W-S-1..0`, `W-x`, `W-S-x`;
- [ ] окна: фокус/перенос/размер, `W-S-space`, `W-C-space`, `A-Tab`;
- [ ] `Print`/`W-Print`/`W-S-Print`, громкость, яркость, VPN, обновления;
- [ ] reload/restart/выход; меню питания (Wayland: restart недоступен, только reload);
- [ ] бар: модули, палитра, клики (столы/громкость/часы), трей;
- [ ] Wayland: трей через StatusNotifier/tray-модуль, X11-часть не сломана;
- [ ] автозапуск после логина: апплеты по одному, без дублей;
- [ ] session-файл стартует из LightDM; повторный вход работает;
- [ ] в логах нет ошибок include/конфига.

---

## 8. Шаблон запроса для новой сессии

```text
Прочитай ~/.config/docs/wm-parity.md — это инструкция и описание текущих WM.
Хочу поставить <WM> и получить конфиг с тем же поведением и такой же
разбивкой по блокам.

Сначала: проверь версию/документацию <WM>, перечисли пакеты для установки
(отметь уже установленные, раздели обязательные и опциональные), дай готовые
команды установки и таблицу «фича → возможно/замена/невозможно».
НЕ запускай sudo и не устанавливай пакеты сам — я установлю и подтвержу.
Ничего не меняй без согласования.
Клавиши — по канонической таблице; отличия и замены перечислить явно.
Рабочие конфиги живые; репозиторий ~/tmp/archlinux не трогать.
После работы: проверка по разделу 7 и список изменённых файлов.
```
