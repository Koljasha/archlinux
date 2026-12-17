# WM parity: как настроить новую WM в системе

Документ для агента, который в новой сессии настраивает ещё один оконный
менеджер. Цель — сохранить привычное поведение, структуру конфигов и слой
скриптов. Факты о целевой WM проверять живьём (версия, документация), а не по
памяти.

## 0. Как пользоваться

Дать агенту файл и имя новой WM; читать этот документ **и** живые конфиги.
Сначала — план и таблица «возможно / заменяется / невозможно», затем правки.
Порядок работ — §4.2, уроки — §8, шаблон запроса — §9; идеи — `wm-ideas.md`.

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
- Версии: qtile 0.37.1, i3 (i3-wm) 4.25.1, openbox 3.6.1, sway 1.12,
  waybar 0.16, polybar 3.7.2, alacritty 0.17, terminator 2.1.6,
  rofi 2.1.2 (сборка с Wayland), dunst 1.13.2.
- Сессии: X11 — i3, openbox, qtile; Wayland — qtile, sway. Session-файлы —
  наши (`files/sessions/`, копируются `packages`, ветка `koljasha_wm`) в
  `/usr/share/xsessions/` и `/usr/share/wayland-sessions/`; стандарт полей:
  `Name`, `Comment`, `Exec`, `TryExec`, `Type=Application`,
  `DesktopNames=<wm>`; `i3-with-shmlog.desktop` скрыт (`.hide`).

### 1.1 Wayland: отличия

Wayland-ветка автозапуска минимальна: gammastep, `nm-applet --indicator`,
`wl-paste --watch cliphist store`, панель — по `wm_bar_kind` (waybar у sway),
обои — `config.py` у qtile / `setbg.sh` у sway (§2.6).
X11-путь не ломать: новое добавлять backend-ветками рядом с существующими.
Контракт скриптов — §2.3, замены X11→Wayland — §5, env — §2.10, тип сессии —
§6, что не переносится — §6.1.

## 2. Инварианты (обязаны сохраниться)

### 2.0 Кросс-WM безопасность (главный инвариант)

Правка для одного окружения не должна ломать другое: qtile Wayland ↔ qtile X11,
i3, openbox, sway — и так же для любой **будущей** WM (Hyprland, niri и т.д.).
Многие файлы общие (`scripts/`, `autostart.sh`, systemd-юниты, polybar),
поэтому правило действует в обе стороны.

1. **Ветвление, а не замена.** Новое поведение — внутри `qtile.core.name ==
   "wayland"` / `XDG_SESSION_TYPE` / `session-type.sh`; существующая ветка
   остаётся без изменений.
2. **Общий файл — проверяй всех потребителей**: qtile (оба backend), i3,
   openbox, sway, polybar, waybar, systemd. Если файл общий — только аддитивно.
3. **systemd:** гейт через `session-type.sh x11|wayland`; `ExecStart` и смысл
   юнита для других сессий не меняются.
4. **Проверка до «готово»:** статический паритет для незатронутых окружений
   (набор команд/биндингов не изменился) + живой прогон в затронутом. Если
   менялся общий файл — отдельно проверяется его код-путь в остальных WM.
5. **Отчёт:** строка «Влияние: <затронутая сессия> — …; незатронутые окружения —
   не затронуто (или как именно)».
6. **Перед правкой общего файла** — бэкап/снимок, откат одной командой.
7. **Новая WM добавляется аддитивно**: свои конфиги и ветки; session-файл —
   пакетный или создаётся пользователем (§4.3); общие скрипты получают новый
   backend-бранч, старые не переписываются.
   После её появления qtile X11/Wayland, i3, openbox и sway остаются в матрице
   приёмки — их поведение проверяется наравне с новой WM.

### 2.1 Клавиши: канонический слой

`W` = Super, `A` = Alt. Это эталон i3/qtile; часть клавиш к Openbox и
плавающим WM не применима — отличия в §3.3.

| Действие | Клавиши |
|---|---|
| Закрыть окно | `W-S-q` |
| Reload / restart WM | `W-S-r` / `W-C-r` (Wayland: только `W-S-r`) |
| Меню питания / выход | `W-S-p` / `W-C-p` |
| Picom restart (X11) | `W-p` |
| Голосовой ввод | `W-Insert`, `W-F1` |
| Блокировка экрана | `W-Pause` (X11 — i3lock, Wayland — swaylock) |
| Блокировка клавиатуры | `W-S-Pause` (только X11: qtile, i3, openbox) |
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
| Перенос окна на соседний стол (все 10) | `A-C-Down/Up`, `A-C-j/k` |
| Раскладки | `W-w` — split↔tabbed (tiling↔tabs); `W-e` — split (splith↔splitv) |
| Скретчпад | `W-BackSpace` (показать/скрыть) |
| Мышь с клавиатуры | `W-Home` (режим) |

`W-Pause` — единая блокировка экрана во всех WM (`utils.sh lock`: i3lock в
X11, swaylock в Wayland). Блокировка клавиатуры (`kblock.py`, `W-S-Pause`) —
только X11; в sway не биндится. Все `bindsym` sway используют `--to-code`
(122 в `~/.config/sway/keys.conf`): бинд по keycode работает в русской
раскладке, как эталон i3. `A-C-Left/Right` (и h/l) — нативные
`workspace prev_on_output|next_on_output`: только существующие столы, это
эталон, не баг. `A-C-Down/Up` (и j/k) — `workspaces.sh move-prev|move-next`:
перенос активного окна по всем 10 именованным столам с заворотом. `W-w` задан явным
списком, но порядок токенов различается: sway 1.12 — `layout toggle split tabbed`,
i3 4.25.1 — `layout toggle tabbed split` (в i3 `split` первым переключает
ориентацию, как `W-e`). stacking убран из цикла в обеих WM, доступен командой
`layout stacking`; клики polybar/waybar повторяют команду своей WM. `W-C-f` —
fullscreen toggle, `W-S-f` — floating toggle. В sway X11-only-клавиши
не биндятся (`W-C-r`, `W-p`, `xkill`, `W-C-m`/`W-S-m`, `W-d`, `W-Home`,
`kblock`/`W-S-Pause`); замены и исключения — §3.4 и §5.

Меню (`W-grave`, клик по иконке в баре) — `menu.sh` на rofi-dmenu с темой
`~/.config/rofi/menu.rasi`. Конфиг `~/.config/jgmenu/` не используется,
привязок к нему нет ни в одном WM.

Если в новой WM клавиша невозможна — заменить минимально и **явно перечислить**
замены в отчёте.

### 2.1.1 Отступы от краёв до окон

Бар занимает верхние 25 px; окно начинается ниже бара и отступает от боковых
краёв. Floating-окна можно двигать вплотную к краю — это норма.

