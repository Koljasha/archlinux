# WM parity: как настроить новую WM в системе

Документ для агента, который в новой сессии настраивает ещё один оконный
менеджер. Цель — сохранить привычное поведение, структуру конфигов и слой
скриптов. Факты о целевой WM проверять живьём (версия, документация), а не по
памяти.

## 0. Как пользоваться

Дать агенту файл и имя новой WM; читать этот документ **и** живые конфиги.
Сначала — план и таблица «возможно / заменяется / невозможно», затем правки.
Порядок работ — §4.2, шаблон запроса — §8; идеи — `wm-ideas.md`.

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
- Версии: qtile 0.37.1, i3 (i3-wm) 4.25.1, openbox 3.6.1, polybar 3.7.2,
  alacritty 0.17, terminator 2.1.6, rofi 2.1.2 (сборка с Wayland),
  dunst 1.13.2.
- Сессии: X11 — i3, openbox, qtile; Wayland — qtile. Session-файл — свой,
  с `Exec=` напрямую; пакетные файлы не перезаписывать (раздел 6).

### 1.1 Wayland: отличия

Wayland-ветка автозапуска минимальна: gammastep, `nm-applet --indicator`,
`wl-paste --watch cliphist store`, обои — `config.py`/`setbg.sh`.
X11-путь не ломать: новое добавлять backend-ветками рядом с существующими.
Контракт скриптов — §2.3, замены X11→Wayland — §5, env и тип сессии — §6,
что не переносится — §6.1.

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
5. **Отчёт:** строка «Влияние: <затронутая сессия> — …; незатронутые окружения —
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
| dmenu / menu.sh (rofi) | `W-d` (только X11) / `W-grave` |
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

Мышь с клавиатуры (`W-Home`, `xdotool`) есть только в X11 — qtile и i3.
В Wayland и в новых WM её не реализуем: в qtile Wayland уже нет, в новых
не предлагать.

Меню (`W-grave`, клик по иконке в баре) — `menu.sh` на rofi-dmenu с темой
`~/.config/rofi/menu.rasi`. Конфиг `~/.config/jgmenu/` не используется,
привязок к нему нет ни в одном WM.

Если в новой WM клавиша невозможна — заменить минимально и **явно перечислить**
замены в отчёте.

### 2.2 Рабочие столы

10 столов с номерами и иконками: `1: … 10: ` (иконка — приватный глиф Nerd Font).
Меню столов — общий скрипт `scripts/workspaces.sh change|move`.

### 2.3 Скрипты: контракт

Действия — через готовые скрипты (таблица ниже). Инлайн допустим только для
команд самого WM и запуска приложений. Новые скрипты и WM-ветки — по согласованию.

| Скрипт | Аргументы / поведение |
|---|---|
| `wm.sh` | source-only: реестр WM, детекция, команды WM и панели (см. §4.3) |
| `settings.sh` | source-only: `WALLPAPER_DIR`, `WALLPAPER_DEFAULT` |
| `workspaces.sh` | `change\|move`; меню столов (rofi); данные и действия — через `wm.sh` |
| `menu.sh` | rofi-dmenu, тема `menu.rasi`, 12 строк (10 пунктов + 2 разделителя) |
| `calendar.sh` | rofi-dmenu (`cal`, ◀/▶), тема `cal.rasi`, правый край; X11 и Wayland |
| `screenshot.sh` | `full\|region\|edit`; X11 — `maim`, Wayland — `grim`/`slurp`; правка — `swappy` |
| `volume.sh` | без аргумента — вывод для бара; `change` — меню |
| `brightness.sh` | без аргумента — вывод; `change` — яркость; `temperature` — redshift / gammastep |
| `power.sh` | меню; `exit\|suspend\|reboot\|poweroff` — действие без меню |
| `password.sh` | меню; `generate` — `openssl` + буфер (`wl-copy` / `xsel`) |
| `vpn_singbox.sh` | без аргумента — статус (формат по `wm_bar_kind`); `change` — toggle |
| `updates.sh` | формат по `wm_bar_kind`: polybar — статус / `change` — окно; qtile — окно |
| `memory.sh` | без аргумента — вывод для модуля `memory_htop` (polybar) |
| `shell.sh` | `alacritty\|terminator`, каталог из `/tmp/whereami` |
| `mouse_utils.sh` | `left_right\|scroll_button` |
| `utils.sh` | `picom\|lock\|desktop`; lock: обои из кэша, `i3lock` / `swaylock`; desktop — openbox |
| `kblock.py` | блокировка клавиатуры (`XGrabKeyboard`), только X11 |
| `keyboard.sh` | раскладка: X11 — `xkb-switch`, Wayland — LED `input4`; `change` — no-op |
| `clipboard.sh` | Wayland (`W-c`): `cliphist` → rofi → `wl-copy`; в X11 — `clipmenu` |
| `clip-mirror.sh` | CLIPBOARD → PRIMARY, один юнит на обе сессии: X11 — `clipnotify` + `xclip`, Wayland — `wl-paste --watch` → `wl-copy --primary` |
| `setbg.sh` | обои: случайные (`W-C-b`) или `default` из `settings.sh`; X11 `feh`, Wayland `wm_set_wallpaper`; кэш |
| `firefox-bookmarks-backup.sh` | rsync закладок Firefox по таймеру; от WM не зависит |
| `session-type.sh` | `x11\|wayland`; logind → сокет → `wm_x11_running`; для systemd/вне сессии |
| `autostart.sh` | `<wm>`; панель — `wm_bar_start`, `export WM_NAME`; X11/Wayland — см. §2.6 |
| `xbindkeys.sh` | X11-only, запускается из autostart |

