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
  hyprland 0.57.2-5, xdg-desktop-portal-hyprland 1.5.0-3, waybar 0.16,
  polybar 3.7.2, alacritty 0.17, terminator 2.1.6,
  rofi 2.1.2 (сборка с Wayland), dunst 1.13.2.
- Сессии: X11 — i3, openbox, qtile; Wayland — qtile, sway, hyprland.
  Session-файлы — наши (`files/sessions/`, копируются `packages`, ветка
  `koljasha_wm`) в `/usr/share/xsessions/` и `/usr/share/wayland-sessions/`;
  стандарт полей: `Name`, `Comment`, `Exec`, `TryExec`, `Type=Application`,
  `DesktopNames=<wm>`; `i3-with-shmlog.desktop` скрыт (`.hide`). Имена сессий:
  `X11 • <wm> [Polybar]` / `Wayland • <wm> [Waybar]` — Polybar у i3/openbox,
  Waybar у sway/hyprland. Живой `/usr/share/wayland-sessions/hyprland.desktop`:
  `Name=Wayland • Hyprland • Waybar`, `Exec`/`TryExec=start-hyprland`,
  `DesktopNames=Hyprland`; `hyprland-uwsm.desktop` удаляется в `packages`
  (uwsm не стоит, LightDM-альтернатива не нужна). Бэдж
  `hyprland_badge-symbolic.svg` — в `files/badge/`, ставится `packages`.

### 1.1 Wayland: отличия

Wayland-ветка автозапуска минимальна: gammastep, `nm-applet --indicator`,
`wl-paste --watch cliphist store`, панель — по `wm_bar_kind` (waybar у sway и
hyprland), обои — `config.py` у qtile / `setbg.sh` + общий `swaybg` у sway и
hyprland (§2.6). X11-путь не ломать: новое добавлять backend-ветками рядом
с существующими.
Контракт скриптов — §2.3, замены X11→Wayland — §5, env — §2.10, тип сессии —
§6, что не переносится — §6.1.

## 2. Инварианты (обязаны сохраниться)

### 2.0 Кросс-WM безопасность (главный инвариант)

Правка для одного окружения не должна ломать другое: qtile Wayland ↔ qtile X11,
i3, openbox, sway, hyprland — и так же для любой **будущей** WM (niri и т.д.).
Многие файлы общие (`scripts/`, `autostart.sh`, systemd-юниты, polybar),
поэтому правило действует в обе стороны.

1. **Ветвление, а не замена.** Новое поведение — внутри `qtile.core.name ==
   "wayland"` / `XDG_SESSION_TYPE` / `session-type.sh`; существующая ветка
   остаётся без изменений.
2. **Общий файл — проверяй всех потребителей**: qtile (оба backend), i3,
   openbox, sway, hyprland, polybar, waybar, systemd. Если файл общий —
   только аддитивно.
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
| Раскладки | `W-w` — split↔tabbed (sway/i3), у hyprland — цикл пары max↔nonmax; `W-S-w` — split v (sway/i3) / смена пары (hyprland); `W-C-w` — split h (sway/i3); `W-e` — split orientation (sway/i3) / `group.toggle` (hyprland) |
| Скретчпад | `W-BackSpace` — показать; `W-S-BackSpace` — move to scratchpad / `special:scratchpad` (sway, i3, hyprland) |
| Мышь с клавиатуры | `W-Home` (режим) |

`W-Pause` — единая блокировка экрана во всех WM (`utils.sh lock`: i3lock в
X11, swaylock в Wayland). Блокировка клавиатуры (`kblock.py`, `W-S-Pause`) —
только X11; в sway не биндится. Все `bindsym` sway используют `--to-code`
(122 в `~/.config/sway/keys.conf`): бинд по keycode работает в русской
раскладке, как эталон i3. `A-C-Left/Right` (и h/l) — нативные
`workspace prev_on_output|next_on_output`: только существующие столы, это
эталон, не баг. `A-C-Down/Up` (и j/k) переносят активное окно по всем 10
именованным столам с заворотом: в i3 — `~/.config/i3/move_window.sh left|right`
(метки из settings.sh), в sway/hyprland — `workspaces.sh move-prev|move-next`.
`W-w` задан явным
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

Бар занимает верхние 25 px; у sway/hyprland waybar имеет `margin-top/left/right
= 1` (одинаково, как margin 1 у bar в qtile), скругление `border-radius: 5px`;
у i3 polybar — `radius = 5` в `polybar/base.ini` (такое же скругление бара).
Окно начинается ниже бара и отступает от боковых краёв. Floating-окна можно
двигать вплотную к краю — это норма. Скругление рамок окон — только у
Hyprland (`decoration.rounding=5`); sway и i3 окна прямоугольные.