| WM | Бар | Отступы и рамки | Геометрия окна |
|---|---|---|---|
| sway (Wayland) | waybar 25 px сверху | `gaps inner 3`; outer не задан → 0; `default_border pixel 0` и `default_floating_border pixel 0` | x=3..край−3, y=28 (25+3), низ — 3 px от края |
| i3 (X11) | polybar 25 px | `gaps inner 3`; в `polybar/base.ini` `[global/wm] margin-top/bottom=3` — на фактическую геометрию не влияет | x=3.., y=28.. |
| qtile X11/Wayland | бар `size=25`, `margin=(1,1,1,1)` | группы 1–3: `layout.Columns(margin=3, border_width=1)`; группы 4–10: `layout.Max(margin=1)` (border_width не задан) | группы 4–10 объявлены с `layout="max"`; Columns даёт 3 px вокруг окна |
| Openbox | `<margins><top>5</top>` | inner gaps нет; рамка 1 px (тема Arc-Dark-OSX: `border.width: 1`, `keepBorder=yes`) | верхний margin 5 px, рамка 1 px |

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
| `workspaces.sh` | `change\|move\|move-prev\|move-next`; меню (rofi) или перенос активного окна на соседний из 10 столов с заворотом; данные/действия — через `wm.sh` |
| `menu.sh` | rofi-dmenu, тема `menu.rasi`, 12 строк (10 пунктов + 2 разделителя) |
| `calendar.sh` | rofi-dmenu (`cal`, ◀/▶), тема `cal.rasi`, правый край; X11 и Wayland |
| `screenshot.sh` | `full\|region\|edit`; X11 — `maim`, Wayland — `grim`/`slurp`; правка — `swappy` |
| `volume.sh` | без аргумента — вывод для бара; `change` — меню |
| `brightness.sh` | без аргумента — вывод; `change` — яркость; `temperature` — redshift / gammastep |
| `power.sh` | меню; `exit\|suspend\|reboot\|poweroff` — действие без меню |
| `password.sh` | меню; `generate` — `openssl` + буфер (`wl-copy` / `xsel`) |
| `vpn_singbox.sh` | без аргумента — статус (формат по `wm_bar_kind`); `change` — toggle |
| `updates.sh` | формат по `wm_bar_kind`: polybar/waybar — статус / `change` — окно; qtile — окно |
| `memory.sh` | без аргумента — вывод для модуля `memory_htop` (polybar) |
| `shell.sh` | `alacritty\|terminator`, каталог из `/tmp/whereami` |
| `mouse_utils.sh` | `left_right\|scroll_button` |
| `utils.sh` | `picom\|lock\|desktop`; lock: обои из кэша, `i3lock` / `swaylock`; desktop — openbox |
| `kblock.py` | блокировка клавиатуры (`XGrabKeyboard`), только X11 |
| `keyboard.sh` | раскладка: sway — `swaymsg -t get_inputs` + jq, `change` — `xkb_switch_layout next`; X11 — `xkb-switch`; qtile Wayland — LED `input4`, `change` — no-op |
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
Исключение: `#666666` (неактивный слот taskbar, §2.5) в палитре нет —
задаётся в `style.css` у `#custom-taskbar-N` (§2.5).

polybar подключает файл через `include-file`, qtile читает `configparser`;
i3 не умеет читать INI — там цвета продублированы вручную с комментарием sync.
Waybar (GTK CSS) тоже не поддерживает `include-file`: цвета дублируются в
`~/.config/waybar/style.css` вручную, с комментарием sync, в CSS-синтаксисе
(`#rrggbb`). Свойство `height` в GTK CSS невалидно — высота задаётся в JSON
`~/.config/waybar/config` (`"height": 25`), не в `style.css`.
Конфиг waybar — JSONC: русские `//`-комментарии допустимы; `style.css` — GTK CSS,
комментарии там только `/* */`.

### 2.4.1 Единый стиль (обязателен)

Все WM и их панели должны выглядеть как одна система: цвета — только из
`palette.ini` (§2.4; единственное исключение — `#666666` неактивного слота
taskbar, §2.4), одинаковые иконки, акценты и подчёркивания для одинаковых
смыслов (меню/раскладка — красный `#bd2c40`, статус — жёлтый `#ffb52a`,
разделители/подчёркивания — как в §2.5), без «своего стиля» в новой WM.
Пример синхронизации: раскладка — красная иконка клавиатуры `U+F11C` в
waybar (`custom/keyboard`), polybar (`[module/xkeyboard]`) и qtile (`bar.py`).

### 2.5 Панель

Панель — отдельный слой, о нём нельзя забыть при переносе.

- **X11:** polybar.
  - `polybar/base.ini` — палитра через `include-file`, `[bar/base]`, все модули;
    `modules-center = polywins`, `modules-right` начинается с `xkeyboard`
    (красная иконка клавиатуры `U+F11C`);
    мёртвые (`cpu/memory/vpn/openvpn/wireguard/date`) — в конце,
    закомментированы; `wm-restack` выключен;
  - `polybar/<wm>.conf` — небольшой файл: `include-file = base.ini`,
    `[bar/polybar]`, `inherit = bar/base`, `modules-left` — свой у WM:
    `i3.conf` — `menu i3_layout i3_workspaces i3_mode i3`,
    `openbox.conf` — `menu minimize ewmh`;
  - запуск: `polybar/polybar.sh <wm>` через `wm_bar_start` из `wm.sh`;
  - `set_configs.sh` подставляет имена интерфейсов в `base.ini`.
- **Модули (смысл сохранять):** слева — `menu.sh` (rofi-dmenu, тема
  `~/.config/rofi/menu.rasi`), столы, раскладка; центр — `polywins`; справа —
  `xkeyboard`, громкость, яркость, температура, память, диск, VPN, обновления,
  часы; трей — справа. Имена — в `base.ini`, `modules-left` — в `<wm>.conf`.
- **Клики:** столы — `workspaces.sh change|move`; раскладка — `i3_layout`
  (polybar: `i3-msg layout toggle tabbed split`) и `custom/layout` (waybar:
  `swaymsg layout toggle split tabbed`) эмулируют W-w; громкость — mute/меню/
  шаг (в qtile), в polybar — только меню; часы — `calendar.sh`; память — htop;
  диск — ncdu (qtile). Выбор пункта: меню — двойной клик (дефолт rofi
  `MouseDPrimary`), календарь — одиночный левый.
- **Новая X11 WM:** `<wm>.conf` + ветка в `polybar.sh` + блок в `wm.sh`
  (`wm_bar_kind/start/refresh_updates`, §4.3); `autostart.sh` не ветвится.
  Если у WM свой бар (как у qtile) — решить: свой или polybar, не держать два.