Рантайм-зависимости (ставятся `packages`): `rofi` (темы `menu.rasi`/`cal.rasi`),
`cal`, `dmenu`, `magick`, `swaylock`/`i3lock`, `feh`, `gammastep`/`redshift`,
`clipnotify`/`xclip`/`clipmenud`, `cliphist`/`wl-copy`/`wl-paste`,
`grim`/`slurp`/`swappy`/`maim`, `pactl`/`brightnessctl`, `xdotool`/`wmctrl`/`jq`,
`openssl`/`pass`/`gpg`/`xsel`, `python` + `psutil`.

Тип сессии: в сессионных скриптах — `${XDG_SESSION_TYPE:-x11}`; `session-type.sh`
— для systemd (`ExecCondition`) и того, что переживает смену сессии. WM —
только через `scripts/wm.sh` (`wm_name`; override `WM_NAME` — для тестов).

`move_window.sh` и `show_binding.sh` — в `~/.config/i3/`, не в `scripts/` (3.2).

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
  - запуск: `polybar/polybar.sh <wm>` через `wm_bar_start` из `wm.sh`;
  - `set_configs.sh` подставляет имена интерфейсов в `base.ini`.
- **Модули (смысл сохранять):** слева — `menu.sh` (rofi-dmenu, тема
  `~/.config/rofi/menu.rasi`), столы, раскладка; центр — `polywins`; справа —
  громкость, яркость, температура, память, диск, VPN, обновления, часы;
  трей — справа. Имена — в `base.ini`.
- **Клики:** столы — `workspaces.sh change|move`; громкость — mute/меню/шаг
  (в qtile), в polybar — только меню; часы — `calendar.sh`; память — htop;
  диск — ncdu (qtile). Выбор пункта: меню — двойной клик (дефолт rofi
  `MouseDPrimary`), календарь — одиночный левый.
- **Новая X11 WM:** `<wm>.conf` + ветка в `polybar.sh` + блок в `wm.sh`
  (`wm_bar_kind/start/refresh_updates`, §4.3); `autostart.sh` не ветвится.
  Если у WM свой бар (как у qtile) — решить: свой или polybar, не держать два.
- **Wayland-панель** — waybar/hyprpanel; под qtile waybar не рекомендуется —
  нет ext-workspace-v1 (см. `wm-ideas`, §waybar).
- **Трей:** polybar — X11 tray; qtile в Wayland — `StatusNotifier`
  (ядро qtile, extras не нужен), `Systray` только в X11;
  в waybar — модуль `tray` (StatusNotifier).

### 2.6 Автозапуск

