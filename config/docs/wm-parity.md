# WM parity: как настроить новую WM в системе

Документ для агента, который в новой сессии настраивает ещё один оконный
менеджер. Цель — сохранить привычное поведение, структуру конфигов и слой
скриптов. Факты о целевой WM проверять живьём (версия, документация), а не по
памяти.

## 0. Как пользоваться

1. Дать агенту этот файл и название новой WM.
2. Агент читает этот документ **и** существующие конфиги (они — источник деталей).
3. Сначала план и список того, что в новой WM невозможно/заменяется, затем правки.
4. Рабочий шаблон запроса — в разделе 8.

Направления развития (идеи, не руководство) — `wm-ideas.md`.

### 0.1 Жёсткие запреты

- **Агент не устанавливает пакеты.** `sudo`, `pacman -S/-U`, AUR-хелперы,
  `pip install`, `cargo install` и любые установки — запрещены. Агент только
  выдаёт точные команды, пользователь выполняет их сам.
- **Установка чего-либо вне `/tmp` для проверок запрещена.** Эксперименты —
  только в `/tmp`; система и пакеты меняются исключительно пользователем.
- `sudo` не запускать вообще, даже «посмотреть».
- После команд установки агент ждёт подтверждения пользователя и только
  потом пишет конфиги.

## 1. Контекст системы

- Arch Linux, Python 3.14, LightDM; конфиги — в `~/.config` (рабочие файлы).
- `~/tmp/archlinux` — ручной слепок: не менять без отдельной явной команды,
  после работы сообщить список изменённых файлов для переноса.
- Версии: qtile 0.37.1, i3 4.25.1, openbox 3.6.1, polybar 3.7.2,
  alacritty 0.17, terminator 2.1.6, rofi 2.1.2 (wayland), dunst.
- Сессии: X11 — i3, openbox, qtile; Wayland — qtile. Session-файл — свой,
  с `Exec=` напрямую; пакетные файлы не перезаписывать (раздел 6).

### 1.1 Текущая сборка заточена под X11

Обвес и сервисы рассчитаны на X11; Wayland-ветка автозапуска минимальна
(gammastep, `nm-applet --indicator`, `wl-paste --watch cliphist store`; обои —
`config.py`/`setbg-wayland.sh`). Для Wayland-WM нужны замены (раздел 5) и
отдельные юниты (раздел 2.8) — это проговаривают до правок.

### 1.2 Wayland: что добавить

Правило: X11-путь не ломаем, добавляем ветки и аналоги рядом.

- `autostart.sh` — Wayland-ветка и условия, чтобы X11-часть не запускалась;
- `workspaces.sh` — IPC нового WM (hyprctl/swaymsg), без `xdotool`;
- `mouse_utils.sh`, `kblock.py`, `utils.sh lock` — X11-only (`xinput`, `Xlib`,
  `i3lock`): добавить аналоги или зафиксировать «не работает»;
- `screenshot.sh` — Wayland-ветка (grim/slurp/swappy) уже есть;
- `session-type.sh` — распознавать новый WM, чтобы гасить X11-only сервисы;
- systemd: Wayland-аналоги X11-only юнитов — отдельными юнитами.

Иначе часть действий молча не работает. Замены панели, уведомлений, буфера
и env — в разделе 5.

## 2. Инварианты (обязаны сохраниться)

### 2.0 Кросс-WM безопасность (главный инвариант)

Правка для одного окружения не должна ломать другое: qtile Wayland ↔ qtile X11,
i3, openbox — и так же для любой **будущей** WM (Hyprland, niri и т.д.).
Многие файлы общие (`scripts/`, `autostart.sh`, systemd-юниты, polybar),
поэтому правило действует в обе стороны.

1. **Ветвление, а не замена.** Новое поведение — внутри `qtile.core.name ==
   "wayland"` / `XDG_SESSION_TYPE` / `session-type.sh`; существующая ветка
   остаётся без изменений.
2. **Общий файл — проверяй всех потребителей**: qtile (оба backend), i3,
   openbox, polybar, systemd. Если файл общий — меняется только аддитивно.