- **Wayland (sway): waybar** — `~/.config/waybar/config` + `style.css` (§2.4).
  - конфиг — JSONC (русские `//`-комментарии), стиль — GTK CSS (`/* */`);
    `"height": 25`, `"spacing": 0`, `"fixed-center": false` — центр taskbar
    в свободном промежутке между левой и правой группами, не по центру экрана;
    если ширина не влезает — эвристика Gtk; слоты taskbar — `custom/taskbar-0..9`;
  - порядок: слева `custom/menu` → `custom/layout` → `custom/workspaces` →
    `sway/mode` → `sway/workspaces`; центр `custom/taskbar-0..9`; справа
    `custom/keyboard` → `pulseaudio` → `backlight` → `temperature` → `memory`
    → `disk` → `custom/singbox` → `custom/updates` → `clock` → `tray`;
    палитра §2.4, без анимаций/переходов;
  - `tooltip: false` у всех модулей, где опция есть; у `sway/workspaces`
    в 0.16 опции `tooltip` нет; у слотов taskbar `tooltip: false`,
    `tooltip-format` не используется;
  - клики: `custom/menu` → `menu.sh`; `custom/layout` (`printf ''`, формат
    `"{}  "`) → `swaymsg layout toggle split tabbed` (эмуляция W-w;
    без аргументов — W-e/split); `custom/workspaces` (`printf ''`)
    — левый `workspaces.sh change`, правый `move`; `sway/mode` и
    `sway/workspaces` — нативные; слоты taskbar — левый `taskbar.py click N`
    (см. ниже), средний/правый — без действия; `custom/keyboard` —
    `format` с красной иконкой клавиатуры `U+F11C` и `{}`, клик —
    `keyboard.sh change`; `pulseaudio` — левый mute, правый `volume.sh change`,
    scroll-step 2 (2 %); `backlight` — `brightness.sh change`, interval 5;
    `temperature` — hwmon1 (`/sys/devices/platform/coretemp.0/hwmon/hwmon1/temp1_input`),
    critical 80, `format-critical`, interval 2; `memory` —
    `{used:0.2f}G | {total:0.2f}G`, interval 2, клик `terminator -x htop`;
    `disk` — `paths: ["/"]`, `{used:G}G | {total:G}G` (например
    `31.3G | 48.9G`), interval 5, клик `terminator -x ncdu`;
    `custom/singbox`/`custom/updates` — `return-type: json`, `escape: false`,
    классы JSON: singbox `active|inactive`, updates `updates|no-updates`;
    singbox interval 5, updates interval 600 + `signal: 8`, клик `change`;
    `clock` — interval 1, locale `ru_RU.UTF-8`,
    формат с `%S`, клик `calendar.sh`; `tray` — SNI справа;
  - `all-outputs` не используется: `true` лечит пропажу вкладок, но показывает
    окна других рабочих столов — отклонено; скрытые вкладки теперь показывает
    кастомный taskbar (см. ниже);
  - CSS: корень `window#waybar`, фон `rgba(34,34,34,.95)`, шрифт
    `"FontAwesome","DejaVu Sans Mono"` 12 px, цвета §2.4; `height` не в CSS;
    разделитель — `background-image: linear-gradient(#99d3ff,#99d3ff)`, слой
    `1px 16px`, `background-position: right center; no-repeat`; подчёркивание —
    второй слой `2px`×85% (`center bottom`) цвета модуля, у каждого виджета
    своя линия с зазорами, не `border-bottom`; у `#workspaces button.focused`
    фон `#444444` и зелёная линия 85%; у `#custom-taskbar-N.active` — зелёная
    линия `#55aa55` 85%×2px (`center bottom`) и цвет `#99d3ff`, фон прозрачный;
    `#workspaces button.urgent` — `background-color:#bd2c40`,
    `color:#f3f4f5`; у `#workspaces`/слотов taskbar разделителя нет;
    `#custom-singbox`/`#custom-updates` — классы `.active`/`.updates`;
    `#custom-taskbar-N` — `#666666` (неактивное окно, исключение §2.4),
    `padding: 0 5px`, у слота 0 `padding-left: 10px`; пустые слоты скрываются;
    tooltip стилизован; левые модули `padding: 0 7px`, правые `0 5px`;
    рамки — глобальный `* { border: none }`, отдельные `border-*: none` не нужны;
  - запуск — `wm_bar_start` из `wm.sh` (§2.6): sway-ветка перед waybar
    запускает `taskbar.py watch` (detached, `setsid nohup`, лог
    `/tmp/waybar-taskbar.log`), `flock` не допускает дублей; reload/restart
    waybar сохраняет работу. Вотчер пишет `watch.pid` только после начального
    снимка; `wm_bar_start` ждёт маркер (до ~1 с), и лишь затем стартует waybar —
    начальный SIGRTMIN+9 не убьёт его до установки обработчика сигналов.

  Кастомный taskbar (sway) — детали:

  - причина: `wlr/taskbar` в `tabbed/stacking` показывает только активную
    вкладку (Sway шлёт `output_leave` скрытым), `all-outputs: true` лечит это,
    но показывает окна чужих столов — поэтому модуль заменён своим;
  - файлы: `~/.config/waybar/taskbar.py` (Python 3 stdlib, executable),
    `~/.config/waybar/config` и `style.css`; бэкенд пока только sway
    (`swaymsg subscribe` + `get_workspaces`/`get_tree`), Hyprland — только
    комментарий-хук. Откат: старые config и style.css → `~/.config/waybar/`,
    wm.sh → `~/.config/scripts/` из git-истории слепка `~/tmp/archlinux`
    (коммит `3c129e1`, до коммита taskbar) или из своего бэкапа; остановить
    вотчер по `watch.pid` (SIGTERM), удалить `taskbar.py`, reload/restart
    waybar — вернётся stock `wlr/taskbar`; живой прогон отката прошёл (§7.1).
  - модули: `modules-center` = `custom/taskbar-0..9`; каждый `exec =
    ~/.config/waybar/taskbar.py render N`, `on-click = ... click N`, `signal: 9`
    (SIGRTMIN+9; сигнал 8 занят `custom/updates`), `return-type: json`,
    `escape: false`, `hide-empty-text: true`, `tooltip: false`, без `interval`,
    без middle/right click; `render 99`/плохой аргумент → exit 2, без traceback;
  - состояние: `$XDG_RUNTIME_DIR/waybar-taskbar/` (0700, файлы 0600, фолбэк
    `$XDG_CACHE_HOME`), atomic write, симлинки отвергаются: `state.json`,
    `slot-0..9.json`, `watch.lock`, `watch.pid`. Вотчер-синглтон через `flock`,
    событийный (`window`/`workspace`/`output`), дебаунс ~50 мс; SIGTERM/SIGINT —
    уборка, EOF — очистка слотов и выход, без busy-loop;
  - данные: активный стол из `get_workspaces` (focused), фолбэк — сфокусированный
    лист дерева; DFS `nodes` + `floating_nodes`; все окна стола, включая скрытые
    tabbed/stacking и плавающие текущего стола; исключаются `__i3_scratch` и
    `scratchpad_state != none`; стабильный порядок дерева. Имя: `node.name` →
    `window_properties.title` → app_id/class/instance → «окно»; нормализация
    пробелов, обрезка до 20 кодпоинтов + `…`, Pango-escape `& < >`,
    Unicode/кавычки сохраняются. Глиф — монохромный FontAwesome по
    app_id/class (браузеры, терминалы, файлменеджеры, Obsidian, VLC, Telegram,
    VirtualBox/Boxes, Remmina, калькулятор, скриншот), фолбэк `\uf2d2`;
  - слоты: ≤10 — по одному окну в стабильном порядке, активный с классом
    `.active`, пустые скрыты; >10 — слоты 0..8 первые 9 окон, слот 9 `+N`
    (класс `overflow` + `active`, если фокус на скрытом окне). Клик по
    неактивному слоту — фокус его окна, по активному — предыдущее MRU окно
    того же стола (если >1, иначе no-op); по неактивному overflow — новейшее
    скрытое MRU, по активному — предыдущее. MRU — в памяти вотчера по столам.
  - живая приёмка — §7.1.

  Ограничения текущей панели (waybar 0.16 + taskbar.py):

  - фиксированные 10 слотов: при >10 окнах слот 9 — `+N`, скролла нет;
  - иконки — монохромные глифы FontAwesome, не реальные картинки приложений;
  - средний клик (закрытие) и правый (меню) не задействованы;
  - MRU сбрасывается при перезапуске вотчера; бэкенд Hyprland не реализован.