`~/.config/scripts/autostart.sh <wm>`: проверка `wm_supported`, `export WM_NAME`,
панель `wm_bar_start`. Общие апплеты, X11-ветка (picom, `wm_bar_start`,
`setbg.sh default`, redshift, `clipmenud`), Wayland-ветка
(gammastep, `nm-applet --indicator`, `wl-paste --watch cliphist store`;
обои — `config.py`, смена — `W-C-b` → `setbg.sh`). WM-локальные файлы —
тонкие обёртки. `gammastep` — только в Wayland; `pkill -x gammastep`
выполняется один раз до ветвления, не в обеих ветках. Общие пути
(`WALLPAPER_DIR`, `WALLPAPER_DEFAULT`) — `~/.config/scripts/settings.sh`.

### 2.7 Терминалы и приложения

alacritty — основной (`W-Return`), terminator — второй (`W-S-Return`,
в openbox `terminator -m`), `W-C-Return` — ranger. Firefox и htop — на своих
клавишах (таблица 2.1).

### 2.8 Сервисы (systemd --user)

`clipmenud` — только X11 (`ExecCondition=session-type.sh x11`).
`clip-mirror` — зеркало CLIPBOARD → PRIMARY для `Shift+Insert` после
копирования из TUI: один юнит на X11 и Wayland, ветку выбирает скрипт по
`session-type.sh`. `autostart.sh` перезапускает его в каждой сессии (юнит
один раз при старте user-manager) и в Wayland останавливает `clipmenud`.
`yay_update`, `firefox-bookmarks-backup`, `gigaam-dictate` — от WM не зависят.
Сессионные скрипты — `${XDG_SESSION_TYPE:-x11}`; `session-type.sh` — для юнитов
(`loginctl show-session -p Type`), `clip-mirror` и вне сессионного окружения.

### 2.9 Устройства ввода: трекбол (обязательно)

Трекбол — часть рабочего места, а не опция. В X11 один файл на все указатели:
`/etc/X11/xorg.conf.d/70-trackball.conf` — `InputClass` на каждое устройство
(`ScrollMethod button`, `ScrollButton`, `ScrollPixelDistance`, `AccelSpeed`,
`ScrollButtonLock`, `ButtonMapping`). Глобального файла в Wayland нет: правила
живут в конфиге композитора и задаются на идентификатор устройства — qtile
`wl_input_rules` в `config.py`; sway `input <identifier> { … }`; Hyprland
`input { device { … } }`; niri `input { … }` в KDL.

Как не размножать правила по окружениям:

- в конфиге композитора держать только переносимые параметры (`pointer_accel`,
  `scroll_method`, `scroll_button`) — по короткой строке на устройство;
- то, чего libinput не умеет (`ScrollPixelDistance`, `ButtonMapping`,
  `ScrollButtonLock`), системно не решено: `files/hwdb.d/70-mouse-remap.hwdb`
  и `files/evsieve/evsieve.example` — заготовки, на этой системе не проверены;
  пока единственный проверенный путь — правила в конфиге композитора;
- реестр идентификаторов устройств держать в этом разделе, чтобы не искать.

| X11 | Wayland / libinput |
|---|---|
| `ScrollMethod button` | `scroll_method on_button_down` |
| `ScrollButton 3` (Kensington) | `scroll_button 0x111` (BTN_RIGHT) |
| `ScrollButton 9` (Elecom/Orbit) | `0x117` в qtile (`type:pointer`); для Elecom/Orbit проверить `0x114` |
| `AccelSpeed 0.10` | `pointer_accel 0.10` (тот же диапазон) |
| `ScrollPixelDistance 25` | задать нельзя; фактическое значение проверить на устройстве |
| `ScrollPixelDistance 30` (Elecom/Orbit) | задать нельзя — скролл будет чуть быстрее |
| `ScrollButtonLock` | в qtile `InputConfig` нет; проверить в целевой WM |
| `ButtonMapping` | аналога в libinput нет; при необходимости — `evsieve` |

Идентификатор устройства — `vendor:product:name` (qtile:
`qtile cmd-obj -o core -f get_inputs`; sway: `swaymsg -t get_inputs`;
Hyprland: `hyprctl devices`). Использовавшиеся устройства: Kensington Expert
(1149:4128), Elecom Deft Pro, Elecom Huge, Kensington Orbit Fusion,
Logitech MX Ergo, Nordic 2.4G — правила держать на каждое, а не на «мышь».

Проверка: скролл назначенной кнопкой, ускорение как в X11, курсор не «улетает».
В X11-сессии `70-trackball.conf` не трогать.

## 3. Существующие WM: что уникально