3. **systemd:** гейт через `session-type.sh x11|wayland`; `ExecStart` и смысл
   юнита для других сессий не меняются.
4. **Проверка до «готово»:** статический паритет для незатронутых окружений
   (набор команд/биндингов не изменился) + живой прогон в затронутом. Если
   менялся общий файл — отдельно проверяется его код-путь в остальных WM.
5. **Отчёт:** строка «Влияние: qtile Wayland — …; qtile X11 / i3 / openbox —
   не затронуто (или как именно)».
6. **Перед правкой общего файла** — бэкап/снимок, откат одной командой.
7. **Новая WM добавляется аддитивно**: свои конфиги, ветки и session-файл;
   общие скрипты получают новый backend-бранч, старые не переписываются.
   После её появления qtile X11/Wayland, i3 и openbox остаются в матрице
   приёмки — их поведение проверяется наравне с новой WM.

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
| `workspaces.sh` | `change\|move`; список столов у WM (qtile/i3/openbox) |
| `screenshot.sh` | `full\|region\|edit`; X11 и Wayland |
| `volume.sh` | без аргумента — вывод для бара; `change` — меню |
| `brightness.sh` | без аргумента — вывод; `change` — яркость; `temperature` — redshift (X11) / gammastep (Wayland) |
| `power.sh`, `password.sh` | меню (`password.sh generate`) |
| `vpn_singbox.sh` | без аргумента — статус; `change` — toggle |
| `updates.sh` | без аргумента — статус (polybar); `change` — окно |
| `shell.sh` | `alacritty\|terminator`, каталог из `/tmp/whereami` |
| `mouse_utils.sh` | `left_right\|scroll_button` |
| `utils.sh` | `picom\|lock\|desktop` |
| `kblock.py` | блокировка клавиатуры |
| `keyboard.sh` | раскладка; `change` — следующая (Wayland: no-op, только `Alt+Shift`) |
| `clipboard.sh` | Wayland (`W-c`): история `cliphist` через rofi, выбор → `wl-copy` |
| `setbg-wayland.sh` | Wayland: обои (`W-C-b`); в qtile — также `config.py` |
| `clip-mirror-wayland.sh` | Wayland: зеркало CLIPBOARD → PRIMARY для `Shift+Insert` |
| `session-type.sh` | `x11\|wayland`: rc 0 при совпадении с типом из `loginctl` |
| `autostart.sh` | `<wm>`; общий запуск сессии |

`move_window.sh` и `show_binding.sh` — в `~/.config/i3/`, не в `scripts/` (3.2).
Новая WM добавляет ветку в `workspaces.sh` и `autostart.sh`; прочее переиспользуется.

### 2.4 Палитра

Единственный источник — `~/.config/colorschemes/palette.ini`, секция `[colors]`:

`yellow #ffb52a`, `red #bd2c40`, `green #55aa55`, `light_blue #99d3ff`,
`blue #215578`, `gray #757575` (рамки/фокус), `panel_gray #444444` (панель),
`light_gray #f3f4f5` (стек), `dark_gray #222222`, `white #dfdfdf`, `black #000000`.

polybar подключает файл через `include-file`, qtile читает `configparser`;
i3 не умеет читать INI — там цвета продублированы вручную с комментарием sync.

### 2.5 Панель

Панель — отдельный слой, о нём нельзя забыть при переносе.

- **X11:** polybar.
  - `polybar/base.ini` — палитра через `include-file`, `[bar/base]`, все модули.
    Мёртвые (`cpu/memory/vpn/openvpn/wireguard/date`) — в конце, закомментированы;
    `wm-restack` выключен (полноэкранное видео не перекрывается);
  - `polybar/<wm>.conf` — небольшой файл: `include-file = base.ini`,
    `[bar/polybar]`, `inherit = bar/base`, `modules-left`;
  - запуск: `polybar/polybar.sh <wm>` из autostart;
  - `set_configs.sh` подставляет имена интерфейсов в `base.ini`.