- **Меню/календарь в Wayland** (`menu.sh`, `calendar.sh`): повторный клик по
  виджету закрывает rofi; sway → `y-offset: 0px` (layer-shell уже учитывает
  высоту бара), прочие сессии → 25px из темы. Подробности — §8.2.
- **Wayland-панель** — waybar (sway, выше); для будущего Hyprland — waybar или
  hyprpanel; под qtile waybar не используется (нет ext-workspace-v1, см.
  `wm-ideas`, §waybar).
- **Трей:** polybar — X11 tray; qtile в Wayland — `StatusNotifier`
  (ядро qtile, extras не нужен), `Systray` только в X11;
  в waybar — модуль `tray` (StatusNotifier).

### 2.6 Автозапуск

`~/.config/scripts/autostart.sh <wm>`: проверка `wm_supported`, `export WM_NAME`,
панель `wm_bar_start`. Общие апплеты — polkit-gnome, `dunst`, `blueman-applet`.
X11-ветка: numlockx, `xset`, `xbindkeys.sh`, picom, `nm-applet`, `wm_bar_start`,
`setbg.sh default`, redshift, restart `clipmenud` и `clip-mirror`.
Wayland-ветка: `gammastep`, `wl-paste --watch cliphist store`, restart
`clip-mirror`, stop `clipmenud`, `nm-applet --indicator`, `wm_bar_start`.
`gammastep` — только в Wayland; `pkill -x gammastep` — один раз до ветвления.
Общие пути (`WALLPAPER_DIR`, `WALLPAPER_DEFAULT`) — `scripts/settings.sh`;
WM-локальные `autostart.sh` — тонкие обёртки: sway → `scripts/autostart.sh sway`.

Конфиг sway (`~/.config/sway/config`) — точка входа: include'ы appearance/apps/
keys/input, `xwayland enable`, `include /etc/sway/config.d/*` (импорт env в
systemd/D-Bus, в т.ч. `50-systemd-user.conf`), `exec autostart.sh`,
`exec setbg.sh default`, `font pango:Sans 7` (как в i3; заголовки
tabbed/stacked), `floating_modifier $mod`. Блока `bar {}` нет — панель только
waybar (§2.5);
`swayidle` не ставим (idle/автоблокировка не нужны); эффектов и анимаций
у sway нет — они в Hyprland (шаг 2). Обои: qtile — `config.py`/`Screen`,
sway — `wm_set_wallpaper` + `swaybg` в `wm.sh` (один `swaybg` пользователя,
лог `/tmp/swaybg.log`); смена — `W-C-b` → `setbg.sh`.

### 2.7 Терминалы и приложения

alacritty — основной (`W-Return`), terminator — второй (`W-S-Return`,
в openbox `terminator -m`), `W-C-Return` — ranger. Firefox и htop — на своих
клавишах (таблица 2.1).

### 2.8 Сервисы (systemd --user)

`clipmenud` — только X11: `ExecCondition=%h/.config/scripts/session-type.sh x11`;
в sway Wayland юнит не стартует. `clip-mirror` — зеркало CLIPBOARD → PRIMARY
для `Shift+Insert` после копирования из TUI: один юнит на X11 и Wayland, ветку
выбирает скрипт по `session-type.sh`. `autostart.sh` перезапускает его в каждой
сессии (юнит один раз при старте user-manager) и в Wayland останавливает
`clipmenud`. WM в systemd-юнитах не перечисляют: действия — через `wm.sh`
(§4.3). `yay_update`, `firefox-bookmarks-backup`, `gigaam-dictate` — от WM не
зависят. Сессионные скрипты — `${XDG_SESSION_TYPE:-x11}`; `session-type.sh` —
для юнитов (`loginctl show-session -p Type`), `clip-mirror` и вне сессии.
Окружение в systemd/D-Bus для sway импортируется через
`/etc/sway/config.d/50-systemd-user.conf` (§2.6); проверить
`systemctl --user show-environment`.

### 2.9 Устройства ввода: трекбол (обязательно)

Главный принцип — максимально сохранить работоспособность трекбола как в
X11-эталоне `/etc/X11/xorg.conf.d/70-trackball.conf`: кнопки, метод скролла,
ускорение, lock и скорость скролла. По каждому WM фиксировать, что перенесено,
а что невозможно (с проверкой по исходникам). Трекбол — часть рабочего места,
а не опция. В X11 один файл на все указатели:
`/etc/X11/xorg.conf.d/70-trackball.conf` — `InputClass` на каждое устройство
(`ScrollMethod button`, `ScrollButton`, `ScrollPixelDistance`, `AccelSpeed`,
`ScrollButtonLock`, `ButtonMapping`). Глобального файла в Wayland нет: правила
живут в конфиге композитора и задаются на идентификатор устройства — qtile
`wl_input_rules` в `config.py`; sway `input <identifier> { … }`; Hyprland
`input { device { … } }`; niri `input { … }` в KDL.

Как не размножать правила по окружениям:

- в конфиге композитора держать только переносимые параметры (`pointer_accel`,
  `scroll_method`, `scroll_button`, `scroll_button_lock`) — по строке на
  устройство;