### 3.1 qtile (X11 и Wayland)

- Python, блоки: `config.py` (entry, hooks, screens), `common.py` (mod/alt,
  палитра, скрипты), `keys.py`, `groups.py` (группы, ScratchPad, layouts,
  floating), `bar.py` (виджеты и бар).
- Столы — группы `1: …`, ScratchPad вне нумерации; переключение и перенос —
  через IPC WM.
- Wayland: правила ввода (раскладка, ускорение, кнопка скролла), обои в
  `Screen`.
- Проверка: `qtile check -c <config>`; reload перезагружает подмодули.
  IPC `qtile cmd-obj` — вызовы дорогие, минимизировать их число в скриптах.

### 3.2 i3

- Разбит: `config` (entry: `$mod`, `$alt`, `$workspace1..10`, font,
  `floating_modifier`, include, exec), `appearance.conf`, `keys.conf`,
  `apps.conf` (assign/for_window); режимы resize/gaps/мышь — в `keys.conf`.
- Переменные из include **не видны в родителе** — `$mod`/`$workspace*` живут
  в entry, include'ы только используют.
- Проверка: `i3 -C -c config`; IPC `i3-msg`.
- `move_window.sh` и `show_binding.sh` — в `~/.config/i3/`; i3-ветка `wm.sh`
  (`wm_workspaces`) читает метки `$workspace` из `config`, `show_binding.sh`
  грепает `config` и `keys.conf`; при переименовании файлов обновить.

### 3.3 openbox (только плавающий)

- `rc.xml` — entry + секции + `<xi:include>` на `theme.xml`, `keyboard.xml`,
  `mouse.xml`, `applications.xml`. Один элемент на файл, каждый фрагмент —
  самостоятельный XML с `xmlns`.
- 4 десктопа; `W-1..4`, `W-S-1..4` (SendToDesktop с follow), `W-F1..F4` —
  алиасы. `W-space` — показать стол, `W-S-space` — окно на 100 %,
  `W-S-arrows` — привязка к половинам экрана.
- Нет `W-m`, `W-S-m`, скретчпада и resize-режима — нормально для плавающего WM.
- Терминалы: `W-Return` = alacritty, `W-S-Return` = `terminator -m`.
- `menu.xml` генерируется; ручные правки перетираются.
- Автозапуск: `openbox-autostart` умеет `autostart.sh`; XDG-autostart
  (`/etc/xdg/autostart`) тоже срабатывает, дубли гасятся приложениями.
- Проверка: `xmllint --noout --xinclude rc.xml`; `openbox --reconfigure`.

## 4. Алгоритм для новой WM

### 4.1 Пакеты — до конфигов

Агент выдаёт команды установки и только после подтверждения пишет конфиги.

- проверить уже установленное (`pacman -Q`), не предлагать лишнего;
- имена пакетов уточнять `pacman -Ss`/`pacman -Si`, AUR — отдельно;
  зависимости скриптов — §2.3;
- **AUR согласуются отдельно и сводятся к минимуму**;
- разделить «обязательно» и «опционально», объяснить каждый;
- **агент не устанавливает ничего сам**: готовые команды (`sudo pacman -S ...`)
  выполняет пользователь и подтверждает; затем проверка версии и конфиги.

Минимальный набор по категориям:

- WM/композитор и session-файл; порталы (`xdg-desktop-portal` + backend),
  polkit-агент, XWayland для X11-приложений;
- панель, уведомления, буфер, lock/idle, обои;
- шрифты/иконки (Nerd Font), `qt5/6-wayland`; уже установленное не дублировать.

### 4.2 Порядок работ

1. Определить backend (X11/Wayland) и таблицу:
   «каноническая фича → возможно / заменяется на X / невозможно».
2. Настроить устройства ввода — трекбол по §2.9 (в Wayland — в конфиге WM,
   X11-эталон не трогать).
3. Разбить конфиг по блокам: entry → appearance → keys → rules/apps →
   **bar** → session/startup. Бар: X11 — `<wm>.conf` к polybar; Wayland —
   waybar/hyprpanel с той же палитрой и модулями.
4. Переиспользовать скрипты §2.3; новая WM — конфиг `~/.config/<wm>/` + блок
   в `scripts/wm.sh` (§4.3); потребители по WM не ветвятся.