- **Модули (смысл сохранять):**
  - слева — jgmenu + столы/раскладка (i3: `i3_workspaces`, `i3_layout`,
    `i3_mode`; openbox: `minimize`, `ewmh`);
  - центр — `polywins`;
  - справа — `xkeyboard`, `pulseaudio`, `brightness`, `temperature`,
    `memory_htop`, `filesystem`, `singbox`, `yay_update`, `date_click`;
  - трей — справа.
- **Клики:** столы — `workspaces.sh change|move`; громкость — mute/меню/шаг;
  часы — gsimplecal; память — htop; диск — ncdu.
- **Новая X11 WM:** `<wm>.conf` + ветка в `polybar.sh` и autostart. Если у WM
  свой бар (как у qtile) — решить: свой или polybar, не держать два.
- **Wayland WM:** polybar не использовать; waybar/hyprpanel с теми же модулями
  и палитрой из `palette.ini`, клики через IPC WM; X11-полибар не трогать.
- **Трей:** polybar — X11 tray; qtile в Wayland — `StatusNotifier`
  (ядро qtile, extras не нужен), `Systray` только в X11;
  в waybar — модуль `tray` (StatusNotifier).

### 2.6 Автозапуск

`~/.config/scripts/autostart.sh <wm>`: общие апплеты, X11-ветка (picom,
polybar по WM, feh, redshift, клип-сервисы) и Wayland-ветка (gammastep,
`nm-applet --indicator`, `wl-paste --watch cliphist store`; обои —
`setbg-wayland.sh`). WM-локальные файлы — тонкие обёртки. `gammastep` живёт
только в Wayland: обе ветки перед запуском гасят дубли через `pkill -x gammastep`.

### 2.7 Терминалы и приложения

alacritty — основной (`W-Return`), terminator — второй (`W-S-Return`,
в openbox `terminator -m`), `W-C-Return` — ranger. Firefox и htop — на своих
клавишах (таблица 2.1).

### 2.8 Сервисы (systemd --user)

`clipmenud`, `clip-mirror` — только X11 (`ExecCondition=session-type.sh x11`).
`clip-mirror-wayland` — зеркало CLIPBOARD → PRIMARY для Wayland
(`ExecCondition=session-type.sh wayland`): `wl-paste --watch` + `wl-copy --primary`
для `Shift+Insert` после копирования из TUI (OSC 52 пишет только в CLIPBOARD).
`setbg` — `feh`, только X11; `yay_update`, `firefox-bookmarks-backup`,
`gigaam-dictate` — от WM не зависят. Тип сессии — `loginctl show-session -p Type`.

## 3. Существующие WM: что уникально

### 3.1 qtile (X11 и Wayland)

- Python, блоки: `config.py` (entry, hooks, screens), `common.py` (mod/alt,
  палитра, скрипты), `keys.py`, `groups.py` (группы, ScratchPad, layouts,
  floating), `bar.py` (виджеты и бар).
- Столы — группы `1: …`, ScratchPad вне нумерации; переключение и перенос —
  через IPC WM.
- Свой бар (не polybar): SNI-трей в Wayland, X11-трей в X11.
- Wayland: правила ввода (раскладка, ускорение, кнопка скролла), обои в
  `Screen`, backend встроен (python-pywlroots не нужен).
- Проверка: `qtile check -c <config>`; reload перезагружает подмодули.
  IPC `qtile cmd-obj` — вызовы дорогие, минимизировать их число в скриптах.

### 3.2 i3

- Разбит: `config` (entry: `$mod`, `$alt`, `$workspace1..10`, font,
  `floating_modifier`, include, exec), `appearance.conf`, `keys.conf`,
  `apps.conf` (assign/for_window); режимы resize/gaps/мышь — в `keys.conf`.
- Переменные из include **не видны в родителе** — `$mod`/`$workspace*` живут
  в entry, include'ы только используют.
- Проверка: `i3 -C -c config`; IPC `i3-msg`.
- `move_window.sh`, `workspaces.sh` читают `$workspace` из `config`;
  `show_binding.sh` грепает `config` и `keys.conf`. Все три — в
  `~/.config/i3/`, не в `scripts/`; при переименовании файлов обновить.

### 3.3 openbox (только плавающий)