- `ScrollPixelDistance` и `ButtonMapping` в sway/libinput не задаются:
  `files/hwdb.d/70-mouse-remap.hwdb` и `files/evsieve/evsieve.example` —
  заготовки, на этой системе не проверены; пока проверенный путь — правила
  в конфиге композитора;
- реестр идентификаторов устройств держать в этом разделе, чтобы не искать.

| X11 | Wayland / libinput |
|---|---|
| `ScrollMethod button` | `scroll_method on_button_down` |
| `ScrollButton 3` (Kensington) | `scroll_button 0x111` (BTN_RIGHT) |
| `ScrollButton 9` (Elecom/Orbit) | в шаблонах `input.conf`/qtile принят `279` (`0x117`/BTN_TASK); если кнопка 9 мапится иначе — проверить `0x114` |
| `AccelSpeed 0.10` | `pointer_accel 0.10` (тот же диапазон) |
| `ScrollPixelDistance 25` | в sway/libinput задать нельзя; аналог — `scroll_factor 0.4` (подобрано live); в Qtile Wayland 0.37.1 недоступно |
| `ScrollPixelDistance 30` (Elecom/Orbit) | задать нельзя — скролл будет чуть быстрее |
| `ScrollButtonLock` | sway: `scroll_button_lock enabled`; в qtile `InputConfig` нет |
| `ButtonMapping` | аналога в libinput нет; при необходимости — `evsieve` |

Идентификатор устройства — `vendor:product:name` (qtile:
`qtile cmd-obj -o core -f get_inputs`; sway: `swaymsg -t get_inputs`;
Hyprland: `hyprctl devices`). Использовавшиеся устройства: Kensington Expert
(1149:4128), Elecom Deft Pro, Elecom Huge, Kensington Orbit Fusion,
Logitech MX Ergo, Nordic 2.4G — правила держать на каждое, а не на «мышь».

Sway: блок `input "<identifier>" { … }` в `~/.config/sway/input.conf`;
идентификатор — `vendor:product:Name_With_Underscores` (пробелы в имени → `_`),
сверить `swaymsg -t get_inputs`. Сейчас основной блок —
`input "1149:4128:Kensington_Expert_Mouse"` (сверено live):
`pointer_accel 0.10`, `scroll_method on_button_down`,
`scroll_button 273` (0x111 / BTN_RIGHT), `scroll_factor 0.4`. Скорость
подобрана: 0.6 ещё быстро, 0.4 — идеально; в X11 `ScrollPixelDistance 25`.
В X11 `ScrollButtonLock 1` для него выключен, поэтому параметр не задан.
Остальные трекболы из `70-trackball.conf` — шаблоны с идентификатором
`VID:PID:Name_With_Underscores`: восполнить VID:PID и имя по
`swaymsg -t get_inputs`, затем раскомментировать. Где в X11 `ScrollButtonLock 1`
— sway `scroll_button_lock enabled`. Шаблоны используют `279` (`0x117`,
BTN_TASK, X11 кнопка 9); при подключении проверить `0x114`, если мапится
иначе. `ScrollPixelDistance`/`ButtonMapping` в sway/libinput не задаются.

Qtile Wayland 0.37.1: в `InputConfig` (`libqtile/backend/wayland/inputs.py`,
проверено по исходникам) нет `scroll_factor`/`ScrollPixelDistance`
— скорость скролла конфигом не настраивается (`scroll_factor` — множитель
Sway, не API libinput). Это известный пробел/кандидат на патч/upstream.
В `~/.config/qtile/config.py` у блока трекбола стоит комментарий с этим фактом
и ссылкой на X11 (25) / sway (0.4). Остальные параметры перенесены:
`pointer_accel=0.10`, `scroll_method="on_button_down"`, `scroll_button=0x111`;
для прочих указателей `type:pointer` с `0x117`.

Проверка: скролл назначенной кнопкой, ускорение как в X11, курсор не «улетает».
В X11-сессии `70-trackball.conf` не трогать.

### 2.10 Переменные окружения (`~/.profile`)

Живой `~/.profile` (в репо — `files/profile`, синхронизируется на слепке):
условие — единый поддерживаемый список WM `qtile|i3|openbox|sway|hyprland|niri`
(комментарий: новые WM добавлять сюда; шаблон матчит и `qtile-wayland`).
В Wayland `XDG_CURRENT_DESKTOP` НЕ перезаписывается, если уже задан; иначе
`${XDG_SESSION_DESKTOP%%-wayland}` (`qtile-wayland` → `qtile`, `sway` → `sway`).
Наши session-файлы задают `DesktopNames=<wm>` (`sway`, `qtile`, ...), откуда
берётся `XDG_CURRENT_DESKTOP=sway`; `50-systemd-user.conf` (§2.6) задаёт его же
в systemd/D-Bus. `GDK_BACKEND` не задаётся. X11-поведение qtile/i3/openbox не
изменилось. Незакреплённый regex может матчить похожие имена DE — не
регрессия, помнить (§6).

- **Firefox:** с версии 121 сам выбирает Wayland — `MOZ_ENABLE_WAYLAND` не
  задаётся (`=0` — только чтобы принудительно уйти в XWayland).
- **Qt:** `QT_QPA_PLATFORM=wayland` оставлен — явно гарантирует native
  Wayland для Qt6 (Telegram и др.).
- **Electron** (Obsidian): эти переменные не действуют; у него свой
  `ELECTRON_OZONE_PLATFORM_HINT` / `--ozone-platform-hint=auto`.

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
  самостоятельный XML с `xmlns`. Рамка 1 px (тема Arc-Dark-OSX, §2.1.1).
- 4 десктопа; `W-1..4` (`GoToDesktop`), `W-S-1..4` (`SendToDesktop`),
  `W-F1..F4` — алиасы. `<follow>` явно не задан: Openbox следует за окном
  по умолчанию. `W-space` — показать стол, `W-S-space` — окно на 100 %,
  `W-S-arrows` — привязка к половинам экрана.
- Tiling-бинов `W-w`/`W-e`, `W-C-f`/`W-S-f`, `W-C-space`, `W-arrows`,
  `W-hjkl`/`W-S-hjkl`/`W-C-hjkl`, `A-C-h/l/j/k` нет; `W-S-space` — не
  resize-режим. `C-A-Left/Right` — `GoToDesktop`, не `prev/next_on_output`.
- Нет `W-m`, `W-S-m`, скретчпада и resize-режима — нормально для плавающего WM.
- Терминалы: `W-Return` = alacritty, `W-S-Return` = `terminator -m`.
- `menu.xml` генерируется; ручные правки перетираются.
- Автозапуск: `openbox-autostart` умеет `autostart.sh`; XDG-autostart
  (`/etc/xdg/autostart`) тоже срабатывает, дубли гасятся приложениями.