| WM | Бар | Отступы и рамки | Геометрия окна |
|---|---|---|---|
| sway (Wayland) | waybar 25 px сверху, margin 1, radius 5 | `gaps inner 3`; outer не задан → 0; `default_border pixel 0` и `default_floating_border pixel 0` | x=3..край−3, y=28 (25+3), низ — 3 px от края |
| hyprland (Wayland) | waybar 25 px сверху, margin 1, radius 5 | `border_size=1` (#757575 / #222222); gaps на стол: monocle `gaps_out=1`, dwindle 3/3, scrolling `gaps_in=3`, `gaps_out={top=3,right=0,bottom=3,left=0}` (внешние 3, между колонками 6) | dwindle/scrolling — внешние 3 px, monocle — 1 px (как Max 1px в qtile) |
| i3 (X11) | polybar 25 px, radius 5 (`polybar/base.ini`) | `gaps inner 3`; в `polybar/base.ini` `[global/wm] margin-top/bottom=3` — на фактическую геометрию не влияет | x=3.., y=28.. |
| qtile X11/Wayland | бар `size=25`, `margin=(1,1,1,1)` | группы 1–3: `layout.Columns(margin=3, border_width=1)`; группы 4–10: `layout.Max(margin=1)` (border_width не задан) | группы 4–10 объявлены с `layout="max"`; Columns даёт 3 px вокруг окна |
| Openbox | `<margins><top>5</top>` | inner gaps нет; рамка 1 px (тема Arc-Dark-OSX: `border.width: 1`, `keepBorder=yes`) | верхний margin 5 px, рамка 1 px |

### 2.2 Рабочие столы

10 столов с номерами и иконками: `1: … 10: ` (иконка — приватный глиф Nerd Font).
Единый источник меток — `~/.config/scripts/settings.sh`: include в i3/sway
и парсеры в `wm.sh`, `workspaces.lua` (hyprland) и `groups.py` (qtile).
Меню столов — общий скрипт `scripts/workspaces.sh change|move`; контракт
`wm_workspaces` — `display<TAB>target<TAB>is_current`: display — метка с
иконкой для меню/`-select` во всех WM, target — нативный селектор WM
(qtile/i3/sway — метка, hyprland — числовой id, openbox — индекс wmctrl).
У hyprland столы не persistent: создаются при использовании; бар показывает
только существующие плюс активный. Метки задаёт `hl.workspace_rule.default_name`
из общего файла; W-1..W-0 остаются числовыми. Раскладка и gaps — тоже в правиле
каждого стола: 1–3 scrolling (niri), 4–10 monocle (max, включая стол 6).
Пара по умолчанию — niri-max; `W-w`/`W-S-w` меняют правило текущего стола через
`layout-cycle.sh cycle|toggle-pair`.

### 2.3 Скрипты: контракт

Действия — через готовые скрипты (таблица ниже). Инлайн допустим только для
команд самого WM и запуска приложений. Новые скрипты и WM-ветки — по согласованию.

| Скрипт | Аргументы / поведение |
|---|---|
| `wm.sh` | source-only: реестр WM, детекция, команды WM и панели (§4.3), `wm_workspaces` (контракт §2.2) |
| `settings.sh` | общий файл настроек: метки `$workspace1..10`, `WALLPAPER_DIR`, `WALLPAPER_DEFAULT`; include в i3/sway, парсится скриптами/wm.sh/Wayland/Qtile (не source) |
| `workspaces.sh` | `change\|move\|move-prev\|move-next`; меню (rofi) или перенос активного окна на соседний из 10 столов с заворотом; данные/действия — через `wm.sh` |
| `menu.sh` | rofi-dmenu, тема `menu.rasi`, 12 строк (10 пунктов + 2 разделителя) |
| `calendar.sh` | rofi-dmenu (`cal`, ◀/▶), тема `cal.rasi`, правый край; X11 и Wayland |
| `screenshot.sh` | `full\|region\|edit`; X11 — `maim`, Wayland — `grim`/`slurp`; правка — `swappy` |
| `volume.sh` | без аргумента — громкость: один `wpctl get-volume @DEFAULT_AUDIO_SINK@` и парсинг в bash, фолбэк `pactl`; `change` — меню (без изменений) |
| `brightness.sh` | без аргумента — вывод; `change` — яркость; `temperature` — redshift / gammastep |
| `power.sh` | меню; `exit\|suspend\|reboot\|poweroff` — действие без меню |
| `password.sh` | меню; `generate` — `openssl` + буфер (`wl-copy` / `xsel`) |
| `vpn_singbox.sh` | без аргумента — статус: один `systemctl is-active sing-box.service` и один `wm_bar_kind` для формата; `change` — toggle |
| `updates.sh` | формат по `wm_bar_kind`: polybar/waybar — статус / `change` — `terminator -x yay -Su --removemake --cleanafter`; qtile — только `change`, без аргумента — пусто |
| `memory.sh` | `memory.sh [compact]`: один awk по `/proc/meminfo`, как htop 3.5.3 (`Meter_humanUnit`: total=MemTotal, used=total−(MemFree+Buffers+Cached+SReclaimable)+Shmem, точность 2/1/0 с округлением-клампом); без аргумента — например `2.09 Gb•7.65 Gb` (polybar `memory_htop`), с `compact` — например `2.09G•7.65G` (waybar `custom/memory` `exec … compact`, interval 2; qtile `MyGenPollText` вызывает `scripts["memory"]` с `compact`, interval 2); `MyMemory`/psutil не используются |
| `shell.sh` | `alacritty\|terminator`, каталог из `/tmp/whereami` |
| `mouse_utils.sh` | `left_right\|scroll_button` |
| `utils.sh` | `picom\|lock\|desktop`; lock: обои из кэша, `i3lock` / `swaylock`; desktop — openbox |
| `kblock.py` | блокировка клавиатуры (`XGrabKeyboard`), только X11 |
| `keyboard.sh` | `change` — смена раскладки по клику; индикатор в sway/hyprland — нативные модули (канон — §2.5), в qtile — свой виджет; sway: `swaymsg input type:keyboard xkb_switch_layout next`, hyprland: `hyprctl switchxkblayout <main> next`, X11: `xkb-switch --next`; qtile Wayland: `qtile cmd-obj -o core -f set_keymap` (оба ключа `layout` и `options` — в одном `-k`: два `-k` перезаписывают kwargs в qtile 0.37.1) + файл порядка `${XDG_RUNTIME_DIR:-/tmp}/qtile-keyboard-layout.order` (0600, только `us,ru`/`ru,us`, иначе `us,ru`) и LED `input4`; `Alt+Shift` — через XKB |
| `clipboard.sh` | Wayland (`W-c`): `cliphist` → rofi → `wl-copy`; в X11 — `clipmenu` |
| `clip-mirror.sh` | CLIPBOARD → PRIMARY, один юнит на обе сессии: X11 — `clipnotify` + `xclip` (без изменений); Wayland — `wl-paste --watch` → mirror: MIME — первая строка `timeout 1 wl-paste --list-types` (фолбэк `text/plain;charset=utf-8`) в `wl-copy --primary --type`, не `xdg-mime` (тот висит на xprop из-за stale `/tmp/.X11-unix/X0`); stale `WAYLAND_DISPLAY` → самый свежий живой сокет `wayland-*` (проба `timeout 0.3 wl-paste --watch true`, rc=124); env импортирует autostart.sh в обеих ветвях |
| `setbg.sh` | обои: случайные (`W-C-b`) или `default` из `settings.sh` (парсер, не source); X11 `feh`, Wayland `wm_set_wallpaper`; кэш |
| `firefox-bookmarks-backup.sh` | rsync закладок Firefox по таймеру; от WM не зависит |
| `session-type.sh` | `x11\|wayland`; logind → сокет → `wm_x11_running`; для systemd/вне сессии |
| `autostart.sh` | `<wm>`; панель — `wm_bar_start`, `export WM_NAME`; X11/Wayland — см. §2.6 |
| `xbindkeys.sh` | X11-only, запускается из autostart |

Рантайм-зависимости (ставятся `packages`): `rofi` (темы `menu.rasi`/`cal.rasi`),
`cal`, `dmenu`, `magick`, `swaylock`/`i3lock`, `feh`, `gammastep`/`redshift`,
`clipnotify`/`xclip`/`clipmenud`, `cliphist`/`wl-copy`/`wl-paste`,
`grim`/`slurp`/`swappy`/`maim`, `pactl`/`brightnessctl`, `xdotool`/`wmctrl`/`jq`,
`openssl`/`pass`/`gpg`/`xsel`, `python`, `wpctl` (pipewire, громкость),
`pactl` (фолбэк).

Тип сессии: в сессионных скриптах — `${XDG_SESSION_TYPE:-x11}`; `session-type.sh`
— для systemd (`ExecCondition`) и того, что переживает смену сессии. WM —
только через `scripts/wm.sh` (`wm_name`; override `WM_NAME` — для тестов).

У hyprland `W-w` циклит пару текущего стола (max ↔ nonmax),
`W-S-w` меняет пару niri-max ↔ tiling-max, `W-e` — нативные вкладки
(`group.toggle`); `A-Tab` — `cycle_next({tiled=true})`, работает и в monocle;
`W-Up/Down` (k/j) внутри группы — prev/next, в monocle — цикл окон, иначе
направленный фокус. `resolve_binds_by_sym=false` соответствует sway
`--to-code`. `W-Left/Right` (h/l) — обычный направленный фокус,
`movefocus_cycles_groupfirst` остаётся false.

`move_window.sh` и `show_binding.sh` — в `~/.config/i3/`, не в `scripts/` (§3.2).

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
(`#rrggbb`). Свойство `height` в GTK CSS невалидно — высота задаётся в JSONC
`~/.config/waybar/base.jsonc` (`"height": 25`), не в `style.css`.
Конфиг waybar — JSONC: русские `//`-комментарии допустимы; `style.css` — GTK CSS,
комментарии там только `/* */`. Точки входа — `config-sway` и `config-hyprland`,
обе включают `base.jsonc`; старого `~/.config/waybar/config` нет.

### 2.4.1 Единый стиль (обязателен)

Все WM и их панели должны выглядеть как одна система: цвета — только из
`palette.ini` (§2.4; единственное исключение — `#666666` неактивного слота
taskbar, §2.4), одинаковые иконки, акценты и подчёркивания для одинаковых
смыслов (меню и индикатор раскладки клавиатуры — красный `#bd2c40`, глиф
раскладки окон — жёлтый `#ffb52a`, статус — жёлтый `#ffb52a`,
разделители/подчёркивания — как в §2.5), без «своего стиля» в новой WM.
Пример синхронизации: красная иконка клавиатуры `U+F11C` в waybar — нативные
`sway/language`/`hyprland/language` (CSS-селектор `#language`), в polybar —
`[module/xkeyboard]`, в qtile — `bar.py`; глиф `custom/layout` (waybar) и
polybar `i3_layout` — жёлтый `#ffb52a`. Канон индикатора — §2.5.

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
- **Wayland (sway, hyprland): waybar** — `~/.config/waybar/base.jsonc` (общие
  опции и модули), точки входа `config-sway` и `config-hyprland`, общий
  `style.css` (§2.4). Старого `~/.config/waybar/config` нет; sway и hyprland
  видят один и тот же бар, отличаются только модули WM.
  - конфиг — JSONC (русские `//`-комментарии), стиль — GTK CSS (`/* */`);
    `"height": 25`, `"spacing": 0`, `"fixed-center": false` — центр taskbar
    в свободном промежутке между левой и правой группами, не по центру экрана;
    если ширина не влезает — эвристика Gtk; `margin-top/left/right: 1` в
    `base.jsonc` — одинаково для sway и hyprland (как margin 1 у qtile bar);
    слоты taskbar — `custom/taskbar-0..9`;
  - порядок: слева `custom/menu` → `custom/layout` → `custom/workspaces` →
    `sway/mode` (у hyprland — `hyprland/submap`) → `custom/ws-0..9`; центр
    `custom/taskbar-0..9`; справа нативная раскладка → `pulseaudio` →
    `backlight` → `temperature` → `custom/memory` → `disk` → `custom/singbox`
    → `custom/updates` → `clock` → `tray`; палитра §2.4, без анимаций/переходов;
  - раскладка — канон: обе точки входа переопределяют `modules-right` и
    используют нативный модуль (`sway/language` в `config-sway`,
    `hyprland/language` в `config-hyprland`), оба с
    `format: "<span foreground='#bd2c40'></span>  {shortDescription}"`
    (красный `U+F11C` + короткий код), `on-click` —
    `~/.config/scripts/keyboard.sh change`, `tooltip: false`. Модуль
    event-driven, без polling; waybar 0.16.0 поддерживает
    `{shortDescription}` в обоих модулях. Общего `custom/*` для раскладки в
    `base.jsonc` нет, CSS — `#language` (урок — §8.2);
  - нативные `sway/workspaces` и `hyprland/workspaces` заменены в ОБЕИХ точках
    входа на `custom/ws-0..9` (`wsbar.py` + `slot-cat.sh`, сигнал 11): единый
    вид, только существующие столы, urgent и клик по активному — на предыдущий;
  - `tooltip: false` у всех модулей, где опция есть; у слотов taskbar и wsbar
    `tooltip: false`, `tooltip-format` не используется;
  - клики: `custom/menu` → `menu.sh`; `custom/layout` — у sway статичный глиф
    `printf ''` (`swaymsg layout toggle split tabbed`, эмуляция W-w; без
    аргументов — W-e/split), у hyprland `layout-cycle.sh icon` (глиф пары:
    tiling-max `\uf0db`, niri-max `\uf0c9`) и клик `layout-cycle.sh cycle`
    (=W-w); `custom/workspaces` (`printf ''`) — левый `workspaces.sh change`,
    правый `move`; `sway/mode`/`hyprland/submap` — нативные режимы; слоты
    taskbar — левый `taskbar.py click N` (см. ниже), средний/правый — без
    действия; раскладка — канон выше (`keyboard.sh change` по клику);
    `pulseaudio` — левый mute, правый `volume.sh change`, scroll-step 2 (2 %);
    `backlight` — `brightness.sh change`, interval 5;
    `temperature` — hwmon1 (`/sys/devices/platform/coretemp.0/hwmon/hwmon1/temp1_input`),
    critical 80, `format-critical`, interval 2; `custom/memory` —
    `exec = ~/.config/scripts/memory.sh compact`, interval 2, формат с зелёным
    глифом `` и `{}`, вывод например `2.09G•7.65G`, клик `terminator -x htop`;
    `disk` — `paths: ["/"]`, `{used:G}G•{total:G}G` (например `31.3G•48.9G`),
    interval 5, клик `terminator -x ncdu`; разделитель `•` (U+2022) без
    пробелов — во всех панелях и скриптах;
    `custom/singbox`/`custom/updates` — `return-type: json`, `escape: false`,
    классы JSON: singbox `active|inactive`, updates `updates|no-updates`;
    singbox interval 5, updates interval 600 + `signal: 8`, клик `change`;
    `clock` — interval 1, locale `ru_RU.UTF-8`,
    формат с `%S`, клик `calendar.sh`; `tray` — SNI справа;
  - `all-outputs` не используется: `true` лечит пропажу вкладок, но показывает
    окна других рабочих столов — отклонено; скрытые вкладки теперь показывает
    кастомный taskbar (см. ниже). У hyprland штатный `hyprland/workspaces`
    не видит «тихие» окна на неактивных столах — поэтому столы тоже кастомные;
    дополнительное поведение клика по активному столу — переход на предыдущий
    (в i3 такого нет);
  - CSS: корень `window#waybar`, `border-radius: 5px` (одинаково в sway и
    hyprland, как `decoration.rounding=5` у Hyprland), фон `rgba(34,34,34,.95)`,
    шрифт `"FontAwesome","DejaVu Sans Mono"` 12 px, цвета §2.4; `height` не
    в CSS; разделитель — `background-image:
    linear-gradient(#99d3ff,#99d3ff)`, слой `1px 16px`,
    `background-position: right center; no-repeat`; подчёркивание — второй слой
    `2px`×85% (`center bottom`) цвета модуля, у каждого виджета своя линия с
    зазорами, не `border-bottom`; у `#custom-ws-N.active` фон `#444444` и
    зелёная линия 85%; у `#custom-taskbar-N.active` — зелёная линия `#55aa55`
    85%×2px (`center bottom`) и цвет `#99d3ff`, фон прозрачный; у
    `#custom-ws-N.urgent` — `background-color:#bd2c40`, `color:#f3f4f5`;
    у слотов wsbar/taskbar разделителя нет; `#custom-singbox`/`#custom-updates` —
    классы `.active`/`.updates`; `#custom-taskbar-N` — `#666666` (неактивное
    окно, исключение §2.4), `padding: 0 5px`, у слота 0 `padding-left: 10px`;
    селектор раскладки — `#language` (не `#custom-keyboard`): красный глиф и
    подчёркивание `#bd2c40` (канон выше); пустые слоты скрываются; tooltip
    стилизован; левые модули `padding: 0 7px`, правые `0 5px`; рамки —
    глобальный `* { border: none }`, отдельные `border-*: none` не нужны;
  - запуск — `wm_bar_start` из `wm.sh` (§2.6): обе Wayland-ветки перед waybar
    запускают `taskbar.py watch` (detached, `setsid nohup`, лог
    `/tmp/waybar-taskbar.log`) и `wsbar.py watch` (лог `/tmp/waybar-wsbar.log`);
    `flock` не допускает дублей; reload/restart waybar сохраняет работу.
    Вотчики пишут `watch.pid` только после начального снимка; `wm_bar_start`
    ждёт маркер taskbar до ~1 с, затем wsbar до ~1 с (худший случай ~2 с),
    и лишь затем стартует waybar с
    `-c config-sway|config-hyprland` (общий `style.css`, `-s` не передаётся) —
    начальные SIGRTMIN+9/+11 не убьют его до установки обработчиков сигналов;
    `wm_bar_refresh_updates` шлёт SIGRTMIN+8, а при фолбэке перезапускает
    waybar с тем же конфигом WM.

  Кастомный taskbar (sway и hyprland) — детали:

  - причина: `wlr/taskbar` в `tabbed/stacking` показывает только активную
    вкладку (Sway шлёт `output_leave` скрытым), `all-outputs: true` лечит это,
    но показывает окна чужих столов — поэтому модуль заменён своим;
  - файлы: `~/.config/waybar/taskbar.py` (Python 3 stdlib, executable),
    `base.jsonc` + обе точки входа и `style.css`. Два бэкенда: `SwayBackend`
    (`swaymsg subscribe` + `get_workspaces`/`get_tree`) и `HyprlandBackend`
    (`hyprctl -j` + `.socket2.sock`; `clients[]`, `address`, `hidden`,
    `workspace.type/name`). Бэкенд выбирается по окружению: override
    `TASKBAR_BACKEND`/`WSBAR_BACKEND` для тестов, иначе env
    `HYPRLAND_INSTANCE_SIGNATURE` (hyprland) или `SWAYSOCK` (sway), а не по
    имени WM из `wm.sh`. Hyprland показывает все
    вкладки (`hidden` не фильтруется, как в sway), исключает `special:*`
    (аналог скретчпада), фокус — по адресу окна, порядок стабилен по адресу.
    MRU/overflow/CLI/MRU-клик без изменений относительно sway;
  - откат (sway): старые config и style.css → `~/.config/waybar/`, wm.sh →
    `~/.config/scripts/` из git-истории слепка `~/tmp/archlinux` (коммит
    `3c129e1`, до коммита taskbar) или из своего бэкапа; остановить вотчер по
    `watch.pid` (SIGTERM), удалить `taskbar.py`, reload/restart waybar —
    вернётся stock `wlr/taskbar`; живой прогон отката прошёл (§7.1).
  - модули: `modules-center` = `custom/taskbar-0..9`; каждый `exec =
    ~/.config/waybar/slot-cat.sh taskbar N` (быстрый читатель готового JSON,
    без запуска Python в горячем пути), `on-click = ... taskbar.py click N`,
    `signal: 9` (SIGRTMIN+9; сигнал 8 занят `custom/updates`),
    `return-type: json`, `escape: false`, `hide-empty-text: true`,
    `tooltip: false`, без `interval`, без middle/right click;
    `render 99`/плохой аргумент → exit 2, без traceback;
  - состояние: `$XDG_RUNTIME_DIR/waybar-taskbar/` (0700, файлы 0600, фолбэк
    `$XDG_CACHE_HOME`), atomic write, симлинки отвергаются: `state.json`,
    `slot-0..9.json`, `watch.lock`, `watch.pid`. Вотчер-синглтон через `flock`,
    событийный (`window`/`workspace`/`output`), дебаунс 10 мс; SIGTERM/SIGINT —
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
  - живая приёмка sway — §7.1, hyprland — §7.2.

  Кастомные столы (sway и hyprland) — детали:

  - файлы `~/.config/waybar/wsbar.py` (watcher + `render N`/`click N`) и тот же
    `slot-cat.sh wsbar N` в `exec` слотов `custom/ws-0..9`; сигнал 11
    (SIGRTMIN+11; 8 — обновления, 9 — taskbar); состояние в
    `$XDG_RUNTIME_DIR/waybar-wsbar/` (atomically, `watch.pid` после снимка);
  - только существующие столы (у hyprland non-persistent), имя печатается
    дословно; активный важнее urgent. Sway urgent берёт из JSON `swaymsg`
    (`for_window ... urgent enable`, §3.4); у hyprland отдельного
    urgent-правила нет — новое окно на неактивном существующем столе помечает
    вотчер, сброс при фокусе; клик по активному столу — переход на предыдущий;
  - производительность: у hyprland прямое чтение команды через сокет
    `.socket.sock` (фолбэк
    `hyprctl -j`), дебаунс 5 мс, пропуск неизменившихся состояний и сигналов,
    события `activewindow*` из подписки убраны (смена фокуса внутри стола не
    меняет слоты). `slot-cat.sh` заменяет 10 запусков Python на каждое
    обновление панели: ~4 мс на вызов (~40 мс на 10) против ~104 мс на вызов
    Python-рендера (~1038 мс на 10), замер live.

  Ограничения текущей панели (waybar 0.16 + taskbar.py/wsbar.py):

  - фиксированные 10 слотов: при >10 окнах слот 9 — `+N`, скролла нет;
  - иконки — монохромные глифы FontAwesome, не реальные картинки приложений;
  - средний клик (закрытие) и правый (меню) не задействованы;
  - MRU сбрасывается при перезапуске вотчера (справедливо для обоих WM).
- **Меню/календарь в Wayland** (`menu.sh`, `calendar.sh`): повторный клик по
  виджету закрывает rofi; sway и hyprland → `y-offset: 0px` (Waybar через
  layer-shell уже учитывает высоту бара), qtile/i3/openbox → 25px из темы.
  Подробности — §8.2.
- **Wayland-панель** — waybar (sway и hyprland, выше); под qtile waybar не
  используется (нет ext-workspace-v1, см. `wm-ideas`, §waybar).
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
Импорт окружения в systemd --user (до рестартов буфера): X11 — `DISPLAY`,
`XAUTHORITY`, `XDG_CURRENT_DESKTOP`, `XDG_SESSION_TYPE`; Wayland —
`WAYLAND_DISPLAY`, `XDG_CURRENT_DESKTOP`, `XDG_SESSION_TYPE` (иначе юниты
наследуют stale `DISPLAY`/`WAYLAND_DISPLAY` прошлой сессии). sway дополнительно
импортирует env из `/etc/sway/config.d/50-systemd-user.conf` (§2.8).
Общие пути (`WALLPAPER_DIR`, `WALLPAPER_DEFAULT`) и метки столов — `scripts/settings.sh`;
WM-локальные `autostart.sh` — тонкие обёртки: sway →
`scripts/autostart.sh sway`, hyprland → `scripts/autostart.sh hyprland`
(вызывается из `hl.on("hyprland.start")` в `hyprland.lua`). Общий скрипт
ветвится только по типу сессии; новая WM добавляется аргументом, не копией
логики.

Конфиг sway (`~/.config/sway/config`) — точка входа: include'ы appearance/apps/
keys/input, `xwayland enable`, `include /etc/sway/config.d/*` (импорт env в
systemd/D-Bus, в т.ч. `50-systemd-user.conf`), `exec autostart.sh`,
`exec setbg.sh default`, `font pango:Sans 7` (как в i3; заголовки
tabbed/stacked), `floating_modifier $mod`. Блока `bar {}` нет — панель только
waybar (§2.5);
`swayidle` не ставим (idle/автоблокировка не нужны); эффектов и анимаций
у sway нет, у hyprland они выключены на старте (§3.5). Обои: qtile —
`config.py`/`Screen`; sway и hyprland — `wm_set_wallpaper` + общий `swaybg`
в `wm.sh` (один `swaybg` пользователя, лог `/tmp/swaybg.log`, у hyprland
фолбэк `/tmp/swaybg-hyprland.log`); смена — `W-C-b` → `setbg.sh`.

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
Окружение в systemd/D-Bus импортирует общий `autostart.sh` в обеих ветвях
(§2.6): X11 — `DISPLAY`/`XAUTHORITY`/`XDG_CURRENT_DESKTOP`/`XDG_SESSION_TYPE`,
Wayland — `WAYLAND_DISPLAY`/`XDG_CURRENT_DESKTOP`/`XDG_SESSION_TYPE`; это
защищает от stale `DISPLAY`/`WAYLAND_DISPLAY`. sway дополнительно импортирует
`DISPLAY`/`SWAYSOCK`/`WAYLAND_DISPLAY` через
`/etc/sway/config.d/50-systemd-user.conf` (у hyprland и qtile W — только
autostart). Проверить `systemctl --user show-environment`.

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
| `ScrollButtonLock` | sway: `scroll_button_lock enabled`; hyprland: `scroll_button_lock=true` у устройства; в qtile `InputConfig` нет |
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

Hyprland 0.57.2: имя устройства нормализуется — нижний регистр, пробелы/запятые
и переводы строк заменяются на `-`; `hyprctl devices` печатает
`kensington-expert-mouse` (не sway-идентификатор `1149:4128:…`). Блок
`hl.device({ name = "kensington-expert-mouse", ... })` в
`~/.config/hypr/input.lua`: `sensitivity=0.10` (= sway `pointer_accel`),
`scroll_method="on_button_down"`, `scroll_button=273`, `scroll_factor=0.4`.
Глобально `sensitivity=0` (скорость меняется только устройством),
`follow_mouse=1`, `cursor.no_warps=true` — клик по taskbar и фокус с клавиатуры
не двигают курсор. `scroll_button_lock` (bool) поддерживается на уровне
устройства, как и `scroll_factor` — в отличие от Qtile W. `ScrollPixelDistance`
и `ButtonMapping` в Hyprland/libinput не задаются, X11-конфиг
`70-trackball.conf` не трогается. Остальные трекболы — шаблоны в `input.lua`
с нормализованными именами (`kensington-orbit-fusion`, `deft-pro-trackball`,
`huge-trackball`, `logitech-mx-ergo`, `nordic-2.4g-wireless-receiver-mouse`);
точное имя и суффикс дубликата `-1` сверить `hyprctl devices`.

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
Наши session-файлы задают `DesktopNames=<wm>` (`sway`, `hyprland` → `Hyprland`,
`qtile`, ...), откуда берётся `XDG_CURRENT_DESKTOP` (у hyprland живое значение
`XDG_SESSION_DESKTOP=hyprland`, `XDG_CURRENT_DESKTOP=Hyprland`);
autostart.sh (§2.6) импортирует его в systemd/D-Bus в обеих сессиях; у sway
дополнительно `50-systemd-user.conf`. `GDK_BACKEND` не задаётся.
X11-поведение qtile/i3/openbox не изменилось. Незакреплённый regex может
матчить похожие имена DE — не регрессия, помнить (§6).

- **Firefox:** с версии 121 сам выбирает Wayland — `MOZ_ENABLE_WAYLAND` не
  задаётся (`=0` — только чтобы принудительно уйти в XWayland).
- **Qt:** `QT_QPA_PLATFORM=wayland` оставлен — явно гарантирует native
  Wayland для Qt6 (Telegram и др.).
- **Cursor:** `XCURSOR_THEME=Vanilla-DMZ`, `XCURSOR_SIZE=24` — единый указатель
  во всех WM; без этого Hyprland из-за двух `index.theme` может выбрать
  Adwaita вместо Vanilla-DMZ (связь с устройствами — §2.9).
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
- Громкость — `MyVolume` (`bar.py`) event-driven: один постоянный daemon-поток
  `pactl subscribe` выставляет флаг изменения, `update_interval=0.25` — только
  чтение кэша; `volume.sh` вызывается по событию или раз в 2 с (страховка),
  без 10 форков/с. Клики: Button1 — `pactl set-sink-mute 0 toggle`, Button3 —
  `volume.sh change`, Button4/5 — ±2 %. Состояние — на ядре qtile, переживает
  reload.
- Проверка: `qtile check -c <config>`; reload перезагружает подмодули.
  IPC `qtile cmd-obj` — вызовы дорогие, минимизировать их число в скриптах.

### 3.2 i3

- Разбит: `config` (entry: `$mod`, `$alt`, font, `floating_modifier`, include
  `~/.config/scripts/settings.sh` с `$workspace1..10`, остальные include,
  exec), `appearance.conf`, `keys.conf`, `apps.conf` (assign/for_window);
  режимы resize/gaps/мышь — в `keys.conf`.
- `$mod`/`$alt` заданы в entry; `$workspace1..10` — в общем
  `~/.config/scripts/settings.sh` (include в `config`), не дублируются.
- Проверка: `i3 -C -c config`; IPC `i3-msg`.
- `move_window.sh` и `show_binding.sh` — в `~/.config/i3/`. `A-C-Down/Up` (и j/k)
  биндятся на `move_window.sh left|right`: он читает метки столов из
  `~/.config/scripts/settings.sh` (НЕ из `config`), как и i3-ветка `wm.sh`
  (`wm_workspaces`). `show_binding.sh` грепает `config` и `keys.conf`;
  при переименовании файлов обновить.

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

- `config` — точка входа: `$mod`/`$alt`, `font pango:Sans 7`, include
  `~/.config/scripts/settings.sh` с `$workspace1..10`, include'ы
  appearance/apps/keys/input, `xwayland enable`,
  `include /etc/sway/config.d/*`, `exec autostart.sh`, `exec setbg.sh default`;
  блока `bar {}` нет (§2.6);
- `appearance.conf` — цвета §2.4, `default_border pixel 0`,
  `default_floating_border pixel 0`, `gaps inner 3`,
  `hide_edge_borders --i3 none` — i3-совместимо скрывает заголовок
  tabbed/stacked-контейнера с ОДНИМ окном; при 2+ окнах заголовок/табы видны.
  Заголовки/индикаторы: `$gray_alpha=#757575bf` (фокус),
  `$dark_gray_alpha=#222222bf` (нефокус) — 25 % прозрачности; Sway понимает
  `#RRGGBBAA`, i3 — НЕТ (X11 24-bit frame buffer игнорирует alpha), поэтому
  `i3/appearance.conf` оставлен без alpha. Рамка/текст/urgent — без изменений;
  W-w (`split↔tabbed`) и `custom/layout` со статичным глифом остались прежними;
  столы — кастомные `custom/ws-*`, а не нативные `sway/workspaces` (§2.5);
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

### 3.5 hyprland (Wayland)

Живая сессия проведена и принята пользователем; шаг 2 в `wm-ideas.md` закрыт.
Конфиг только на Lua (hyprland.conf не создаём) — точка входа
`~/.config/hypr/hyprland.lua`, модули `require`: `appearance`, `input`,
`workspaces`, `apps`, `keys`; `hl.on("hyprland.start")` вызывает
`~/.config/hypr/autostart.sh` → `scripts/autostart.sh hyprland` и `setbg.sh
default`. Утилита `layout-cycle.sh` (cycle|toggle-pair|icon) меняет раскладку
текущего стола и глиф waybar: `icon` читает active из
`$XDG_RUNTIME_DIR/waybar-wsbar/state.json` (backend `hyprland`, active > 0),
фолбэк — `hyprctl -j activeworkspace` + jq, и не создаёт каталог состояния
(пишут пару только `cycle`/`toggle-pair`); `orientation.sh` удалён.

- `appearance.lua`: iGPU Intel HD 610 (Kaby Lake-U GT1, 4 потока, 7.7 ГБ) —
  blur выключен, анимации выключены, `rounding=5`, `shadow range=8`,
  `render_power=2`, `border_size=1`, цвета #757575/#222222. `general.layout`
  и gaps — только фолбэк (`scrolling`, 3/3), реальные значения — в
  `workspace_rule`. `dwindle.preserve_split=true`,
  `scrolling.fullscreen_on_one_column=true`;
  `group.groupbar.disable_when_only=true`, `gradients=true`,
  фон вкладок `rgba(444444cc)`/`rgba(222222cc)` (20 % прозрачности, 80 %
  непрозрачности); рамки групп `rgba(ffff00ff)` активная, `rgba(ffff0080)`
  неактивная; `ecosystem.no_update_news=true`,
  `misc.force_default_wallpaper=0`, `disable_hyprland_logo=true`. Режим
  `master` не используется/удалён;
- `input.lua`: `kb_layout=us,ru`, `grp:alt_shift_toggle,grp_led:scroll`,
  `numlock_by_default=true`, `resolve_binds_by_sym=false`, `follow_mouse=1`,
  `cursor.no_warps=true`; трекбол — §2.9;
- `workspaces.lua`: 10 не-persistent столов, только существующие видны в
  waybar; метки читаются из общего `~/.config/scripts/settings.sh`
  (как в sway); 1–3 `scrolling`, 4–10 `monocle` (включая 6),
  пара niri-max по умолчанию. `hl.workspace_rule` задаёт layout+gaps и
  `default_name`; `W-w` — цикл текущей пары (max ↔ nonmax), `W-S-w` — смена
  пары (в monocle остаётся monocle, в nonmax сразу меняется scrolling ↔
  dwindle),
  `W-e` — `group.toggle`. Глиф пары: tiling-max `\uf0db`, niri-max `\uf0c9`;
- `apps.lua`: правила `initial_class` (RE2) назначают столы 4/5/7/8/9/10 через
  `workspace = ws .. " silent"` (без перевода фокуса); плавающие правила
  используют `class` (RE2): `initial_class` применяется слишком поздно на
  фокусном monocle-столе, float получал размер Max; авто-группировки нет;
  отдельного urgent-правила нет — urgent определяет `wsbar.py` по новым
  окнам на неактивном столе и событию urgent;
- `keys.lua`: канон §2.1 (X11-only-клавиши не биндятся); `A-Tab` —
  `cycle_next({tiled=true})` (через layoutmsg работает и в monocle),
  `W-Tab` — rofi window chooser; `W-Up/Down` (k/j) — в группе prev/next, в monocle
  цикл окон, иначе направленный фокус. Monocle определяется по
  `hl.get_active_workspace().tiled_layout == "monocle"` (не по `general.layout`,
  который является только фолбэком); `W-Left/Right` (h/l) — обычный
  направленный фокус; `A-C-Left/Right` — `m±1` в пределах монитора,
  `A-C-Down/Up` — `workspaces.sh move-prev|move-next`; перенос окна
  `hl.dsp.window.move` по умолчанию уводит фокус (`follow=true`), как в sway.
  Сабмап resize использует статичные шаги; только сабмап gaps читает
  `hl.get_config("general.gaps_in")` как CssGap-таблицу;
- панель и вотчеры — §2.5, контракт скриптов — §2.3, проверка — §7.2.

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
   `wm_bar_refresh_updates` (+ `wm_show_desktop`, если есть). У hyprland:
   `WM_ORDER`/`WM_BACKENDS` (+ `WM_PROC=[hyprland]=Hyprland`),
   `wm_exit` → `hyprctl dispatch 'hl.dsp.exit()'`,
   `wm_workspace_action` → `hl.dsp.focus`/`hl.dsp.window.move`,
   `wm_set_wallpaper` — общий `swaybg`, `wm_bar_kind=waybar`, точка входа
   `config-hyprland`; `_wm_waybar_launch` поднимает оба вотчера.
4. Панель: формат вывода и обновление — ветка по `wm_bar_kind` в `updates.sh`
   и `vpn_singbox.sh` (waybar), не по WM.
5. `workspaces.sh`, `setbg.sh`, `power.sh` не правятся; `autostart.sh` получает
   общую Wayland-ветку, `session-type.sh` — только комментарий. `utils.sh lock`
   от WM не зависит; `menu.sh`/`calendar.sh` имеют Wayland-toggle и ветку
   y-offset: sway/hyprland → `0px`, qtile/i3/openbox → 25px из темы
   (канон — §2.5).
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
| polybar | waybar (sway, hyprland) / hyprpanel |
| dunst | работает и в Wayland через D-Bus; mako/swaync — опция |
| clipmenu | cliphist + wl-clipboard (`clipboard.sh`) |
| xdotool (мышь) | `hyprctl`/`ydotool` (ограниченно); `W-Home` не переносится |
| xkill (`C-A-Delete`) | `W-S-q` / `kill` в sway; закрытие средствами WM |
| kblock (`W-S-Pause`) | только X11; в Wayland не биндится |
| feh (обои) | swaybg через `setbg.sh` (sway и hyprland, §2.6), hyprpaper, обои qtile |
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
- WM определяется в `scripts/wm.sh`: один `pgrep -l -u "$UID" -x "$pattern"` с
  alternation по `WM_PROC`, выбирается первый по приоритету `WM_ORDER`;
  override — `WM_NAME`. Панель — по `wm_bar_kind`, не по факту процесса панели.
- `session-type.sh` — logind → сокет `wayland-*` → `wm_x11_running`.
- `.profile`: в Wayland `XDG_CURRENT_DESKTOP` не перезаписывать, если задан
  (LightDM/DesktopNames); незакреплённый regex может матчить похожие имена DE —
  не регрессия, помнить (§2.10).
- sway: `app_id` (Wayland) vs `class` (XWayland) — `swaymsg -t get_tree` (§3.4);
  `xprop` у Wayland-окон `app_id` не покажет.
- hyprland: конфиг только Lua — `hyprland.conf` не создавать; `hl.*`-диспетчеры
  не равны старым `hyprctl dispatch workspace/movetoworkspace` (§3.5).
- hyprland: `workspace = "N silent"` — тихое назначение стола без перевода
  фокуса; `special:*` — аналог скретчпада, не обычный стол (§2.5, §3.5).
- hyprland: `resolve_binds_by_sym=false` обязателен для русской раскладки
  (аналог sway `--to-code`); `groupbar.disable_when_only=true` убирает шапку
  у одиночной вкладки (аналог `hide_edge_borders --i3 none`).
- waybar: сигнал 8 — обновления, 9 — taskbar, 10 — глиф/пара hyprland,
  11 — столы; перед waybar запускаются вотчеры, а маркеры `watch.pid` пишутся до
  старта панели, иначе SIGRTMIN убивает её до обработчика (§2.5).
- waybar GTK CSS: `height` невалиден (высота в JSON), корень `window#waybar`,
  селекторы `#custom-*`; цвета дублируются вручную (§2.4, §2.5).
- sway `input`: идентификатор с `_` вместо пробелов — `swaymsg -t get_inputs`
  (§2.9).
- waybar 0.16: в конфиге `disk` — `paths: ["/"]`, формат
  `{used:G}G•{total:G}G` (`path` deprecated по `man waybar-disk`); разделитель
  `•` (U+2022) без пробелов — канон §2.5.
- hwmon-путь температуры (`hwmon1` в конфиге) может смениться — сверить live.
- Канон не дублируется: `--to-code`/`layout toggle` — §2.1, `all-outputs` — §2.5,
  `W-S-Pause`/kblock — §2.1/§5, трекбол/скролл — §2.9.
- rofi в Wayland: toggle и `y-offset` — канон §2.5.
- Шрифты/масштаб — §8.2.
- GUI через `pkexec`/root (`gufw` и др.) в Wayland не открывается: root
  теряет окружение и XWayland-auth; это не баг WM, firewall — через `ufw` CLI.
- Полный список граблей и процесса — §8.

### 6.1 Qtile: Wayland

- Раскладка — `Alt+Shift` через XKB; клик по индикатору работает:
  `keyboard.sh change` читает wanted/other из файла порядка
  `${XDG_RUNTIME_DIR:-/tmp}/qtile-keyboard-layout.order` (0600). Допускаются
  только `us,ru` и `ru,us`; любое другое значение → `us,ru` (как в конфиге).
  Оба ключа `layout="$new_order"` и `options=grp:alt_shift_toggle,grp_led:scroll`
  передаются в ОДНОМ `-k` `qtile cmd-obj -o core -f set_keymap`: повторный `-k`
  перезаписал бы kwargs в Qtile 0.37.1 (при rc != 0 порядок не меняется), затем
  atomic-запись 0600 и LED=0 (группа 0 после set_keymap). Индикатор: LED `input4`
  (1 — вторая раскладка, иначе первая); путь захардкожен — на другой машине
  сверить `/sys/class/leds/`. autostart.sh в Wayland-ветке при `wm=qtile`
  удаляет файл порядка на старте сессии (сброс к `us,ru` из конфига).
  В qtile X11 — `xkb-switch`. Канон waybar-раскладки — §2.5.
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

Список ниже — критерии live-приёмки любой WM. Живые сессии проведены и приняты
пользователем по sway (§7.1) и hyprland (§7.2); фактический статус и
ограничения — там же. Чекбоксы остаются шаблоном для будущих WM, а не
постфактум-отметками.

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

Столы sway тоже переведены на кастомный вид: нативные `sway/workspaces`
заменены на `custom/ws-0..9` (`wsbar.py` + `slot-cat.sh`, сигнал 11). Живая
приёмка: показываются только существующие столы; urgent приходит из JSON
`swaymsg` (`for_window [app_id|class=".*"] urgent enable`) и сбрасывается при
фокусе; клик по активному столу ведёт на предыдущий. Общий вотчер с маркером
`watch.pid` запускается и в sway, и в hyprland (§2.5).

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

### 7.2 hyprland: итоги живой приёмки

Живая сессия проверена, результат принят пользователем; шаг 2 в `wm-ideas.md`
закрыт. Подтверждено фактами: hyprland 0.57.2-5 (Lua-only), сервис портала
`xdg-desktop-portal-hyprland` 1.5.0-3, файл сессии
`Name=Wayland • Hyprland • Waybar` / `start-hyprland` / `DesktopNames=Hyprland`,
бэдж `hyprland_badge-symbolic.svg` (repo `files/badge/`, `packages`). Живой
`.profile`: `XDG_SESSION_DESKTOP=hyprland`, `XDG_CURRENT_DESKTOP=Hyprland`.

- WM/ appearance: iGPU HD 610 — blur и анимации выключены, `rounding=5`,
  `shadow range=8/render_power=2`, `border_size=1` (#757575/#222222),
  `dwindle.preserve_split=true`, `scrolling.fullscreen_on_one_column=true`,
  groupbar `disable_when_only=true`/`gradients=true` с 20 % прозрачности,
  рамки групп #ffff00 (active) / #ffff0080 (inactive),
  `no_update_news=true`, `force_default_wallpaper=0`, логотип выключен;
- ввод: `resolve_binds_by_sym=false`, `numlock_by_default=true`,
  `follow_mouse=1`, `cursor.no_warps=true`, трекбол
  `kensington-expert-mouse` (§2.9) с `sensitivity=0.10`,
  `scroll_method=on_button_down`, `scroll_button=273`, `scroll_factor=0.4`;
- столы: 10 не-persistent, только существующие в waybar; 1–3 scrolling,
  4–10 monocle; `W-w`/`W-S-w` через `layout-cycle.sh cycle|toggle-pair`,
  gaps 1/3/3 как в §2.1.1; приложения назначаются `workspace="N silent"`;
- клавиши: канон §2.1, `A-Tab` через `cycle_next({tiled=true})` (в т.ч.
  monocle), `W-Up/Down` — группа/monocle/фокус, `A-C-Left/Right` — `m±1`,
  `A-C-Down/Up` — `workspaces.sh move-*`, сабмапы resize и gaps (CssGap
  читает только gaps);
- скрипты: `wm.sh` (wm_exit `hl.dsp.exit()`, `hl.dsp.*`, общий swaybg,
  `wm_bar_kind=waybar`, config-hyprland), `keyboard.sh` (`hyprctl devices -j`/
  `switchxkblayout`), `menu.sh`/`calendar.sh` (`y-offset: 0px`); общие
  сервисы/окружение/портал/буфер/PRIMARY/gigaam/скриншоты/lock/gammastep
  работают как в sway (§2.6, §2.8);
- waybar: единый `base.jsonc` + `config-hyprland`, общий `style.css` с
  radius 5 и margin 1; `hyprland/workspaces` заменён на `custom/ws-0..9`
  (`wsbar.py`, сигнал 11, прямой `.socket.sock`, debounce 5 мс, пропуск
  неизменившихся состояний), taskbar — `HyprlandBackend` (`hyprctl -j` +
  socket2, скрытые вкладки видны, special исключён, MRU/overflow как в sway);
  рендер слотов — `slot-cat.sh taskbar|wsbar N`: ~4 мс на вызов (~40 мс на 10)
  против ~104 мс на вызов Python (~1038 мс на 10), замер live.

Ограничения панели — §2.5, незатронутые окружения (qtile X11/Wayland, i3,
openbox, sway) проверены статическим паритетом и живой регрессией без
изменений.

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
  (эталон i3); перенос по всем 10: в i3 — `move_window.sh left|right` (метки из
  settings.sh), в sway/hyprland — `workspaces.sh move-prev|move-next`; не создавать
  новый скрипт и не инлайн `exec swaymsg`.
- Правила `layout tabbed` из i3/apps.conf дают заголовок в tabbed/stacked даже
  с одним окном — `hide_edge_borders --i3 none` (как в i3).
- Sway не поддерживает native Wayland urgency; аналог Qtile `make_urgent` —
  `for_window [app_id=".*"] urgent enable` и то же для `class`.
- Раскладка в sway/hyprland — нативные `sway/language`/`hyprland/language`, а не
  опрос кастомного модуля: урок — событийное обновление от WM вместо polling
  раз в секунду (канон — §2.5).
- Waybar не поддерживает `height` в GTK CSS и `border-right` полной высоты —
  высота в JSON, разделитель/подчёркивание — CSS-градиенты/background-size.
- `all-outputs` у `wlr/taskbar` показывает чужие столы — не использовать;
  tabbed/stacking со скрытыми вкладками закрыт кастомным `taskbar.py` (§2.5).
- rofi в Wayland не закрывается кликом по бару — toggle в `menu.sh` и
  `calendar.sh`.
- Waybar через layer-shell учитывает высоту бара → `y-offset: 0px` в sway и
  hyprland; в qtile/i3/openbox берём 25px из темы (канон — §2.5).
- Шрифты X11/Wayland: `font pango:Sans 7`, waybar 12 px, rofi 11, terminator 10;
  масштаб 1.0 в обеих сессиях, `WINIT_X11_SCALE_FACTOR` не задавать.
- Трекбол: X11 `ScrollPixelDistance 25`, sway и hyprland `scroll_factor 0.4`
  (0.6 быстро), Qtile W 0.37.1 не имеет поля скорости в `InputConfig` —
  патч/upstream. Имя устройства в hyprland нормализовано (`hyprctl devices`),
  sway-идентификатор `VID:PID:Name` туда не подходит (§2.9).
- Hyprland: разрешение биндов по символу ломает русскую раскладку —
  `resolve_binds_by_sym=false`; раскладка/отступы живут в `hl.workspace_rule`
  на каждый стол, а не в `general.*` — фолбэк меняет все столы сразу;
  признак monocle для W-Up/Down берётся из
  `hl.get_active_workspace().tiled_layout`, не из `general.layout`; только
  сабмап gaps читает `general.gaps_in` как CssGap-таблицу, не число.
- Hyprland: на iGPU не включать blur/анимации без замера FPS; лёгкий fade и
  тени — отдельно; `groupbar.disable_when_only=true` повторяет sway-поведение
  с одиночной вкладкой; `workspace="N silent"` не переводит фокус,
  `special:*` — не обычный стол.
- Горячий путь панели: не запускать Python/процессы на каждое обновление —
  `slot-cat.sh` читает готовый JSON: ~4 мс на вызов (~40 мс на 10) против
  ~104 мс на вызов Python-рендера (~1038 мс на 10);
  вотчеры — прямые IPC-сокеты, debounce, пропуск неизменившегося состояния,
  лишние события (`activewindow*`) из подписки удалены (§2.5).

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