- `rc.xml` — entry + секции + `<xi:include>` на `theme.xml`, `keyboard.xml`,
  `mouse.xml`, `applications.xml`. Один элемент на файл, каждый фрагмент —
  самостоятельный XML с `xmlns`.
- 4 десктопа; `W-1..4`, `W-S-1..4` (SendToDesktop с follow), `W-F1..F4` —
  алиасы. `W-space` — показать стол, `W-S-space` — окно на 100 %,
  `W-S-arrows` — привязка к половинам экрана.
- Нет `W-m`, `W-S-m`, скретчпада и resize-режима — нормально для плавающего WM.
- Терминалы: `W-Return` = alacritty, `W-S-Return` = `terminator -m`.
- `menu.xml` генерируется `menu_maker.sh` (sed по номерам строк — хрупко).
- Автозапуск: `openbox-autostart` умеет `autostart.sh`; XDG-autostart
  (`/etc/xdg/autostart`) тоже срабатывает, дубли гасятся приложениями.
- Проверка: `xmllint --noout --xinclude rc.xml`; `openbox --reconfigure`.

## 4. Алгоритм для новой WM

### 4.1 Пакеты — до конфигов

Агент выдаёт команды установки и только после подтверждения пишет конфиги.

- проверить уже установленное (`pacman -Q`), не предлагать лишнего;
- точные имена пакетов для Arch (`pacman -Ss`/`-Si`), AUR — отдельно;
- **AUR согласуются отдельно и сводятся к минимуму**; в плане Wayland их ноль;
- разделить «обязательно» и «опционально», объяснить каждый;
- **агент не устанавливает ничего сам**: готовые команды (`sudo pacman -S ...`)
  выполняет пользователь и подтверждает; затем проверка версии и конфиги.

Минимальный набор для проверки:

- WM/композитор + session-файл; порталы `xdg-desktop-portal` + backend
  (hyprland/gtk); polkit-агент; `xorg-xwayland` для X11-приложений;
- панель (waybar/hyprpanel либо уже имеющийся polybar), уведомления
  (mako/swaync), буфер (cliphist + wl-clipboard);
- lock/idle (hyprlock/hypridle), обои (hyprpaper/swaybg);
- шрифты/иконки (Nerd Font), `qt5/6-wayland`;
- из уже имеющегося: rofi (wayland), grim/slurp/swappy, pactl,
  brightnessctl, gammastep — не дублировать.

Пример для Hyprland (проверить актуальность): `hyprland`, `xdg-desktop-portal-hyprland`,
`waybar`, `mako`, `cliphist`, `wl-clipboard`, `hyprlock`, `hypridle`, `hyprpaper`,
`hyprpolkitagent`, `qt5-wayland`, `qt6-wayland`, `xorg-xwayland`.

### 4.2 Порядок работ

1. Прочитать файл и конфиги трёх WM; проверить версию/доки целевой WM живьём.
2. Выдать команды установки (4.1) и дождаться подтверждения пользователя.
3. Определить backend (X11/Wayland) и таблицу:
   «каноническая фича → возможно / заменяется на X / невозможно».
4. Разбить конфиг по блокам: entry → appearance → keys → rules/apps →
   **bar** → session/startup. Бар: X11 — `<wm>.conf` к polybar; Wayland —
   waybar/hyprpanel с той же палитрой и модулями.
5. Переиспользовать скрипты; WM-ветки в `workspaces.sh`, `autostart.sh`,
   `session-type.sh`.
6. Session-файл: `Exec=` напрямую, свой файл; пакетные в `/usr/share`
   не перезаписывать (раздел 6).
7. Wayland: env для порталов и приложений (`XKB_*`, `QT_QPA_PLATFORM`,
   `MOZ_ENABLE_WAYLAND`); тип сессии — `loginctl show-session -p Type`.
8. Прогнать критерии (раздел 7); отчёт: пакеты, изменения, замены,
   что не работает; репо — только по команде.

## 5. Замены для Wayland