- Проверка: `xmllint --noout --xinclude rc.xml`; `openbox --reconfigure`.

### 3.4 sway (Wayland)

Sway принят пользователем после живой сессии; статус шага 1 — в `wm-ideas.md`.
Ограничения — §2.5 (кастомный taskbar вместо `wlr/taskbar`) и §2.9 (скорость
скролла в Qtile W).

Разбивка `~/.config/sway/`:

- `config` — точка входа: `$mod`/`$alt`, `$workspace1..10`, `font pango:Sans 7`,
  include'ы appearance/apps/keys/input, `xwayland enable`,
  `include /etc/sway/config.d/*`, `exec autostart.sh`, `exec setbg.sh default`;
  блока `bar {}` нет (§2.6);
- `appearance.conf` — цвета §2.4, `default_border pixel 0`,
  `default_floating_border pixel 0`, `gaps inner 3`,
  `hide_edge_borders --i3 none` — i3-совместимо скрывает заголовок
  tabbed/stacked-контейнера с ОДНИМ окном; при 2+ окнах заголовок/табы видны;
- `apps.conf` — пары assign/for_window `app_id` (native Wayland) + `class`
  (XWayland): pcmanfm, obsidian, firefox, vlc, transmission, VirtualBox,
  Gnome-boxes, Telegram, remmina, chrome — `layout tabbed` сохранён (вариант B,
  как в i3), поэтому окна открываются в tabbed, но с одним окном без шапки.
  Плавающие: terminator (`app_id` + `class`), org.gnome.Calculator
  (`app_id` + `class`), Gnome-screenshot. В конце `for_window [app_id=".*"] urgent enable`
  и `[class=".*"] urgent enable` — аналог Qtile W `make_urgent`: новое окно на
  неактивном столе получает urgent, Sway сбрасывает его при фокусе. Работает и
  для native Wayland Transmission, и для XWayland VLC. Sway не поддерживает
  native Wayland urgency (по man), но `for_window` помечает все новые окна;
- `keys.conf` — 122 `bindsym` с `--to-code`; канон, нативные `prev_on_output`,
  `workspaces.sh move-*`, явный `W-w`, `W-C-f`/`W-S-f` и X11-only-исключения —
  §2.1; панель/меню — §2.5; `W-Pause` → `utils.sh lock` → `swaylock`;
- `input.conf` — трекбол §2.9; `autostart.sh` — обёртка `scripts/autostart.sh sway`;
  кастомный taskbar и вотчер живут в `~/.config/waybar/` (§2.5), запускаются
  sway-веткой `wm_bar_start`.

Проверка: `sway -C -c ~/.config/sway/config` — валидация синтаксиса (rc0);
семантика команд частично проверяется только live — `swaymsg`; include — §2.6.
Портал — `xdg-desktop-portal-wlr` с пакетным
`/usr/share/xdg-desktop-portal/sway-portals.conf`: `default=gtk`,
`ScreenCast/Screenshot=wlr`, `Inhibit=none`. `wlr.portal` имеет `UseIn` с
`sway`; свой файл в `~/.config` не создавался; конкурирующие бэкенды не ставить.
Lock — `swaylock` (обои из кэша, фолбэк
`-c 000000`, §2.3). Буфер — `clipboard.sh`/`cliphist` + `wl-copy`;
`clip-mirror` Wayland-ветка, `clipmenud` гейтится (§2.8).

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

- WM/композитор; session-файл — пакетный (§4.3); порталы
  (`xdg-desktop-portal` + backend), polkit-агент, XWayland для X11-приложений;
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

1. Конфиг и wrapper `~/.config/<wm>/autostart.sh` →
   `exec ~/.config/scripts/autostart.sh <wm>`. Session-файл — наш в
   `files/sessions/`, копируется `packages` (`koljasha_wm`) в
   `/usr/share/wayland-sessions/` или `/usr/share/xsessions/`; стандарт полей
   — §1. Пакетный файл перезаписывается нашим (обновление пакета вернёт
   родной — `packages` копирует снова). Новую WM добавлять так же; sudo агент
   не запускает и системные файлы не пишет.
2. Реестр `wm.sh`: `WM_ORDER`, `WM_PROC`, `WM_BACKENDS` (массив нужен
   `wm_x11_running`; отдельной функции-дубля для бэкендов нет). Функции:
   `wm_list`, `wm_supported`, `wm_name` (override `WM_NAME`),
   `wm_x11_running`, `wm_exit`, `wm_workspaces`, `wm_workspace_action`,
   `wm_set_wallpaper`, `wm_show_desktop`, `wm_bar_kind/start/refresh_updates`.
3. Ветки по WM внутри этих функций: `wm_exit`, `wm_workspaces`,
   `wm_workspace_action`, `wm_set_wallpaper`, `wm_bar_kind`, `wm_bar_start`,
   `wm_bar_refresh_updates` (+ `wm_show_desktop`, если есть).
4. Панель: формат вывода и обновление — ветка по `wm_bar_kind` в `updates.sh`
   и `vpn_singbox.sh` (waybar), не по WM.
5. `workspaces.sh`, `setbg.sh`, `power.sh` не правятся; `autostart.sh` получает
   общую Wayland-ветку, `session-type.sh` — только комментарий. `utils.sh lock`
   от WM не зависит; `menu.sh`/`calendar.sh` имеют Wayland-toggle и ветку
   y-offset: sway → `0px`, прочие → 25px из темы (§2.5, §8.2).
6. Клавиши — свои в `~/.config/<wm>/`; канон — §2.1.
7. Проверить живой `~/.profile` (в репо — `files/profile`): единый список WM,
   Wayland-env без перезаписи заданного `XDG_CURRENT_DESKTOP` (§2.10).
8. Проверить systemd-юниты/сервисы (гейт `session-type.sh`, §2.8) и session-файл
   в `files/sessions/` (+ копирование в `packages`, §1). Где достаточно
   `XDG_SESSION_TYPE` или `session-type.sh` — WM не перечислять; неизбежные
   списки — в одном месте (`wm.sh`, `.profile`).
9. Скрипты-дубли не создавать: навигация по столам — только `workspaces.sh`.
   Общие скрипты меняются аддитивно; после правок — независимое ревью/аудит,
   проверка дублей и мёртвого кода, живая приёмка (§7, уроки §8). Документы
   обновлять по фактам после live-приёмки.

## 5. Замены для Wayland