5. Прогнать критерии (раздел 7); отчёт: пакеты, изменения, замены,
   что не работает; репо — только по команде.

### 4.3 Добавление WM в скрипты (wm.sh)

1. Конфиг и session-файл — в `~/.config/<wm>/`; wrapper
   `~/.config/<wm>/autostart.sh` → `exec ~/.config/scripts/autostart.sh <wm>`.
2. Реестр `wm.sh`: `WM_ORDER`, `WM_PROC`, `WM_BACKENDS`.
3. Ветки в `wm.sh` по `case $wm`: `wm_exit`, `wm_workspaces`,
   `wm_workspace_action`, `wm_set_wallpaper`, `wm_bar_kind`, `wm_bar_start`,
   `wm_bar_refresh_updates` (+ `wm_show_desktop`, если есть).
4. Панель: формат вывода и обновление — ветка по `wm_bar_kind` в `updates.sh`
   и `vpn_singbox.sh` (waybar), не по WM.
5. `workspaces.sh`, `setbg.sh`, `power.sh`, `autostart.sh`, `session-type.sh`
   не правятся; `menu.sh`, `calendar.sh`, `utils.sh lock` от WM не зависят.
6. Клавиши — свои в `~/.config/<wm>/`; канон — §2.1.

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
| i3lock | swaylock; фон — обои, jpeg/webp → `magick`, фолбэк `-c 000000` |
| redshift | gammastep / hyprsunset |
| xinput (мышь) | конфиг устройства WM |

## 6. Подводные камни

- Сессия: свой `.desktop`, `Exec=` напрямую; пакетные файлы не трогать.
- Wayland-env задаётся в `~/.profile`; дублировать в конфиге WM не нужно.
- Тип сессии — `loginctl show-session -p Type`; фолбэк — сокет `wayland-*`.
- Температура: гаммой владеет один клиент; смена — перезапуск демона
  `gammastep -O <temp>`.
- i3: переменные из include не видны в родителе.
- openbox: XInclude вставляет один элемент, обёртки-группы не годятся.
- qtile reload перезагружает подмодули каталога конфига.
- dunst на Wayland — через D-Bus (`dunstctl`); mako/swaync — опция.
- X11-only: `xdotool`, `xkill`, `clipmenu`, `feh`, `xbindkeys`, `xinput`,
  `numlockx`, `xset`.
- WM определяется в `scripts/wm.sh` (`pgrep -u $UID -x` по `WM_ORDER`);
  при нескольких WM пользователя порядок задаёт `WM_ORDER`, override —
  `WM_NAME`. Панель — по `wm_bar_kind`, не по факту процесса панели.
- `session-type.sh` — logind → сокет `wayland-*` → `wm_x11_running`.

### 6.1 Qtile: Wayland

- Раскладка — `Alt+Shift` через xkb; индикатор читает LED клавиатуры,
  клик по индикатору — no-op. Путь LED (`input4`) захардкожен в
  `keyboard.sh` — на другой машине сверить `/sys/class/leds/`.
- Календарь — `calendar.sh`: rofi-dmenu (`cal`), одинаково в X11 и Wayland.
  Позицию в Wayland задаёт WM: клиент её не выбирает. Скрывать окно через
  `hide()` перед позиционированием нельзя — qtile 0.37.1 падает.

Блокировка экрана — `swaylock -i` (обои), фолбэк `-c 000000`.

Не переносятся: скругления и тени (picom), `xkill`, блокировка клавиатуры,
`xinput` в рантайме, «мышь с клавиатуры» (`W-Home`, только X11 — qtile/i3;
в новых WM не делаем), мост буфера.

## 7. Критерии приёмки

- [ ] другие сессии и WM не затронуты: qtile X11, qtile Wayland, i3, openbox
      (и любая ранее добавленная WM);
- [ ] терминалы: `W-Return`, `W-S-Return`, `W-C-Return`;
- [ ] меню: `W-d` (X11), `W-a`, `W-S-a`, `W-Tab`, `W-grave`;
- [ ] календарь по клику на часы; lock: обои, снятие паролем;
- [ ] столы: `W-1..0`, `W-S-1..0`, `W-x`, `W-S-x`;
- [ ] трекбол: скролл назначенной кнопкой, ускорение как в X11,
      курсор не «улетает»; X11-конфиг `70-trackball.conf` не изменён;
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