| X11 | Wayland-аналог |
|---|---|
| picom | композитор WM (встроен) |
| polybar | waybar / hyprpanel |
| dunst | mako / swaync (опция: в qtile-Wayland dunst работает через D-Bus) |
| clipmenu | cliphist + wl-clipboard |
| xdotool (мышь) | `hyprctl`/`ydotool` (ограниченно) |
| xkill | закрытие окна средствами WM |
| feh (обои) | обои WM (hyprpaper/swaybg/qtile) |
| xbindkeys | биндинги WM |
| i3lock | hyprlock/swaylock |
| redshift | gammastep / hyprsunset |
| xinput (мышь) | конфиг устройства WM |

## 6. Подводные камни

- Пакетный `qtile.desktop` в Arch содержит прямой `Exec=qtile start`;
  лаунчер из другой сборки может требовать отсутствующих юнитов — использовать `Exec=`.
- LightDM ищет сессии в `/usr/share/lightdm/sessions`, `/usr/share/xsessions`,
  `/usr/share/wayland-sessions`; свой файл — `Exec=`, пакетные не трогать.
- i3: переменные из include не видны в родителе.
- openbox: XInclude вставляет один элемент, обёртки-группы не годятся.
- qtile reload перезагружает подмодули каталога конфига.
- LightDM сорсит `$HOME/.profile` в обеих сессиях;
  `XDG_SESSION_DESKTOP=qtile-wayland` попадает под общий regex, поэтому
  Wayland-ветка env применяется; `XDG_CURRENT_DESKTOP` задаётся в `~/.profile`.
- `XDG_SESSION_TYPE` не задан при `startx`: autostart трактует это как X11.
- В Wayland `/proc/<qtile>/environ` не источник для определения сессии —
  `loginctl show-session -p Type`, сокет `wayland-*` — фолбэк.
- dunst на Wayland работает через D-Bus (`dunstctl`); mako/swaync — опция.
- Моста буфера X11↔Wayland нет: нужен cliphist + wl-clipboard вместо clipmenu.
- X11-only: `xdotool`, `xkill`, `clipmenu`, `feh`, `xbindkeys`, `xinput`,
  `numlockx`, `xset`.

### 6.1 Qtile: Wayland

- Трей — `StatusNotifier` из ядра qtile, extras не нужен.
- Буфер — `cliphist` + `wl-copy` на `W-c`; зеркало PRIMARY — `clip-mirror-wayland.sh`.
- Обои — `set_wallpaper`; конфиг — `config.py`/`setbg-wayland.sh` (`W-C-b`).
- Раскладка — `Alt+Shift` через xkb; индикатор читает LED клавиатуры,
  клик по индикатору — no-op.
- `restart` недоступен: только `reload` (`W-S-r`), `W-C-r` не объявляется.
- Температура: гаммой владеет один клиент; смена — перезапуск
  `gammastep -O <temp>`, параллельный one-shot получает «Zero outputs».
- `gsimplecal` позиционируется хуком под часами.

Не переносятся: скругления и тени (picom), `xkill`, блокировка клавиатуры,
`xinput` в рантайме, «мышь с клавиатуры», блокировка экрана, мост буфера.

## 7. Критерии приёмки

- [ ] другие сессии и WM не затронуты: qtile X11, qtile Wayland, i3, openbox
      (и любая ранее добавленная WM);
- [ ] терминалы: `W-Return`, `W-S-Return`, `W-C-Return`;
- [ ] меню: `W-d`, `W-a`, `W-S-a`, `W-Tab`, `W-grave`;
- [ ] столы: `W-1..0`, `W-S-1..0`, `W-x`, `W-S-x`;
- [ ] окна: фокус/перенос/размер, `W-S-space`, `W-C-space`, `A-Tab`;
- [ ] `Print`/`W-Print`/`W-S-Print`, громкость, яркость, VPN, обновления;
- [ ] reload/restart/выход; меню питания (Wayland: только reload);
- [ ] бар: модули, палитра, клики (столы/громкость/часы), трей;
- [ ] Wayland: трей через StatusNotifier/tray-модуль, X11-часть не сломана;
- [ ] автозапуск после логина: апплеты по одному, без дублей;
- [ ] session-файл стартует из LightDM; повторный вход работает;
- [ ] в логах нет ошибок include/конфига.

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