| X11 | Wayland-аналог |
|---|---|
| picom | композитор WM (встроен) |
| polybar | waybar (sway) / hyprpanel |
| dunst | работает и в Wayland через D-Bus; mako/swaync — опция |
| clipmenu | cliphist + wl-clipboard (`clipboard.sh`) |
| xdotool (мышь) | `hyprctl`/`ydotool` (ограниченно); `W-Home` не переносится |
| xkill (`C-A-Delete`) | `W-S-q` / `kill` в sway; закрытие средствами WM |
| kblock (`W-S-Pause`) | только X11; в Wayland не биндится |
| feh (обои) | swaybg через `setbg.sh` (§2.6), hyprpaper, обои qtile |
| xbindkeys | биндинги WM (`keys.conf`) |
| i3lock | swaylock; фон — обои, jpeg/webp → `magick`, фолбэк `-c 000000` |
| redshift | gammastep / hyprsunset |
| xinput (мышь) | sway: `input <identifier>` (§2.9); qtile: `wl_input_rules` |

## 6. Подводные камни

- Session-файл: наш в `files/sessions/`, копируется `packages` в
  `/usr/share/wayland-sessions/` или `/usr/share/xsessions/`; стандарт полей
  и скрытие `i3-with-shmlog` — §1, §4.3.
- Wayland-env задаётся в `~/.profile`; дублировать в конфиге WM не нужно.
- Тип сессии — `loginctl show-session -p Type`; фолбэк — сокет `wayland-*`.
- Температура: гаммой владеет один клиент; смена — перезапуск демона
  `gammastep -O <temp>`.
- i3: переменные из include не видны в родителе.
- openbox: XInclude вставляет один элемент, обёртки-группы не годятся.
- qtile reload перезагружает подмодули каталога конфига.
- dunst на Wayland — через D-Bus (`dunstctl`); mako/swaync — опция.
- X11-only: `xdotool`, `xkill`, `clipmenu`, `feh`, `xbindkeys`, `xinput`,
  `numlockx`, `xset`, `kblock`/`W-S-Pause`.
- WM определяется в `scripts/wm.sh` (`pgrep -u $UID -x` по `WM_ORDER`);
  при нескольких WM пользователя порядок задаёт `WM_ORDER`, override —
  `WM_NAME`. Панель — по `wm_bar_kind`, не по факту процесса панели.
- `session-type.sh` — logind → сокет `wayland-*` → `wm_x11_running`.
- `.profile`: в Wayland `XDG_CURRENT_DESKTOP` не перезаписывать, если задан
  (LightDM/DesktopNames); незакреплённый regex может матчить похожие имена DE —
  не регрессия, помнить (§2.10).
- sway: `app_id` (Wayland) vs `class` (XWayland) — `swaymsg -t get_tree` (§3.4);
  `xprop` у Wayland-окон `app_id` не покажет.
- waybar GTK CSS: `height` невалиден (высота в JSON), корень `window#waybar`,
  селекторы `#custom-*`; цвета дублируются вручную (§2.4, §2.5).
- sway `input`: идентификатор с `_` вместо пробелов — `swaymsg -t get_inputs`
  (§2.9).
- waybar 0.16: в конфиге `disk` — `paths: ["/"]`, формат
  `{used:G}G | {total:G}G` (`path` deprecated по `man waybar-disk`).
- hwmon-путь температуры (`hwmon1` в конфиге) может смениться — сверить live.
- Канон не дублируется: `--to-code`/`layout toggle` — §2.1, `all-outputs` — §2.5,
  `W-S-Pause`/kblock — §2.1/§5, трекбол/скролл — §2.9.
- rofi в Wayland: toggle и `y-offset` — §2.5, §8.2.
- Шрифты/масштаб — §8.2.
- GUI через `pkexec`/root (`gufw` и др.) в Wayland не открывается: root
  теряет окружение и XWayland-auth; это не баг WM, firewall — через `ufw` CLI.
- Полный список граблей и процесса — §8.

### 6.1 Qtile: Wayland

- Раскладка — `Alt+Shift` через xkb; индикатор читает LED клавиатуры,
  клик по индикатору — no-op. Путь LED (`input4`) захардкожен в
  `keyboard.sh` — на другой машине сверить `/sys/class/leds/`.
- Календарь — `calendar.sh`: rofi-dmenu (`cal`), одинаково в X11 и Wayland.
  Позицию в Wayland задаёт WM: клиент её не выбирает. В Qtile Wayland 0.37.1
  нельзя скрывать окно через `window.hide()` перед позиционированием — падает;
  позиция задаётся через rofi/layer-shell (§2.5).

Блокировка экрана — `swaylock -i` (обои), фолбэк `-c 000000`.

Не переносятся: скругления и тени (picom), `xkill`, блокировка клавиатуры
(`W-S-Pause`, только X11), `xinput` в рантайме, «мышь с клавиатуры»
(`W-Home`, только X11 — qtile/i3; в новых WM не делаем), мост буфера
X11↔Wayland (не `clip-mirror`).

## 7. Критерии приёмки

Список ниже — критерии live-приёмки любой WM. По sway живая сессия проведена
и результат принят пользователем; фактический статус и ограничения — §7.1.
Чекбоксы остаются шаблоном для будущих WM, а не постфактум-отметками.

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
- [ ] reload (`W-S-r`), выход, меню питания; в sway нет `W-C-r` restart;
- [ ] бар: модули, палитра, клики (столы/громкость/часы), трей;
- [ ] Wayland: трей через StatusNotifier/tray-модуль, X11-часть не сломана;
- [ ] автозапуск после логина: апплеты по одному, без дублей;
- [ ] session-файл стартует из LightDM; повторный вход работает;
- [ ] в логах нет ошибок include/конфига.

### 7.1 sway: итоги живой приёмки

Живая сессия проверена, результат принят пользователем; шаг 1 в `wm-ideas.md`
закрыт. Подтверждено фактами: sway 1.12 и waybar 0.16; 122 `bindsym --to-code`;
`gaps inner 3`, окно y=28 (25+3); палитра и порядок модулей §2.5; нативные
`prev_on_output|next_on_output` только для существующих столов; перенос окна
`workspaces.sh move-*`; явный цикл `W-w`; `hide_edge_borders --i3 none`;
`for_window ... urgent enable`; `scroll_factor 0.4`; rofi `y-offset: 0px`.

Зафиксированные ограничения (не требуют «доделать ради паритета»): ограничения
панели — §2.5; скорость скролла Qtile W 0.37.1 — §2.9.

Прежние ограничения `wlr/taskbar` (только активная вкладка в tabbed/stacking,
нет клика «на предыдущее») сняты заменой модуля: кастомный `taskbar.py`
показывает все окна стола, включая скрытые вкладки, а клик по активному слоту
даёт предыдущее MRU окно (§2.5). Живой прогон taskbar принят: одиночное окно,
2+ окна, tabbed/stacking со скрытыми, но видимыми и кликабельными вкладками;
клик по неактивному слоту → фокус, по активному → предыдущее, одиночный
активный → no-op; скретчпад исключён, плавающие текущего стола включены;
Unicode/`<&>`/длинные имена, 11+ окон с overflow `+2` и его кликом; reload
waybar и синглтон вотчера; в `/tmp/waybar.log` и `/tmp/waybar-taskbar.log`
нет ошибок. Проведён и прогон отката: stock `wlr/taskbar` восстановлен из
предыдущих версий файлов (эквивалент git-истории `3c129e1`), кастомные файлы
затем успешно возвращены (§2.5).

Ниже — контрольный список live-прогона sway (шаг 1); общий шаблон для новых WM — §7:

- [ ] `sway -C -c ~/.config/sway/config` — rc0; `swaymsg` отвечает;
- [ ] waybar стартует один раз, в `/tmp/waybar.log` нет CSS-ошибок;
- [ ] бар: палитра §2.4, высота 25, порядок модулей §2.5 без анимаций;
- [ ] бар (замер по скриншоту): высота 25px; разделители 16px с отступами;
      подчёркивания 85% с зазорами; центр taskbar в свободном промежутке;
      `tooltip:false`; шрифт 12px;
- [ ] клики бара: меню, столы, taskbar, громкость, яркость, память, диск,
      singbox, обновления, часы; `%S` тикает; трей — SNI справа;
- [ ] taskbar: скрытые вкладки tabbed/stacking видны и кликабельны, клик по
      активному слоту → предыдущее MRU, скретчпад скрыт, overflow при >10,
      синглтон вотчера, нет ошибок в `/tmp/waybar-taskbar.log`;
- [ ] столы 1..10, `W-x`/`W-S-x`, меню `W-grave`, календарь по часам,
      rofi `W-a`/`W-S-a`/`W-Tab`;
- [ ] обои: `setbg.sh default` и `W-C-b`, `/tmp/swaybg.log`, один `swaybg`;
- [ ] lock `W-Pause`: swaylock, обои из кэша, фолбэк `-c 000000`;
- [ ] буфер: `clipboard.sh`/cliphist, `clip-mirror` активен, `clipmenud` нет;
- [ ] скриншоты: `Print`/`W-Print`/`W-S-Print`;
- [ ] уведомления dunst, polkit-агент;
- [ ] звук/яркость/температура/память/диск в баре и по клавишам;
- [ ] VPN/обновления: статус и клик `change`;
- [ ] питание/выход, `W-S-r` reload; `swayidle` нет;
- [ ] режимы resize/gaps, scratchpad, XWayland/Qt/Firefox, портал;
- [ ] трекбол по `swaymsg -t get_inputs`: скролл, ускорение, `pointer_accel`;
- [ ] LightDM: вход и повторный вход, `XDG_SESSION_TYPE=wayland`,
      `XDG_CURRENT_DESKTOP=sway`, `xdg-desktop-portal-wlr`;
- [ ] один экземпляр waybar/swaybg/апплетов;
- [ ] нет swayidle, эффектов и анимаций;
- [ ] регрессия: qtile X11/Wayland, i3, openbox — без изменений.

## 8. Уроки: добавление WM

Первый заход со sway провалился не из-за отсутствия инструкции, а потому что
работали по статике/фейкам и объявляли готовым без живой сверки с эталоном
i3/qtile. Сессия заняла день; первый вариант был нерабочим. Ниже — чек-лист,
чтобы не повторить.

### 8.1 Готовность

Новая WM не готова, пока живая сессия не сравнена с эталоном по скриншотам,
замерам и поведению. Проверять реальные приложения (GTK, Qt, XWayland, native
Wayland), русскую и английскую раскладки, клавиши, rofi, обе панели, urgent,
плавающие/tabbed/stacking окна и трекбол. Статический паритет и ревью — не
приёмка; docs обновлять по фактам после live-прогона.

### 8.2 Конкретные грабли

- Sway `bindsym` по keysym ломается в русской раскладке — только `--to-code`
  (122 в `keys.conf`); то же проверять у любой новой WM.
- Порядок токенов `layout toggle` важен: sway 1.12 — `split tabbed`, но i3 4.25.1 —
  `tabbed split` (иначе `split` первым меняет ориентацию, как `W-e`); stacking убран из
  цикла в обеих WM; клики панелей повторяют команду своей WM.
- `workspace prev_on_output|next_on_output` посещает только существующие столы
  (эталон i3); `workspaces.sh` поддерживает `move-prev|move-next` для переноса
  по всем 10; не создавать новый скрипт и не инлайн `exec swaymsg`.
- Правила `layout tabbed` из i3/apps.conf дают заголовок в tabbed/stacked даже
  с одним окном — `hide_edge_borders --i3 none` (как в i3).
- Sway не поддерживает native Wayland urgency; аналог Qtile `make_urgent` —
  `for_window [app_id=".*"] urgent enable` и то же для `class`.
- `sway/language` в этой сборке пуст — `keyboard.sh` + `custom/keyboard`.
- Waybar не поддерживает `height` в GTK CSS и `border-right` полной высоты —
  высота в JSON, разделитель/подчёркивание — CSS-градиенты/background-size.
- `all-outputs` у `wlr/taskbar` показывает чужие столы — не использовать;
  tabbed/stacking со скрытыми вкладками закрыт кастомным `taskbar.py` (§2.5).
- rofi в Wayland не закрывается кликом по бару — toggle в `menu.sh` и
  `calendar.sh`.
- layer-shell в sway уже учитывает высоту бара → `y-offset: 0px`; в Qtile W/X11
  берём 25px из темы.
- Шрифты X11/Wayland: `font pango:Sans 7`, waybar 12 px, rofi 11, terminator 10;
  масштаб 1.0 в обеих сессиях, `WINIT_X11_SCALE_FACTOR` не задавать.
- Трекбол: X11 `ScrollPixelDistance 25`, sway `scroll_factor 0.4` (0.6 быстро),
  Qtile W 0.37.1 не имеет поля скорости в `InputConfig` — патч/upstream.

### 8.3 Процесс

- Один адаптер `scripts/wm.sh`: реестр, детекция, команды WM и панели; новые
  WM — ветки там, а не отдельные скрипты-дубли.
- Изменения общих скриптов — аддитивные; X11-ветки не переписывать.
- После правок — независимое ревью/аудит, проверка дублей и мёртвого кода
  (например, неиспользуемые функции удаляются), затем живая приёмка.
- Проверять `check.sh`, `-C`/валидаторы конфигов, скриншоты и замеры; docs —
  по фактам после приёмки, репо `~/tmp/archlinux` — только по отдельной команде.
- Аудит/поиск ссылок и дублей — по явному списку файлов/каталогов, а не
  рекурсивным `grep -R` по всему `~/.config` (большое дерево/симлинки —
  риск зависания).

## 9. Шаблон запроса для новой сессии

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
