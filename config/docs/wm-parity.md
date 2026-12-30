# WM parity: как настроить новую WM в системе

Рабочая инструкция (плейбук) для агента, который в новой сессии добавляет или
переконфигурирует оконный менеджер. Цель — сохранить привычное поведение,
разбивку конфигов и общий слой скриптов. Это описание текущего состояния и
порядок работы, не исторический отчёт; факты о целевой WM (версия,
документация, поведение) проверять живьём, а не по памяти. Низкоуверенные
утверждения помечать как требующие проверки, а не выдавать за установленные.

## 0. Как пользоваться

Дать агенту файл и имя WM; читать этот документ **и** живые конфиги.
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

- Arch Linux, LightDM; конфиги — в `~/.config` (рабочие файлы).
- `~/tmp/archlinux` — ручной слепок: не менять без отдельной явной команды,
  после работы сообщить список изменённых файлов для переноса.
- Окружения постоянные: предыдущие сессии не удаляются (выбор в LightDM);
  откат — по git-истории слепка.
- Перед следующим шагом — проверить текущее окружение в живой сессии,
  исправить найденное живой проверкой и обновить docs; слепок — только по
  отдельной явной команде (§8.3).
- Версии и наличие пакетов — живые (`pacman -Q`, документация), не по памяти;
  версионные ограничения зафиксированы там, где важны: §2.1, §2.5, §2.9,
  §3.4–§3.6, §6.1.
- Сессии — живые имена: `X11 • I3 • Polybar`, `X11 • Openbox • Polybar`,
  `X11 • Qtile • QtileBar`, `Wayland • Hyprland • Waybar`,
  `Wayland • Sway • Waybar`, `Wayland • Qtile • QtileBar` (скрыта),
  `Wayland • Niri • Waybar` (I3 — заглавными; у Qtile суффикс QtileBar).
  Наши session-файлы — из `files/sessions/` слепка
  `~/tmp/archlinux`, копируются `packages` в `/usr/share/xsessions/` и
  `/usr/share/wayland-sessions/`; в репо только ветка `master`. У niri наш
  `files/sessions/niri.desktop` совпадает по полям с пакетным: `packages`
  копирует его поверх пакетного, обновление пакета вернёт родной файл —
  `packages` перезапишет его снова (`Exec`/`TryExec=niri-session`,
  `DesktopNames=niri`).
  Стандарт полей:
  `Name`, `Comment`, `Exec`, `TryExec`, `Type=Application`, `DesktopNames=<wm>`;
  `qtile-wayland.desktop` в `files/sessions/` остаётся, но `packages` копирует
  его сразу как `/usr/share/wayland-sessions/qtile-wayland.desktop.hide`
  (Qtile Wayland скрыт; видимый старый файл `packages` удаляет).
  `i3-with-shmlog.desktop`, если его поставил пакет, `packages` переименовывает
  в `.hide`. `/usr/share/wayland-sessions/hyprland.desktop`:
  `Exec`/`TryExec=start-hyprland`,
  `DesktopNames=Hyprland`; `hyprland-uwsm.desktop` удаляется в `packages`
  (uwsm не стоит, LightDM-альтернатива не нужна). Бэдж
  `hyprland_badge-symbolic.svg` — в `files/badge/`, ставится `packages`.

### 1.1 Wayland: отличия

Wayland-ветка автозапуска минимальна: gammastep, `nm-applet --indicator`,
`wl-paste --watch cliphist store`, панель — по `wm_bar_kind` (waybar у sway,
hyprland и niri), случайные обои — `config.py` у qtile / `setbg.sh` + общий
`swaybg` у sway, hyprland и niri (§2.6). X11-путь не ломать: новое добавлять
backend-ветками рядом с существующими.
Буферы/выборки и истории X11- и Wayland-сессий раздельны и намеренно не
объединяются: текущие CLIPBOARD/PRIMARY между сессиями не общие; `clip-mirror`
зеркалит только CLIPBOARD→PRIMARY внутри текущей сессии и мостом X11↔Wayland
не является (§5). X11: `clipmenud`, `CM_SELECTIONS=clipboard`, лимит 1000 по
умолчанию, кэш в `$XDG_RUNTIME_DIR`/`$TMPDIR`/`/tmp` (tmpfs, не живёт между
сессиями), `W-c` → `clipmenu`. Wayland: `cliphist`, `max-items 1000` в
`~/.config/cliphist/config`, база `~/.cache/cliphist/db` переживает сессии,
`W-c` → `clipboard.sh` (`cliphist list` → rofi → `wl-copy`).
Контракт скриптов — §2.3, замены X11→Wayland — §5, env — §2.10, тип сессии —
§2.3/§2.8, что не переносится — §6.1.

## 2. Инварианты (обязаны сохраниться)

### 2.0 Кросс-WM безопасность (главный инвариант)

Правка для одного окружения не должна ломать другое: qtile Wayland ↔ qtile X11,
i3, openbox, sway, hyprland, niri — и так же для любой следующей WM.
Многие файлы общие (`scripts/`, `autostart.sh`, systemd-юниты, polybar),
поэтому правило действует в обе стороны.

1. **Ветвление, а не замена.** Новое поведение — внутри `qtile.core.name ==
   "wayland"` / `XDG_SESSION_TYPE` / `session-type.sh`; существующая ветка
   остаётся без изменений.
2. **Общий файл — проверяй всех потребителей**: qtile (оба backend), i3,
   openbox, sway, hyprland, niri, polybar, waybar, systemd. Если файл общий —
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
   backend-бранч, старые не переписываются (пример — niri, §3.6).
   После её появления qtile X11/Wayland, i3, openbox, sway, hyprland и niri
   остаются в матрице приёмки — их поведение проверяется наравне с новой WM.

### 2.1 Клавиши: канонический слой

Полная матрица биндингов по всем шести WM — `wm-keys.md` (колонки X11/Wayland,
пометки отсутствующих биндов). Здесь дубли таблицы нет: ниже — инварианты,
происхождение и WM-отличия, которых в матрице нет. `W` = Super, `A` = Alt.

- **Шаг ресайза — 5** (канон): sway/i3 — физические 5 px (`W-C-*`, режим
  `W-S-space`); hyprland — relative ±5 (`{ repeating = true }` у биндов ресайза);
  qtile — 5 логических px через `common.py grow_*_5` (пересчёт единиц Columns;
  ловушка: `grow_amount=5` давал ~48 px); niri — ±5 нативных единиц
  (`W-C-arrows/hjkl`, без сабмапов, рантайм-gaps нет); openbox — инкрементального
  ресайза нет (только мышь и snap-половинами). Отступы — ±5 в режиме
  `W-C-space`. Матрица — `wm-keys.md`.
- `W-C-f` — fullscreen toggle, `W-S-f` — единый floating toggle (канон,
  §2.1.2); замены и исключения — §3.3, §3.4 и §5.
- **X11-only и `x11_only()`** (канон): в sway X11-only-клавиши не биндятся
  (`W-C-r`, `W-p`, `xkill`, `W-C-m`/`W-S-m`, `W-d`, `W-Home`,
  `kblock`/`W-S-Pause`); у qtile X11-only гейтятся через `x11_only()`, но
  `W-d` не помечен им, хотя dmenu — X11-приложение. Матрица и конкретика —
  `wm-keys.md`; замены и исключения — §3.4 и §5.
- `W-Pause` — единая блокировка экрана (`utils.sh lock`: i3lock в X11, swaylock
  в Wayland); `W-S-Pause` (`kblock.py`) — только X11, в Wayland не биндится.
  `A-S-Tab` убран во всех WM (`A-Shift` занят XKB `grp:alt_shift_toggle`),
  `A-Tab` сохранён; у niri это `cycle-window.sh next` по окнам активного стола,
  не нативный `focus-window-previous`.
- Все `bindsym` sway — с `--to-code` (`~/.config/sway/keys.conf`): бинд по
  keycode работает в русской раскладке, как эталон i3; то же проверять у новой
  WM (в hyprland — `resolve_binds_by_sym=false`, §3.5).
- `W-w` задан явным списком, порядок токенов важен: sway 1.12 —
  `layout toggle split tabbed`, i3 4.25.1 — `layout toggle tabbed split` (в i3
  `split` первым меняет ориентацию, как `W-e`). stacking выведен из цикла в
  обеих WM, доступен командой `layout stacking`. i3: `W-w` и клик `i3_layout`
  в `polybar/base.ini` вызывают `i3-msg layout toggle tabbed split`; иконка
  динамическая (`~/.config/polybar/i3-layout.sh`, interval 1, опрос — у i3
  нет IPC-события раскладки), сигнал 10 не шлётся. Sway: `W-w` и клик —
  `layout.sh click sway` (`swaymsg layout toggle split tabbed`), иконка
  обновляется сигналом 10 сразу.
  Канон адаптера — `waybar/layout.sh icon|click <wm>` (только
  hyprland|sway|niri), WM-логика — в конфиге WM.
- У niri `W-w` — `layout.sh click niri` (переключение niri↔max вотчером),
  `W-S-w` — `layout.sh preset niri`, `W-e` — tabbed-колонка, `W-[`/`W-]` —
  consume/expel (бывшие `W-comma`/`W-period` убраны), `W-Space` — обзор (§3.6).
- `W-r` в qtile не биндится: `wm_bar_restart` — no-op, бар работает внутри
  процесса WM, отдельного процесса для перезапуска нет.
- Меню (`W-grave`, клик по иконке в баре) — `menu.sh` на rofi-dmenu с темой
  `~/.config/rofi/menu.rasi` (канон — §2.5).
- Если в новой WM клавиша невозможна — заменить минимально и **явно
  перечислить** замены в отчёте.

### 2.1.1 Отступы от краёв до окон

Бар занимает верхние 25 px; у sway/hyprland/niri waybar имеет
`margin-top/left/right = 1` (одинаково, как margin 1 у bar в qtile),
скругление `border-radius: 5px`; у i3 polybar — `radius = 5` в
`polybar/base.ini` (такое же скругление бара). Окно начинается ниже бара
и отступает от боковых краёв. Floating-окна можно двигать вплотную к краю —
это норма. Скругление рамок окон — у Hyprland (`decoration.rounding=5`) и Niri
(`geometry-corner-radius 5`); sway и i3 окна прямоугольные.

### 2.1.2 Единый floating toggle и геометрия Terminator

`W-S-f` и клик по виджету `` в баре вызывают
`~/.config/scripts/toggle-floating.py <wm>` для i3/sway/hyprland/niri (аргумент
необязателен — автоопределение WM); в Qtile — нативные функции
`toggle_floating_uniform_now`/`toggle_floating_uniform` в `common.py`
(клавиша `W-S-f` и клик по `TextBox`). Поведение единое:

- тайловое окно → floating: неисключённое получает 75% **полного** монитора
  по центру (на 1920×1080 — 1440×810 при x=240, y=135); уже плавающее →
  tiling: переключение (в Niri — с нормализацией ширины колонки);
- исключения сохраняют естественный размер/позицию: `pinentry*`,
  `gnome-calculator`/`org.gnome.Calculator`, `gnome-screenshot`/
  `org.gnome.Screenshot`, `flameshot`, `ueberzugpp_*`; Terminator — обычное
  окно, не исключение;
- `Ctrl`/`Shift` в `W-S-f` не участвуют: `W-Ctrl-ЛКМ` — отдельная хорда ресайза
  от `evdev-remap` (§2.9).

Детали реализаций: i3/sway — поиск фокусного узла в дереве и
`resize set … px` + `move absolute position`; Sway распознаёт типы
`con`/`floating_con`; Qtile вычитает `2 * border` из внешних 75% при
`set_size_floating` (внешняя рамка остаётся 75%), а позицию считает по внешнему
прямоугольнику; Hyprland — один `hyprctl eval` с Lua-выражением для активного
окна; Niri — фиксированные px + `TOP_RESERVE=26` (бар 25 + margin 1) относительно
рабочей области (`x=240`, `y=109` от рабочей области = 135 от монитора).
Фиксированные px-правила рассчитаны на 1920×1080 (i3 при открытии использует
`75 ppt`, move — px; Sway и Niri — px).

Защита от гонок: `wm_lock` держит эксклюзивный `flock` на
`$XDG_RUNTIME_DIR/toggle-floating-<wm>.lock` (фолбэк `/tmp/toggle-floating-<uid>`,
проверка владельца/прав, `O_NOFOLLOW`, `0600`) на весь цикл чтения состояния и
последующих действий — частые `W-S-f` и клики `` не пересекаются.

В Niri floating→tiling перед toggle ширина плавающего выставляется в целевое
значение (`50%` при режиме niri и ≥2 колонках, иначе `100%`), после toggle
`set-window-width <target>` повторяется уже для тайловой колонки (конвертирует
`Fixed(px)` в `Proportion` → 955 при 1920×1080, без переполнения вывода); при
`50%` при необходимости выравнивается viewport (`focus-column-first` →
`focus-window` фокусного окна). Переход tile→floating проверяет `is_floating`
(до 6×50 мс) перед 1440×810 и `move-floating-window`, чтобы не применить
фиксированные px к тайловой колонке при параллельном переключении.

Terminator плавает по умолчанию во всех тайлинговых WM с той же геометрией
75% по центру:

| WM | Правило |
|---|---|
| i3 | `apps.conf`: `floating enable, resize set 75 ppt 75 ppt, move position 240 px 135 px` |
| Qtile | хук `client_managed` → `float_terminator_uniform` в `common.py` |
| Sway | `apps.conf`: `floating enable, resize set 1440 px 810 px, move absolute position 240 px 135 px` |
| Hyprland | `apps.lua`: `size="monitor_w*0.75 monitor_h*0.75"`, `move="(monitor_w-window_w)/2 (monitor_h-window_h)/2"` |
| Niri | `apps.kdl`: `open-floating true`, `default-column-width { fixed 1440; }`, `default-window-height { fixed 810; }`, `default-floating-position x=240 y=109` (рабочая область, reserve 26) |

| WM | Бар | Отступы и рамки | Геометрия окна |
|---|---|---|---|
| sway (Wayland) | waybar 25 px сверху, margin 1, radius 5 | `gaps inner 3`; outer не задан → 0; `default_border pixel 0` и `default_floating_border pixel 0` | x=3..край−3, y=28 (25+3), низ — 3 px от края |
| hyprland (Wayland) | waybar 25 px сверху, margin 1, radius 5 | `border_size=1` (#757575 / #222222); gaps на стол: monocle `gaps_out=1`, dwindle 3/3, scrolling `gaps_in=3`, `gaps_out={top=3,right=0,bottom=3,left=0}` (внешние 3, между колонками 6) | dwindle/scrolling — внешние 3 px, monocle — 1 px (как Max 1px в qtile) |
| i3 (X11) | polybar 25 px, radius 5 (`polybar/base.ini`) | `gaps inner 3`; в `polybar/base.ini` `[global/wm] margin-top/bottom=3` — на фактическую геометрию не влияет | x=3.., y=28.. |
| niri (Wayland) | waybar 25 px сверху, margin 1, radius 5 | `layout gaps 3` глобально; дефолт 1–4 — `gaps 3`, 5–10 — `gaps 1` (фактические gaps в `workspaces.kdl` — по сохранённым режимам `modes.json`, например ws7 niri `gaps 3`); focus-ring 1px #757575/#222222, border off, rounding 5 | обычная колонка 1/2 экрана, Max — полная ширина с gaps 1 |
| qtile X11/Wayland | бар `size=25`, `margin=(1,1,1,1)` | группы 1–4: `layout.Columns(margin=3, border_width=1)`; группы 5–10: `layout.Max(margin=1)` (border_width не задан) | группы 5–10 объявлены с `layout="max"`; Columns даёт 3 px вокруг окна |
| Openbox | `<margins><top>5</top>` | inner gaps нет; рамка 1 px (тема Arc-Dark-OSX: `border.width: 1`, `keepBorder=yes`) | верхний margin 5 px, рамка 1 px |

Alacritty (`~/.config/alacritty/alacritty.toml`): `[window.padding] x=4 y=3`
глобально для всех WM. При gaps 1 (Max) и gaps 3 (Niri) ширина полного окна
отличается на 1–4 px; padding x=4 удерживает сетку 238 колонок, чтобы `W-w`
с одним окном не слал `SIGWINCH` и не скроллил текст.

### 2.2 Рабочие столы

10 столов с номерами и иконками: `1: … 10: ` (иконка — приватный глиф Nerd Font).
`~/.config/scripts/settings.sh` — include в i3/sway; парсят его `wm.sh`,
`setbg.sh`, `workspaces.lua` (hyprland) и `groups.py` (qtile). У Niri метки
захардкожены в `layout_proto.NAMED_WORKSPACES` (и в `apps.kdl`) и синхронизируются
с `settings.sh` вручную; вотчер генерирует `workspaces.kdl` из этого кортежа.
Меню столов — общий скрипт `scripts/workspaces.sh change|move`; контракт
`wm_workspaces` — `display<TAB>target<TAB>is_current`: display — метка с
иконкой для меню/`-select` во всех WM, target — нативный селектор WM
(qtile/i3/sway/niri — метка, hyprland — числовой id, openbox — индекс wmctrl).
Режимы по умолчанию (где они есть): у Qtile группы 1–4 — Columns, 5–10 —
`max`; у Hyprland 1–4 `scrolling`, 5–10 `monocle` (`is_max = i >= 5`);
у Niri дефолт 1–4 `gaps 3`, 5–10 `gaps 1` (полная ширина без `open-maximized`);
фактический `workspaces.kdl` следует сохранённым режимам `modes.json` и с
слепком не синхронизируется.
У Sway/i3 пер-столовых режимов нет: везде default split, назначенные
приложения получают `for_window layout tabbed` (§3.2, §3.4). У Openbox
4 десктопа без режимов и правил приложений (§3.3). У hyprland столы не
persistent: создаются при использовании; бар показывает только существующие
плюс активный. Метки задаёт `hl.workspace_rule.default_name` из общего файла;
W-1..W-0 остаются числовыми. Пара по умолчанию — niri-max; `W-w`/`W-S-w`
меняют правило текущего стола через `layout-cycle.sh cycle|toggle-pair`.
У Niri столы persistent, по одному объявлению на имя (дубли не mergeятся);
одиннадцатый безымянный #11 обязателен для overview и скрыт в wsbar.

Назначение приложений (во всех WM, кроме Openbox — у него нет правил по
столам): Firefox → 5; pcmanfm + Obsidian → 6 (переехали с 4); VLC → 7;
Transmission → 8; VirtualBox/Boxes/Telegram → 9;
Remmina/xfreerdp/gvnc/Chrome → 10; на 1–4 авто-назначений нет.
У Qtile группа 4 — обычная Columns, группа 6 — `max` плюс совпадения
`[Pp]cmanfm` и Obsidian. У Sway/i3 правила перенесены на `$workspace6`.
У Niri `apps.kdl` — `open-on-workspace` + `open-focused false`: `false`
перекрывает pre-map xdg-activation-токены (Telegram/Chrome/Obsidian) и не
даёт Niri самой фокусировать новое окно; на активном столе новое не-helper
окно (`ueberzugpp_*` исключены) фокусирует вотчер через `FocusWindow`, другой
стол остаётся текущим с urgent от `wsbar.py`; `ueberzugpp_*` не фокусируется
никогда. Без `open-maximized` (полная ширина — от режима Max через вотчер).
Диалог GnuPG pinentry (`app_id`/class `pinentry-gtk`/`Pinentry-gtk`, регекс
`^[Pp]inentry([-].*)?$`) плавает во всех WM: в Qtile явное правило в
`groups.py:108`, в X11 также дефолтные правила dialog/фиксированного размера;
в Niri/Sway/Hyprland/i3 добавлены явные floating-правила. В Niri фиксированный
размер не нужен — диалог естественного размера (~428×129).

### 2.3 Скрипты: контракт

Действия — через готовые скрипты (таблица ниже). Инлайн допустим только для
команд самого WM и запуска приложений. Новые скрипты и WM-ветки — по согласованию.

| Скрипт | Аргументы / поведение |
|---|---|
| `wm.sh` | source-only: реестр WM, детекция, команды WM и панели (§4.3), `wm_bar_restart` (W-r), `wm_workspaces` (контракт §2.2) |
| `bar-restart.sh` | без аргументов: `wm_bar_restart`; W-r в i3/niri/openbox/sway/hyprland (в qtile — no-op, клавиша не биндится) |
| `settings.sh` | общий файл настроек: метки `$workspace1..10`, `WALLPAPER_DIR`, `WALLPAPER_DEFAULT`; include в i3/sway, парсится `wm.sh`/`setbg.sh`/`workspaces.lua`/`groups.py` (не source; метки Niri — в `layout_proto.NAMED_WORKSPACES`) |
| `workspaces.sh` | `change\|move\|move-prev\|move-next`; меню (rofi) или перенос активного окна на соседний из 10 столов с заворотом; данные/действия — через `wm.sh` |
| `menu.sh` | rofi-dmenu, тема `menu.rasi`, 13 строк (10 пунктов + 3 разделителя) |
| `calendar.sh` | rofi-dmenu (`cal`, ◀/▶), тема `cal.rasi`, правый край; X11 и Wayland |
| `screenshot.sh` | `full\|region\|edit`; X11 — `maim`, Wayland — `grim`/`slurp`; правка — `swappy` |
| `volume.sh` | без аргумента — громкость: один `wpctl get-volume @DEFAULT_AUDIO_SINK@` и парсинг в bash, фолбэк `pactl`; `change` — меню (без изменений) |
| `brightness.sh` | без аргумента — вывод; `change` — яркость; `temperature` — redshift / gammastep |
| `power.sh` | меню; `exit\|suspend\|reboot\|poweroff` — действие без меню |
| `password.sh` | меню; `generate` — `openssl` + буфер (`wl-copy` / `xsel`) |
| `vpn-singbox.sh` | без аргумента — статус: один `systemctl is-active sing-box.service`; формат waybar — быстро по `WAYLAND_DISPLAY` + сокету WM (`WM_NAME`: sway→`SWAYSOCK`, hyprland→`HYPRLAND_INSTANCE_SIGNATURE`, niri→`NIRI_SOCKET`), иначе `wm_bar_kind` (qtile/i3/openbox, stray env); `change` — toggle |
| `updates.sh` | формат по `wm_bar_kind`: polybar/waybar — статус / `change` — `terminator -x yay -Su --removemake --cleanafter`; qtile — только `change`, без аргумента — пусто |
| `memory.sh` | `memory.sh [compact]`: один awk по `/proc/meminfo`, как htop (`Meter_humanUnit`: total=MemTotal, used=total−(MemFree+Buffers+Cached+SReclaimable)+Shmem, точность 2/1/0 с округлением-клампом); без аргумента — например `2.09 Gb•7.65 Gb` (polybar `memory_htop`), с `compact` — например `2.09G•7.65G` (waybar `custom/memory` `exec … compact`, interval 2; qtile `MyGenPollText` вызывает `scripts["memory"]` с `compact`, interval 2); `MyMemory`/psutil не используются |
| `shell.sh` | `alacritty\|terminator`: каталог из `/tmp/whereami`, только если такой терминал уже запущен, иначе `$HOME` |
| `mouse-utils.sh` | `left_right\|scroll_button` |
| `utils.sh` | `picom\|lock\|desktop`; lock: обои из кэша, `i3lock` / `swaylock`; desktop — openbox |
| `kblock.py` | блокировка клавиатуры (`XGrabKeyboard`), только X11 |
| `keyboard.sh` | `change` — смена раскладки по клику; индикатор в sway/hyprland/niri — нативные модули (канон — §2.5), в qtile — свой виджет; sway: `swaymsg input type:keyboard xkb_switch_layout next`, hyprland: `hyprctl switchxkblayout <main> next`, niri: `niri msg action switch-layout next` (индикатор — `niri msg --json keyboard-layouts` с фолбэком на LED `input4`), X11: `xkb-switch --next`; qtile Wayland: `qtile cmd-obj -o core -f set_keymap` (оба ключа `layout` и `options` — в одном `-k`: два `-k` перезаписывают kwargs в qtile 0.37.1) + файл порядка `${XDG_RUNTIME_DIR:-/tmp}/qtile-keyboard-layout.order` (0600, только `us,ru`/`ru,us`, иначе `us,ru`) и LED `input4`; `Alt+Shift` — через XKB; Wayland-ветка `autostart.sh` при `wm=qtile` удаляет файл порядка на старте сессии (сброс к `us,ru` из конфига) |
| `clipboard.sh` | только Wayland (sway/hyprland/niri/qtile Wayland, `W-c`): `cliphist list` → rofi → `wl-copy`; в X11 (`i3`/qtile X11/openbox) `W-c` → `clipmenu` напрямую, `clipboard.sh` не используется (выходит rc0) |
| `clip-mirror.sh` | CLIPBOARD → PRIMARY, один юнит на обе сессии: X11 — `clipnotify` + `xclip` (без изменений); Wayland — `wl-paste --watch` → mirror: MIME — первая строка `timeout 1 wl-paste --list-types` (фолбэк `text/plain;charset=utf-8`) в `wl-copy --primary --type`, не `xdg-mime` (тот висит на xprop из-за stale `/tmp/.X11-unix/X0`); stale `WAYLAND_DISPLAY` → самый свежий живой сокет `wayland-*` (проба `timeout 0.3 wl-paste --watch true`, rc=124); env импортирует autostart.sh в обеих ветвях |
| `setbg.sh` | обои: случайные (старт X11/sway/hyprland/niri, `W-C-b`; старт qtile Wayland — `config.py`) или `default` из `settings.sh` (парсер, не source); X11 `feh`, Wayland `wm_set_wallpaper`; кэш |
| `firefox-bookmarks-backup.sh` | rsync закладок Firefox по таймеру; от WM не зависит |
| `session-type.sh` | `x11\|wayland`: `loginctl show-user -p Display` → `show-session <sid> -p Type`, фолбэки `wayland-*`/`wm_x11_running`; для systemd/вне сессии |
| `autostart.sh` | `<wm>`; панель — `wm_bar_start`, `export WM_NAME`; X11/Wayland — см. §2.6; запускает `vnc-session.sh` в каждой сессии |
| `vnc-session.sh` | без аргументов: `session-type.sh` → Wayland `wayvnc 0.0.0.0:5900`, X11 `x11vnc -auth guess -loop -forever -shared -rfbport 5900` (лог в кэше); без пароля, только домашняя LAN; дубли гасит `pgrep` внутри скрипта |
| `xbindkeys.sh` | X11-only, запускается из autostart |
| `cycle-window.sh`, `focus-workspace.sh` | Niri: `A-Tab` (полный цикл по окнам активного стола) и `A-C-Left/Right` (h/l) по активным/непустым именованным столам, пропуск #11; jq и `timeout --kill-after=1 3`, `flock -w 2` на `${XDG_RUNTIME_DIR:-/tmp}/niri-cycle-window.lock`/`niri-focus-workspace.lock` (таймаут → exit 0; без flock — без блокировки); cycle-window: один `windows` (фолбэк `workspaces` только без фокусного окна), helper `ueberzugpp_*` без учёта регистра; focus-workspace: быстрый путь при `active_window_id != null`, `windows` только при пустом результате |
| `overview-zoom.sh`, `overview-zoom.kdl` | Niri: `in\|out\|get`, масштаб обзора ±0.05 в 0.25..0.75, только при открытом обзоре; значение сохраняется в KDL, сигнал 12 waybar; состояние/reload — `nc` → `NIRI_SOCKET`, фолбэк `niri msg`; один awk-проход, `flock -w 2` на `${XDG_RUNTIME_DIR:-/tmp}/niri-overview-zoom.lock` только для `in\|out` (`get` без блокировки); `cp -p` бэкап содержимого/прав, reload success = `nc` `"Ok"` без `"Err"` либо `niri msg action load-config-file` (rc0 без `Err`/`Error:`), при отказе атомарный откат без сигнала 12, stderr + exit 1 |
| `zoom.sh` | Waybar/Niri: печать `NN%` только в обзоре, пусто иначе; только отображение |
| `layout.sh` | Waybar-адаптер: `icon\|click <wm>` плюс `preset niri` (W-S-w); `icon niri` читает `state.json` без `niri msg`/jq; `click niri` — `nc` → `ctl.sock`, сигнал 10 только при ответе `{"Ok"...}`, фолбэк `layout_watch.py toggle` лишь без `nc` |
| `layout_watch.py` (+ `layout_proto.py`, `layout_model.py`, `layout_runtime.py`) | Niri: event-driven вотчер раскладки (event+control сокеты, `ctl.sock` toggle), `state.json`/`modes.json`, перегенерация `workspaces.kdl`; фокус новых не-helper окон (`FocusWindow`, кроме `ueberzugpp_*`), nudge viewport (`FocusColumnFirst` → точный `FocusWindow`, фолбэк `FocusColumnLast`) после Max→niri/`ConfigLoaded`, закрытия тайлового окна и возврата окна с другого стола (50 мс затишья / cap 0.5 с); сопоставление action/reload по токенам, отмена фикса при ошибке, 3 с страховка `ConfigLoaded`; устойчивость к ошибкам IPC/записи; §3.6 |
| `niri_ipc.py`, `hypr_ipc.py`, `sway_ipc.py` | Приватные модули `~/.config/waybar/`: снимки прямо по NIRI_SOCKET / `.socket.sock` / SWAYSOCK i3-ipc; события — `NiriStream`/socket2/`SwayEventStream` (SUBSCRIBE) без дочерних CLI; фолбэки — `niri msg`, `hyprctl -j`, `swaymsg` |
| `slot-cat.sh` | `slot-cat.sh kind N`: ровно 2 аргумента (иначе rc2); читает готовый JSON слотов встроенным `read` без `cat` и без лишних форков (канон hot-path — §2.5, §8.2) |
| `toggle-floating.py` | `[i3\|sway\|hyprland\|niri]` (по умолчанию автоопределение): `W-S-f` и клик `` в баре; `flock` на `$XDG_RUNTIME_DIR`, тайловое окно → 75% полного монитора по центру, плавающее → tiling (в Niri — с нормализацией ширины/viewport), исключения — нативного размера (§2.1.2) |

Рантайм-зависимости (ставятся `packages`): `rofi` (темы `menu.rasi`/`cal.rasi`),
`cal`, `dmenu`, `magick`, `swaylock`/`i3lock`, `feh`, `gammastep`/`redshift`,
`clipnotify`/`xclip`/`clipmenud`, `cliphist`/`wl-copy`/`wl-paste`,
`grim`/`slurp`/`swappy`/`maim`, `pactl`/`brightnessctl`, `xdotool`/`wmctrl`/`jq`,
`openssl`/`pass`/`gpg`/`xsel`, `python`, `wpctl` (pipewire, громкость),
`pactl` (фолбэк), `xdg-terminal-exec` (с `~/.config/xdg-terminals.list` =
`terminator.desktop`); desktop-записи с `Terminal=true` открываются в
terminator (плавающий по умолчанию, 75% монитора по центру — §2.1.2),
переопределение ranger — `alacritty --command ranger` (§2.7).

Тип сессии: в сессионных скриптах — `${XDG_SESSION_TYPE:-x11}`; `session-type.sh`
— для systemd (`ExecCondition`) и того, что переживает смену сессии. WM —
только через `scripts/wm.sh` (`wm_name`; override `WM_NAME` — для тестов).
Панель выбирается по `wm_bar_kind`, а не по факту запущенного процесса панели;
активный WM — первый по приоритету `WM_ORDER` (§4.3).

`move-window.sh` — в `~/.config/i3/`, не в `scripts/` (§3.2).

### 2.4 Палитра

Основной источник цветов — `~/.config/colorschemes/palette.ini`, секция `[colors]`;
цвета берутся только оттуда, кроме явных исключений (полный список — §2.4.1):

`yellow #ffb52a`, `red #bd2c40`, `green #55aa55`, `light_blue #99d3ff`,
`blue #215578`, `gray #757575` (рамки/фокус), `panel_gray #444444` (панель),
`light_gray #f3f4f5` (стек), `dark_gray #222222`, `white #dfdfdf`, `black #000000`.
Например, `#666666` неактивного слота taskbar (§2.5) в палитре нет —
задаётся в `style.css` у `#custom-taskbar-N` (§2.5).

polybar подключает файл через `include-file`, qtile читает `configparser`;
i3 не умеет читать INI — там цвета продублированы вручную с комментарием sync.
Waybar (GTK CSS) тоже не поддерживает `include-file`: цвета дублируются вручную
в `~/.config/waybar/style.css` с комментарием sync, в CSS-синтаксисе (`#rrggbb`);
конфиг/высота/точки входа — канон §2.5.

### 2.4.1 Единый стиль (обязателен)

Все WM и их панели должны выглядеть как одна система: цвета — только из
`palette.ini` (§2.4), кроме явных исключений: `#666666` неактивного слота
taskbar (§2.4/§2.5), `#ffff00`/`#ffff0080` рамок групп hyprland
(`hypr/appearance.lua`, §3.5) и стека в qtile (`qtile/groups.py`, §3.1),
индикатора вкладок niri (`niri/appearance.kdl`, §3.6), `#e5e9f0`/`#2b303b`
подсветки сегодняшнего дня в `~/.config/scripts/calendar.sh`; одинаковые
иконки, акценты и подчёркивания для одинаковых смыслов (меню и индикатор
раскладки клавиатуры — красный `#bd2c40`, глиф раскладки окон — жёлтый
`#ffb52a`, статус — жёлтый `#ffb52a`, разделители/подчёркивания — как в §2.5),
без «своего стиля» в новой WM.
Пример синхронизации: красная иконка клавиатуры `U+F11C` в waybar — нативные
`sway/language`/`hyprland/language`/`niri/language` (CSS-селектор `#language`), в polybar —
`[module/xkeyboard]`, в qtile — `bar.py`; глиф `custom/layout` (waybar) и
polybar `i3_layout`, а также виджет плавающего окна `` — жёлтый `#ffb52a`;
бейдж WM после часов — `#99d3ff`, как часы. Канон индикаторов — §2.5.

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
    `i3.conf` — `menu i3_layout i3_float i3_workspaces i3_mode i3`,
    `openbox.conf` — `menu minimize ewmh` (без изменений);
  - запуск: `polybar/polybar.sh <wm>` через `wm_bar_start` из `wm.sh`;
  - рестарт (W-r): `wm_bar_restart` шлёт `polybar-msg cmd restart` (IPC в
    `base.ini`); если панели нет или IPC недоступен — `polybar.sh <wm>`, plank
    не трогается;
  - `set-configs.sh` подставляет имена интерфейсов в `base.ini`.
- **Модули (смысл сохранять):** слева — `menu.sh` (rofi-dmenu, тема
  `~/.config/rofi/menu.rasi`), раскладка, `` (плавающее окно), столы,
  индикатор режимов i3; центр — `polywins`; справа —
  `xkeyboard`, громкость, яркость, температура, память, диск, VPN, обновления,
  часы, бейдж WM; трей — справа. Имена — в `base.ini`, `modules-left` — в `<wm>.conf`.
- **Клики:** столы — `workspaces.sh change|move`; раскладка — `i3_layout`
  (polybar: `i3-msg layout toggle tabbed split`) и `custom/layout` (waybar:
  `waybar/layout.sh click sway|hyprland|niri`) эмулируют W-w; `i3_float`,
  `custom/float` и `TextBox` `` в Qtile — единый floating toggle (§2.5.1);
  громкость —
  mute/меню/
  шаг (в qtile), в polybar — только меню; часы — `calendar.sh`; память — htop;
  диск — ncdu (qtile). Выбор пункта: меню — двойной клик (дефолт rofi
  `MouseDPrimary`), календарь — одиночный левый.
- **Новая X11 WM:** `<wm>.conf` + ветка в `polybar.sh` + блок в `wm.sh`
  (`wm_bar_kind/start/restart/refresh_updates`, §4.3); `autostart.sh` не ветвится.
  Если у WM свой бар (как у qtile) — решить: свой или polybar, не держать два.
- **Wayland (sway, hyprland, niri): waybar** — `~/.config/waybar/base.jsonc`
  (общие опции и модули), точки входа `config-sway`, `config-hyprland` и
  `config-niri`, общий `style.css` (§2.4). Старого `~/.config/waybar/config`
  нет; все три видят один и тот же бар, отличаются только модули WM.
  - конфиг — JSONC (русские `//`-комментарии), стиль — GTK CSS (`/* */`);
    `"height": 25`, `"spacing": 0`, `"fixed-center": false` — центр taskbar
    в свободном промежутке между левой и правой группами, не по центру экрана;
    если ширина не влезает — эвристика Gtk; `margin-top/left/right: 1` в
    `base.jsonc` — одинаково для sway, hyprland и niri (как margin 1 у qtile bar);
    слоты taskbar — `custom/taskbar-0..9`;
  - порядок: слева `custom/menu` → `custom/layout` → `custom/float` →
    `custom/workspaces` → `sway/mode` (у hyprland — `hyprland/submap`,
    у niri — `custom/zoom`) → `custom/ws-0..9`; центр `custom/taskbar-0..9`;
    справа нативная раскладка
    (`sway/language`/`hyprland/language`/`niri/language`) → `pulseaudio` →
    `backlight` → `temperature` → `custom/memory` → `disk` → `custom/singbox`
    → `custom/updates` → `clock` → `custom/wm` → `tray`; палитра §2.4,
    без анимаций/переходов;
  - раскладка — канон: все три точки входа переопределяют `modules-right` и
    используют нативный модуль (`sway/language`, `hyprland/language`,
    `niri/language`) с одинаковым
    `format: "<span foreground='#bd2c40'></span>  {shortDescription}"`
    (красный `U+F11C` + короткий код), `on-click` —
    `~/.config/scripts/keyboard.sh change`, `tooltip: false`. Модуль
    event-driven, без polling; waybar 0.16 поддерживает `{shortDescription}`
    во всех трёх модулях. Общего `custom/*` для раскладки в `base.jsonc` нет,
    CSS — `#language` (не `#custom-keyboard`, см. также CSS-пункт ниже);
  - нативные `sway/workspaces`, `hyprland/workspaces` и `niri/workspaces`/
    `niri/window` заменены во всех трёх точках входа на `custom/ws-0..9`
    (`wsbar.py` + `slot-cat.sh`, слоты 0..9 → SIGRTMIN+13..+22): единый вид,
    только существующие столы, urgent и клик по активному — на предыдущий;
  - `tooltip: false` у всех модулей, где опция есть; у слотов taskbar и wsbar
    `tooltip: false`, `tooltip-format` не используется;
  - клики: `custom/menu` → `menu.sh`; `custom/layout` (все три точки входа) —
    `~/.config/waybar/layout.sh icon|click sway|hyprland|niri`: Waybar-сторона
    в `waybar/`, WM-логика — в конфиге WM. Sway: split → `\uf0db`,
    tabbed/stacked → `\uf0c9`, клик и W-w — `swaymsg layout toggle split
    tabbed`; Hyprland: `\uf2d0`/`\uf0db`/`\uf0c9`, клик — `layout-cycle.sh
    cycle` (=W-w); Niri — по §3.6. `signal: 10` (SIGRTMIN+10) у всех трёх точек
    входа: `layout-cycle.sh`/helper, `layout.sh click/preset` и `wsbar.py` при
    любом изменённом состоянии/слотах (hyprland/sway/niri, включая смену
    активного стола); taskbar 10 не шлёт; `interval: 3600`, опроса раз в
    секунду нет;
    `custom/float` (в `base.jsonc`: `printf ''`) — в точках входа on-click
    `~/.config/scripts/toggle-floating.py sway|hyprland|niri` (§2.5.1);
    `custom/workspaces` (`printf ''`) — левый `workspaces.sh change`,
    правый `move`; `sway/mode`/`hyprland/submap` — нативные режимы; слоты
    taskbar — левый `taskbar.py click N` (см. ниже), средний/правый — без
    действия; раскладка — канон выше (`keyboard.sh change` по клику);
    `pulseaudio` — левый mute, правый `volume.sh change`, scroll-step 2 (2 %);
    `backlight` — `brightness.sh change`, interval 5;
    `temperature` — hwmon1 (`/sys/devices/platform/coretemp.0/hwmon/hwmon1/temp1_input`),
    critical 80, `format-critical`, interval 2; `custom/memory` —
    `exec = ~/.config/scripts/memory.sh compact`, interval 2, формат с жёлтым
    глифом `` (`#ffb52a`, §2.4) и `{}`, вывод например `2.09G•7.65G`,
    клик `terminator -x htop`;
    `disk` — `paths: ["/"]`, `{used:G}G•{total:G}G` (например `31.3G•48.9G`),
    interval 5, клик `terminator -x ncdu`; разделитель `•` (U+2022) без
    пробелов — во всех панелях и скриптах;
    `custom/singbox`/`custom/updates` — `return-type: json`, `escape: false`,
    классы JSON: singbox `active|inactive`, updates `updates|no-updates`;
    singbox interval 5, updates interval 1800 + `signal: 8`, клик `change`;
     singbox определяет формат waybar быстро по `WAYLAND_DISPLAY` + сокету WM
     (§2.3), при несовпадении — через `wm_bar_kind`;
    `clock` — interval 1, locale `ru_RU.UTF-8`,
    формат с `%S`, клик `calendar.sh`; `custom/wm` — бейдж WM (§2.5.1,
    без действия); `tray` — SNI справа;
  - `all-outputs` не используется: `true` лечит пропажу вкладок (`wlr/taskbar`
    в `tabbed/stacking` показывает только активную — Sway шлёт `output_leave`
    скрытым), но показывает окна других рабочих столов — отклонено; скрытые
    вкладки показывает кастомный taskbar (см. ниже). У hyprland штатный
    `hyprland/workspaces` не видит «тихие» окна на неактивных столах — поэтому
    столы тоже кастомные;
    дополнительное поведение клика по активному столу — переход на предыдущий
    (в i3 такого нет);
  - CSS: точные значения — в `~/.config/waybar/style.css` (канон §2.4):
    корень `window#waybar`, `border-radius: 5px`, шрифт 12 px; `height`
    задаётся в JSONC, не в CSS. Разделитель — градиент
    `linear-gradient(#99d3ff,#99d3ff)` слоем `1px 16px` (`right center`,
    `no-repeat`), не `border`; подчёркивание — второй слой `2px`×85%
    (`center bottom`) цвета модуля, у каждого виджета своя линия с зазорами,
    не `border-bottom`; `#custom-float` и `#custom-workspaces` — жёлтый
    `#ffb52a`, `#custom-wm` вместе с `#clock` — `#99d3ff` (разделитель и
    подчёркивание как у часов). `#custom-ws-N.active` и `#custom-taskbar-N.active` —
    зелёная линия 85 %, у active taskbar цвет `#99d3ff` и прозрачный фон;
    urgent — `#bd2c40`, текст `#f3f4f5`; `#custom-taskbar-N` — `#666666`
    (неактивное окно, исключение §2.4), пустые слоты скрыты, tooltip
    стилизован. Селектор раскладки — `#language` (не `#custom-keyboard`);
    `* { border: none }`, отдельные `border-*: none` не нужны (`tooltip` —
    канон выше);
  - запуск — `wm_bar_start` из `wm.sh` (§2.6): во всех трёх Wayland-ветвях
    перед waybar стартуют `taskbar.py watch` (detached, `setsid nohup`, лог
    `/tmp/waybar-taskbar.log`) и `wsbar.py watch` (лог `/tmp/waybar-wsbar.log`);
    `flock` не допускает дублей, `watch.pid` пишется только после начального
    снимка. Вотчеры стартуют параллельно, `wm_bar_start` ждёт маркеры taskbar
    и wsbar до 5 с (100×0.05) и layout_watch до 1 с, затем поднимает
    waybar с `-c config-sway|config-hyprland|config-niri` (общий `style.css`,
    `-s` не передаётся). `SigCgt`-ожидание (`/proc/<pid>/status`, до ~1 с,
    шаг 0.02, с пропуском исчезнувшего процесса) применяют только вотчеры
    `taskbar.py`/`wsbar.py` перед сигналами своих слотов (+9/+11, +13..+22,
    +23..+30); отправки +10 (`layout.sh`, `layout-cycle.sh`), +8 (обновления)
    и +12 (zoom) отдельно обработчики не ждут (у wsbar +10 идёт в той же
    пачке после ожидания). Так свежий
    waybar не гибнет от сигналов слотов с действием по умолчанию.
    `wm_bar_refresh_updates` шлёт SIGRTMIN+8, при фолбэке перезапускает waybar
    с тем же конфигом WM.
    Рестарт (W-r): `wm_bar_restart` убивает waybar, ждёт до 1 с (20×0.05) и
    зовёт `_wm_waybar_launch`; если панели не было — старт сразу, без дубля,
    лог `/tmp/waybar.log`.

  Кастомный taskbar (sway, hyprland и niri) — детали:

  - причина — см. пункт `all-outputs` выше;
  - файлы: `~/.config/waybar/taskbar.py` (Python 3 stdlib, executable),
    `base.jsonc` + все три точки входа и `style.css`, приватные
    `sway_ipc.py`/`hypr_ipc.py`/`niri_ipc.py`. Три бэкенда: `SwayBackend`
    (снимки `get_workspaces`/`get_tree` прямо по SWAYSOCK i3-ipc, фолбэк —
    `swaymsg`; события — прямой SUBSCRIBE-поток `SwayEventStream`, без
    дочернего `swaymsg`), `HyprlandBackend` (снимки activeworkspace/
    `clients[]`/activewindow из `.socket.sock` socket1 через `hypr_ipc.py`,
    фолбэк — `hyprctl -j`; события — `.socket2.sock`; `clients[]`, `address`,
    `hidden`, `workspace.type/name`) и `NiriBackend` (снимки `Workspaces`/
    `Windows` по `NIRI_SOCKET` через `niri_ipc.py`, фолбэк — `niri msg --json`;
    события — `NiriStream`). Бэкенд выбирается по приоритету: override
    `TASKBAR_BACKEND`/`WSBAR_BACKEND` (явно экспортирует `wm.sh`), затем
    `WM_NAME`, затем socket env (`NIRI_SOCKET`/`HYPRLAND_INSTANCE_SIGNATURE`/
    `SWAYSOCK`); без всех трёх по умолчанию taskbar — sway, wsbar — hyprland.
    Hyprland показывает все вкладки (`hidden` не фильтруется, как в sway),
    исключает `special:*`, фокус — по адресу окна, порядок стабилен по
    адресу; MRU/overflow/CLI/MRU-клик без изменений относительно sway;
  - откат (sway): старые config и style.css → `~/.config/waybar/`, wm.sh →
    `~/.config/scripts/` из git-истории слепка `~/tmp/archlinux` (до коммита
    taskbar) или из своего бэкапа; остановить вотчер по `watch.pid` (SIGTERM),
    удалить `taskbar.py`, reload/restart waybar — вернётся stock
    `wlr/taskbar`;
  - модули: `modules-center` = `custom/taskbar-0..9`; каждый `exec =
    ~/.config/waybar/slot-cat.sh taskbar N` (канон §2.3, без Python и `cat`
    в горячем пути), `on-click = ... taskbar.py click N`; сигналы: слоты 0..7 →
    SIGRTMIN+23..+30, 8 → +9, 9 → +11 (только изменённые); +8 —
    `custom/updates`, +10 — layout, +12 — zoom; `return-type: json`,
    `escape: false`, `hide-empty-text: true`, `tooltip: false`, без `interval`,
    без middle/right click; `render 99`/плохой аргумент → exit 2, без
    traceback;
  - состояние: `$XDG_RUNTIME_DIR/waybar-taskbar/` (0700, файлы 0600, фолбэк
    `$XDG_CACHE_HOME`), atomic write, симлинки отвергаются: `state.json`,
    `slot-0..9.json`, `watch.lock`, `watch.pid`. Вотчер-синглтон через `flock`,
    событийный (`window`/`workspace`/`output`), дебаунс 10 мс; пачка `recv` —
    один снимок/сигнал; старт/EOF — все сигналы слотов, далее только
    изменённые; пара state+слотов без изменений не пишется (MRU — до
    сравнения). Поиск waybar — быстрый `os.listdir('/proc')` + `st_uid`/`comm`;
    SIGTERM/SIGINT — уборка, EOF — очистка слотов и выход, без busy-loop;
  - данные: активный стол из `get_workspaces` (focused), фолбэк —
    сфокусированный лист дерева; DFS `nodes` + `floating_nodes`; все окна
    стола, включая скрытые tabbed/stacking и плавающие текущего стола;
    исключаются `__i3_scratch` и `scratchpad_state != none`; стабильный порядок
    дерева. Имя: `node.name` → `window_properties.title` → app_id/class/
    instance → «окно»; нормализация пробелов, обрезка до 20 кодпоинтов + `…`,
    Pango-escape `& < >`, Unicode/кавычки сохраняются. Глиф — монохромный
    FontAwesome по app_id/class (браузеры, терминалы, файлменеджеры, Obsidian,
    VLC, Telegram, VirtualBox/Boxes, Remmina, калькулятор, скриншот), фолбэк
    `\uf2d2`;
  - фильтр: `taskbar.py` игнорирует вспомогательные окна `ueberzugpp_*` (превью
    ranger) и в дереве sway, и в `clients[]` hyprland — это не пользовательские
    окна; правила и причина — §3.5;
  - слоты: ≤10 — по одному окну в стабильном порядке, активный с классом
    `.active`, пустые скрыты; >10 — слоты 0..8 первые 9 окон, слот 9 `+N`
    (класс `overflow` + `active`, если фокус на скрытом окне). Клик по
    неактивному слоту — фокус его окна, по активному — предыдущее MRU окно
    того же стола (если >1, иначе no-op); по неактивному overflow — новейшее
    скрытое MRU, по активному — предыдущее. MRU — в памяти вотчера по столам.
  - живая приёмка sway — §7.1, hyprland — §7.2, niri — §7.3.

  Кастомные столы (sway, hyprland и niri) — детали:

  - файлы `~/.config/waybar/wsbar.py` (watcher + `render N`/`click N`) и тот же
    `slot-cat.sh wsbar N` в `exec` слотов `custom/ws-0..9`; слоты 0..9 →
    SIGRTMIN+13..+22 (только изменённые; старт/EOF — все), 10 — `custom/layout`
    при любом изменённом состоянии/слотах (hyprland/sway/niri, включая смену
    активного стола; ещё `layout.sh click/preset`); taskbar 10 не
    шлёт; +8 — обновления, +9/+11 — слоты taskbar, +12 — zoom; состояние в
    `$XDG_RUNTIME_DIR/waybar-wsbar/` (atomically, `watch.pid` после снимка);
  - только существующие столы (у hyprland non-persistent), имя печатается
    дословно; активный важнее urgent. Sway urgent — из JSON `get_workspaces`
    (прямо по SWAYSOCK, фолбэк — `swaymsg`; `for_window ... urgent enable`,
    §3.4), сброс при фокусе; у hyprland отдельного urgent-правила нет — новое
    окно на неактивном существующем столе помечает вотчер, сброс при фокусе;
    клик по активному столу — переход на предыдущий;
  - снимки/события — по тем же IPC-бэкендам, что у `taskbar.py` (см. выше;
    канон §2.5), клики/фокус у hyprland — `hyprctl`, `activewindow*` не
    берутся. Одна пачка `recv` → один debounce 5 мс/снимок/сигнал (у hypr wsbar
    сохраняет адреса urgent из пачки), пропуск неизменившихся состояний и
    сигналов; `slot-cat.sh` — ровно 2 аргумента, иначе rc2, читает JSON
    встроенным `read` без `cat` (§2.3), Python в горячем пути не запускается.
    Иконка sway осталась на `swaymsg -t get_tree | jq`: `nc` висит на
    постоянном соединении, импорт Python дорог (§2.5).

   - Niri: тот же контракт `wsbar.py`/`taskbar.py` с бэкендом `NIRI_SOCKET`
     (§3.6); нативные `niri/workspaces` и `niri/window` в waybar 0.16 не
     используются. Слоты, urgent и клики те же; #11 и пустые неактивные столы
     скрыты, активный виден всегда (`snapshot_niri`).

  Ограничения текущей панели (waybar 0.16 + taskbar.py/wsbar.py):

  - фиксированные 10 слотов: при >10 окнах слот 9 — `+N`, скролла нет;
  - иконки — монохромные глифы FontAwesome, не реальные картинки приложений;
  - средний клик (закрытие) и правый (меню) не задействованы;
  - MRU сбрасывается при перезапуске вотчера (справедливо для sway,
    hyprland и niri).
- **Меню/календарь в Wayland** (`menu.sh`, `calendar.sh`): повторный клик по
  виджету закрывает rofi; sway, hyprland и niri → `y-offset: 0px` (Waybar через
  layer-shell уже учитывает высоту бара), qtile/i3/openbox → 25px из темы.
- **Wayland-панель** — waybar (sway, hyprland, niri, выше); под qtile waybar не
  используется: бар встроен в процесс WM (§2.1, §2.5).
- **Трей:** polybar — X11 tray; qtile в Wayland — `StatusNotifier`
  (ядро qtile, extras не нужен), `Systray` только в X11;
  в waybar — модуль `tray` (StatusNotifier).

### 2.5.1 Виджет `` и бейдж WM

**Виджет плавающего окна `` (U+F0C5)** — во всех тайлинговых барах, третий
слева (`menu` → индикатор раскладки → `` → столы); клик повторяет `W-S-f`
(§2.1.2). Жёлтый `#ffb52a` + подчёркивание, как у селектора столов. В Openbox
виджета нет (там все окна плавающие).

- i3 (polybar): `i3_float` (`custom/text`) в `polybar/base.ini`,
  `click-left = ~/.config/scripts/toggle-floating.py i3 &`; рядом `i3_layout`
  — динамический `custom/script` (`~/.config/polybar/i3-layout.sh`, interval 1,
  `` для splith/splitv, `` для tabbed/stacked, как в sway; опрос, т.к.
  у i3 нет IPC-события раскладки), `i3_mode` (`internal/i3`) оставлен
  индикатором режимов i3.
- sway/hyprland/niri (waybar): `custom/float` в `base.jsonc`
  (`exec = printf ''`, `interval: 3600`), `on-click` в `config-sway`/
  `config-hyprland`/`config-niri` вызывает `toggle-floating.py <wm>`;
  CSS `#custom-float` жёлтый с подчёркиванием.
- Qtile: `widget.TextBox` с `` жёлтым между `CurrentLayout` и
  `widget.TextBox` столов, `mouse_callbacks` → `toggle_floating_uniform_now`
  из `common.py`.

**Бейдж WM** — после часов, перед треем, во всех барах, включая Openbox;
пока без действия (клик не привязан). Цвет `#99d3ff` и подчёркивание/разделитель
как у часов (у Qtile подчёркивания нет).

- sway/hyprland/niri (waybar): `custom/wm` с локальными тонированными SVG
  `~/.config/waybar/icons/wm/{sway,hyprland,niri}_badge-symbolic.svg`,
  `icon-size: 13`, `format: "{}"`; CSS `#custom-wm` вместе с `#clock`
  (`#99d3ff`, разделитель и подчёркивание как у часов).
- Qtile: `widget.Image` с `~/.config/qtile/icons/wm/qtile_badge-symbolic.svg`,
  `margin=6` (~13 px), после `Clock` с `widget.Sep` до/после, тонирован
  `#99d3ff`.
- i3/Openbox (polybar): `wm_icon` (`custom/script`, `~/.config/polybar/wm-icon.sh`,
  `interval: 1`) в `modules-right` после `date_click` перед треем, `font-2 =
  Symbols Nerd Font`: глиф i3 `U+F35A` (`nf-linux-i3`), фолбэк для Openbox —
  куб `U+F1B2` FontAwesome (отдельного WM-глифа нет); `#99d3ff` текст и
  подчёркивание как у `date_click`. Polybar не рендерит SVG/PNG в текстовых
  модулях — поэтому глифы; SVG-ассеты лежат локально для своего бара,
  без смешивания.

### 2.6 Автозапуск

`~/.config/scripts/autostart.sh <wm>`: проверка `wm_supported`, `export WM_NAME`,
панель `wm_bar_start`. Общие апплеты — polkit-gnome, `dunst`, `blueman-applet`.
X11-ветка: numlockx, `xset`, `xbindkeys.sh`, picom, `nm-applet`, `wm_bar_start`,
`setbg.sh` (случайные обои на старте), redshift, restart `clipmenud` и `clip-mirror`.
Wayland-ветка: `gammastep`, `wl-paste --watch cliphist store`, restart
`clip-mirror`, stop `clipmenud`, `nm-applet --indicator`, `wm_bar_start`.
В обеих ветвях запускается `vnc-session.sh` (Wayland — `wayvnc`, X11 —
`x11vnc`; тип сессии — `session-type.sh`, без пароля, только домашняя LAN).
`gammastep` — только в Wayland; `pkill -x gammastep` — один раз до ветвления.
Импорт окружения в systemd --user (до рестартов буфера): X11 — `DISPLAY`,
`XAUTHORITY`, `XDG_CURRENT_DESKTOP`, `XDG_SESSION_TYPE`; Wayland —
`WAYLAND_DISPLAY`, `XDG_CURRENT_DESKTOP`, `XDG_SESSION_TYPE` (иначе юниты
наследуют stale `DISPLAY`/`WAYLAND_DISPLAY` прошлой сессии). sway дополнительно
импортирует `DISPLAY`/`SWAYSOCK`/`WAYLAND_DISPLAY` из
`/etc/sway/config.d/50-systemd-user.conf` (у hyprland, niri и qtile W — только
autostart); проверить `systemctl --user show-environment`.
Общие пути (`WALLPAPER_DIR`, `WALLPAPER_DEFAULT`) и метки столов — `scripts/settings.sh`;
WM-локальные `autostart.sh` — тонкие обёртки: sway →
`scripts/autostart.sh sway`, hyprland → `scripts/autostart.sh hyprland`
(вызывается из `hl.on("hyprland.start")` в `hyprland.lua`), niri →
`scripts/autostart.sh niri` (`spawn-sh-at-startup` в `config.kdl`). Общий скрипт
ветвится по типу сессии и по WM там, где поведение WM-специфично:
`autostart.sh` при `wm=qtile` сбрасывает файл порядка раскладки (§2.3),
`menu.sh`/`calendar.sh` в Wayland при `wm=sway|hyprland|niri` ставят
`y-offset: 0px` (§2.5). Новая WM добавляется аргументом; при добавлении
также задать бэкенд/конфиг панели (`wm_bar_kind`, `_wm_waybar_config`, §4.3)
и обновить эти WM-исключения — старые ветки не переписываются.

Вотчеры и выбор бэкенда — канон §2.5; `wm.sh` явно экспортирует
`TASKBAR_BACKEND="$wm"`/`WSBAR_BACKEND="$wm"` (устойчиво к stale env), приоритет
override → `WM_NAME` → socket env зафиксирован там же.

Конфиг sway (`~/.config/sway/config`) — точка входа, полная разбивка — §3.4;
блока `bar {}` нет, панель только waybar (§2.5). `swayidle` не ставим
(idle/автоблокировка не нужны); эффектов и анимаций у sway нет; у hyprland
blur/glow выключены, анимации/fade отключены (§3.5); у niri `animations off`
и `blur off` (§3.6). Обои на старте —
случайные: X11 — `setbg.sh` из autostart.sh; qtile Wayland —
`common.startup_wallpaper()` в `config.py`/`Screen`
(до IPC-сокета, кэш для локера); sway и hyprland — `setbg.sh` в конфиге через
`wm_set_wallpaper` + общий `swaybg` в `wm.sh` (один `swaybg` пользователя, лог
`/tmp/swaybg.log`), фолбэк `setbg.sh`/sway — `WALLPAPER_DEFAULT`; при отказе
`setbg.sh` у hyprland стартует напрямую `swaybg` тоже с `WALLPAPER_DEFAULT` из
`settings.sh` (лог `/tmp/swaybg-hyprland.log`); niri —
`spawn-sh-at-startup ~/.config/scripts/setbg.sh` (тот же общий `swaybg`).
Смена — `W-C-b` → `setbg.sh` без аргумента во всех WM.

### 2.7 Терминалы и приложения

alacritty — основной (`W-Return`), terminator — второй (`W-S-Return`,
в openbox `terminator -m`), `W-C-Return` — ranger. Firefox и htop — на своих
клавишах (таблица 2.1). Alacritty `[window.padding] x=4 y=3` глобально для всех
WM (причина — §2.1.1). `xdg-terminal-exec` + `~/.config/xdg-terminals.list` =
`terminator.desktop`: desktop-записи с `Terminal=true` открываются в
terminator; исключение — `~/.local/share/applications/ranger.desktop`
(`Exec=alacritty --command ranger`). Terminator остаётся плавающим по умолчанию
и открывается 75% полного монитора по центру правилами WM (§2.1.2), без
обёртки и фиксированного `--geometry`.

### 2.8 Сервисы (systemd --user)

`clipmenud` — только X11: `ExecCondition=%h/.config/scripts/session-type.sh x11`;
в sway Wayland юнит не стартует. `clip-mirror` — зеркало CLIPBOARD → PRIMARY
для `Shift+Insert` после копирования из TUI: один юнит на X11 и Wayland, ветку
выбирает скрипт по `session-type.sh`. `autostart.sh` перезапускает его в каждой
сессии (юнит один раз при старте user-manager) и в Wayland останавливает
`clipmenud`. WM в systemd-юнитах не перечисляют: действия — через `wm.sh`
(§4.3). `yay_update`, `firefox-bookmarks-backup`, `gigaam-dictate` — от WM не
зависят. Сессионные скрипты — `${XDG_SESSION_TYPE:-x11}`; `session-type.sh` —
для юнитов (`loginctl show-user -p Display` → `show-session <sid> -p Type`,
фолбэки `wayland-*`/`wm_x11_running`), `clip-mirror` и вне сессии.
Импорт окружения в systemd/D-Bus — канон §2.6 (проверить
`systemctl --user show-environment`).

### 2.9 Устройства ввода: трекбол (обязательно)

Главный принцип — максимально сохранить работоспособность трекбола как в
X11-эталоне `/etc/X11/xorg.conf.d/70-trackball.conf`: кнопки, метод скролла,
ускорение, lock и скорость скролла. По каждому WM фиксировать, что перенесено,
а что невозможно (с проверкой по исходникам). Трекбол — часть рабочего места,
а не опция. `70-trackball.conf` в X11-сессии не трогать.

В X11 один файл на все указатели: `/etc/X11/xorg.conf.d/70-trackball.conf` —
`InputClass` на каждое устройство (`ScrollMethod button`, `ScrollButton`,
`ScrollPixelDistance`, `AccelSpeed`, `ScrollButtonLock`, `ButtonMapping`).
Глобального файла в Wayland нет: правила живут в конфиге композитора и
задаются на идентификатор устройства — qtile `wl_input_rules` в `config.py`,
sway `input <identifier> { … }`, Hyprland `input { device { … } }`, niri
`input { … }` в KDL (только по типу `trackball`, per-device match в 26.04 нет).

Соответствие параметров — один раз в таблице ниже; в конфигах композитора
держать только параметры проекта — по строке на устройство: `scroll_method`,
`scroll_button`, `scroll_button_lock`, `pointer_accel` (в Hyprland —
`sensitivity`, в Niri — `accel-speed`), `scroll_factor` (sway и hyprland; в
Qtile W 0.37.1 поля нет, в Niri — только глобальный `window-rule scroll-factor`).
`ScrollPixelDistance` и `ButtonMapping` в sway/libinput не задаются; рабочий
механизм замены кнопок — демон `evdev-remap` (см. ниже).
`files/hwdb.d/70-mouse-remap.hwdb` и `files/evsieve/evsieve.example` — старые
неиспользуемые заготовки, на этой системе не проверены. Реестр идентификаторов —
в этом разделе, чтобы не искать.

| X11 | Wayland / libinput |
|---|---|
| `ScrollMethod button` | `scroll_method on_button_down` |
| `ScrollButton 3` (Kensington) | `scroll_button 0x111` (BTN_RIGHT) |
| `ScrollButton 9` (Elecom/Orbit) | в шаблонах `input.conf`/qtile принят `279` (`0x117`/BTN_TASK); если кнопка 9 мапится иначе — проверить `0x114` |
| `AccelSpeed 0.10` | `pointer_accel 0.10` (тот же диапазон) |
| `ScrollPixelDistance 25` | в sway/libinput задать нельзя; аналог — `scroll_factor 0.4` (подобрано live; 0.6 ещё быстро); в Qtile Wayland 0.37.1 недоступно |
| `ScrollPixelDistance 30` (Elecom/Orbit) | задать нельзя — скролл будет чуть быстрее |
| `ScrollButtonLock` | sway: `scroll_button_lock enabled`; hyprland: `scroll_button_lock=true` у устройства; в qtile `InputConfig` нет |
| `ButtonMapping` | аналога в libinput нет; рабочий механизм — `evdev-remap` на уровне evdev |

Идентификатор — `vendor:product:name` (qtile `qtile cmd-obj -o core -f
get_inputs`; sway `swaymsg -t get_inputs`; Hyprland `hyprctl devices`).
Реестр: Kensington Expert (1149:4128), Elecom Deft Pro, Elecom Huge,
Kensington Orbit Fusion, Logitech MX Ergo, Nordic 2.4G — правила держать на
каждое, а не на «мышь».

Дельты по WM (общие значения — из таблицы):

- Sway (`~/.config/sway/input.conf`): идентификатор
  `VID:PID:Name_With_Underscores` (пробелы → `_`), сверить `swaymsg -t
  get_inputs`; основной блок — `input "1149:4128:Kensington_Expert_Mouse"`
  (сверено live), у него `ScrollButtonLock` в X11 выключен, поэтому параметр
  не задан. Остальные трекболы — шаблоны с `VID:PID:Name_With_Underscores`:
  восполнить VID:PID и имя, затем раскомментировать; где в X11
  `ScrollButtonLock 1` — sway `scroll_button_lock enabled`. Шаблоны
  используют `279` (`0x117`, BTN_TASK, X11 кнопка 9); при подключении
  проверить `0x114`, если мапится иначе.
- Hyprland: имя нормализуется — нижний регистр, пробелы/запятые и переводы
  строк → `-`; `hyprctl devices` печатает `kensington-expert-mouse`, не
  sway-идентификатор. Блок `hl.device({ name = "...", ... })` в
  `~/.config/hypr/input.lua`; глобально `sensitivity=0` (скорость меняется
  только устройством), `follow_mouse=1`, `cursor.no_warps=true` — клик по
  taskbar и фокус с клавиатуры не двигают курсор. `scroll_button_lock` и
  `scroll_factor` на уровне устройства поддерживаются (в отличие от Qtile W).
  Остальные — шаблоны в `input.lua` с нормализованными именами
  (`kensington-orbit-fusion`, `deft-pro-trackball`, `huge-trackball`,
  `logitech-mx-ergo`, `nordic-2.4g-wireless-receiver-mouse`); точное имя и
  суффикс дубликата `-1` сверить `hyprctl devices`.
- Niri (`~/.config/niri/input.kdl`): `layout "us,ru"` с
  `grp:alt_shift_toggle,grp_led:scroll`, numlock;
  `focus-follows-mouse max-scroll-amount="0%"` — фокус за мышью только на
  полностью видимых окнах, без прокрутки вида; блок задан **типом**
  устройства (`trackball`), не VID:PID — per-device совпадений в 26.04 нет.
  Поля `scroll-factor` в блоке нет: `mouse.scroll_factor` действует только на
  `AxisSource::Wheel`, `touchpad.scroll_factor` — на `Finger`, а нажатие кнопки
  трекбола даёт `AxisSource::Continuous` (коэффициент всегда 1.0), поэтому
  правки 0.2/0.4 здесь не работали. Скорость — глобальным `window-rule {
  scroll-factor 0.4 }` в `appearance.kdl`, он охватывает все источники,
  включая on-button-down (см. также §3.6).
- Qtile Wayland 0.37.1: в `InputConfig` (`libqtile/backend/wayland/inputs.py`,
  проверено по исходникам) нет `scroll_factor`/`ScrollPixelDistance` — скорость
  скролла конфигом не настраивается (`scroll_factor` — множитель Sway, не API
  libinput); известный пробел/кандидат на патч/upstream. В `config.py` у блока
  трекбола стоит комментарий с фактом и ссылкой на X11 (25) / sway (0.4);
  прочие указатели — `type:pointer` с `0x117`.

Демон `evdev-remap` (архитектура B, Python + `python-evdev`) решает задачу на
уровне evdev, не меняя `70-trackball.conf`. Запускается пользовательским
юнитом `evdev-remap.service` (`config/systemd/user/evdev-remap.service`),
launcher — `~/.config/evdev-remap/evdev-remap`, код — `~/.config/evdev-remap/`
(`config/evdev-remap/` в репо). Доступ к `/dev/uinput` и устройствам ввода
даёт системная группа `evdev-remap` (`groupadd -f`, `usermod -aG`) и правило
`files/udev/rules.d/80-evdev-remap.rules` → `/etc/udev/rules.d/`.

Физический Kensington Expert (`047d:1020`) захватывается через `EVIOCGRAB`;
виртуальный uinput-mirror повторяет имя, VID/PID, bustype и version физического
устройства и отличается только `phys=evdev-remap:mirror`. Поэтому существующие
настройки скролла WM и X11 `70-trackball.conf` (`MatchProduct`) продолжают
действовать без изменений. Отдельный указатель `evdev-remap chord helper`
(`phys=evdev-remap:chord`, своя идентичность) излучает только синтетический
`BTN_RIGHT` (273).

Триггер ресайза — `Super+Ctrl+ЛКМ`: физический `BTN_LEFT` подавляется, на
chord helper уходит `BTN_RIGHT`, а настоящие `Super+Ctrl` остаются нажатыми,
поэтому WM видит нативный `Super+ПКМ` (`Ctrl` игнорируется; без `Shift` это
свободный ресайз, не пропорциональный). Комбинации с `Shift` или `Alt`
отклоняются; физическая правая кнопка остаётся кнопкой скролла.

По WM: в Hyprland добавлен бинд `Super+CONTROL+mouse:273` (`keys.lua`), а
параметры устройства применяются к обоим именам `kensington-expert-mouse` и
`kensington-expert-mouse-1` (дубликат от mirror получает суффикс `-1`);
в Qtile — `Drag([mod, "control"], "Button3", ...)` в `keys.py`; в Sway/i3 —
нативный `floating_modifier $mod`; в Niri — нативный `Mod+RMB` (работает с
`Ctrl`); в Openbox хорда ресайза нет, но скролл работает через mirror, а
`70-trackball.conf` не трогается.

При остановке или падении демона захват и виртуальные устройства освобождаются:
физический ввод возвращается композитору. Модульные тесты —
`config/evdev-remap/tests`, запуск
`python3 -m unittest discover -s ~/.config/evdev-remap/tests -v`.

Проверка: скролл назначенной кнопкой, ускорение как в X11, скорость скролла
как в X11 (или зафиксировано ограничение WM), курсор не «улетает».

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
матчить похожие имена DE — не регрессия, помнить.

- **Firefox:** с версии 121 сам выбирает Wayland — `MOZ_ENABLE_WAYLAND` не
  задаётся (`=0` — только чтобы принудительно уйти в XWayland).
- **Qt:** `QT_QPA_PLATFORM=wayland` оставлен — явно гарантирует native
  Wayland для Qt6 (Telegram и др.).
- **Cursor:** `XCURSOR_THEME=Vanilla-DMZ`, `XCURSOR_SIZE=24` — единый указатель
  во всех WM; без этого Hyprland из-за двух `index.theme` может выбрать
  Adwaita вместо Vanilla-DMZ. Локальный оверлей
  `~/.local/share/icons/Vanilla-DMZ/`: 30 alias-симлинков `cursors/*` и
  `index.theme` с `Name=DMZ (White)` **без** `Inherits` — самонаследование
  вызывает рекурсию/segfault `libxcb-cursor` у Qtile X11. Без оверлея
  xcursor-крейт Niri подменял недостающие имена на Adwaita.
- **Electron** (Obsidian): эти переменные не действуют; у него свой
  `ELECTRON_OZONE_PLATFORM_HINT` / `--ozone-platform-hint=auto`.

## 3. Существующие WM: что уникально

### 3.1 qtile (X11 и Wayland)

- Python, блоки: `config.py` (entry, hooks, screens), `common.py` (mod/alt,
  палитра, скрипты), `keys.py`, `groups.py` (группы, ScratchPad, layouts,
  floating), `bar.py` (виджеты и бар).
- Столы — группы `1: …`, ScratchPad вне нумерации; `W-1..0`/`W-S-1..0` и
  `A-C`-навигация — `lazy.group`/`lazy.window` в `keys.py`, IPC `qtile cmd-obj`
  — в `wm.sh` (меню/`workspaces.sh`, §2.3).
- `groups.py`: стек внутри Columns — жёлтые рамки `border_focus_stack=["#ffff00", "#ffff00"]`,
  `border_normal_stack=["#ffff0080", "#ffff0080"]` (исключение палитры, §2.4.1;
  как groupbar hyprland и tab-indicator niri).
- Wayland: правила ввода (раскладка, ускорение, кнопка скролла), обои в
  `Screen`.
- Плавающие окна: `toggle_floating_uniform` в `common.py` (75% полного
  монитора по центру с учётом внешней рамки, исключения — §2.1.2,
  клавиша `W-S-f` и клик ``); хук `client_managed`
  `float_terminator_uniform` задаёт ту же геометрию новым окнам Terminator.
  Виджеты бара — §2.5.1.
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
- `apps.conf`: в списке плавающих (`floating enable`) — Terminator
  (`resize set 75 ppt 75 ppt, move position 240 px 135 px`, §2.1.2),
  Gnome-screenshot, gnome-calculator и pinentry (`^[Pp]inentry([-].*)?$`).
  `W-S-f` и клик `i3_float` → `toggle-floating.py i3`; `i3_layout` —
  динамический скрипт (§2.5.1).
- `$mod`/`$alt` заданы в entry; `$workspace1..10` — в общем
  `~/.config/scripts/settings.sh` (include в `config`), не дублируются.
- Проверка: `i3 -C -c config`; IPC `i3-msg`.
- `move-window.sh` — в `~/.config/i3/`. `A-C-Down/Up` (и j/k) биндятся на
  `move-window.sh left|right`: он читает метки столов из
  `~/.config/scripts/settings.sh` (НЕ из `config`), как и i3-ветка `wm.sh`
  (`wm_workspaces`); при переименовании файла обновить ссылки.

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
- `~/.config/openbox/menu-maker.sh` генерирует `~/.config/openbox/menu.xml`
  (`mmaker` + добавления через `sed`), вызывается вручную; ручные правки
  `menu.xml` перетираются при запуске скрипта.
- Автозапуск: `openbox-autostart` умеет `autostart.sh`; XDG-autostart
  (`/etc/xdg/autostart`) тоже срабатывает, дубли гасятся приложениями.
- Проверка: `xmllint --noout --xinclude rc.xml`; `openbox --reconfigure`.

### 3.4 sway (Wayland)

Sway принят пользователем после живой сессии.
Ограничения — §2.5 (кастомный taskbar вместо `wlr/taskbar`) и §2.9 (скорость
скролла в Qtile W).

Разбивка `~/.config/sway/`:

- `config` — точка входа: `$mod`/`$alt`, `floating_modifier $mod` (мышь+$mod —
  таскать/placing плавающие окна, как в i3), `font pango:Sans 7`, include
  `~/.config/scripts/settings.sh` с `$workspace1..10`, include'ы
  appearance/apps/keys/input, `xwayland enable`,
  `include /etc/sway/config.d/*`, `exec autostart.sh`, `exec setbg.sh` (случайные
  обои на старте); блока `bar {}` нет (§2.6);
- `appearance.conf` — цвета §2.4, `default_border pixel 0`,
  `default_floating_border pixel 0`, `gaps inner 3`,
  `hide_edge_borders --i3 none` — i3-совместимо скрывает заголовок
  tabbed/stacked-контейнера с ОДНИМ окном; при 2+ окнах заголовок/табы видны.
  Заголовки/индикаторы: `$gray_alpha=#757575bf` (фокус),
  `$dark_gray_alpha=#222222bf` (нефокус) — 25 % прозрачности; Sway понимает
  `#RRGGBBAA`, i3 — НЕТ (X11 24-bit frame buffer игнорирует alpha), поэтому
  `i3/appearance.conf` оставлен без alpha. Рамка/текст/urgent — без изменений;
  W-w (`split↔tabbed`) и `custom/layout` (динамический глиф от
  `waybar/layout.sh`) сохранены;
  столы — кастомные `custom/ws-*`, а не нативные `sway/workspaces` (§2.5);
- `apps.conf` — пары assign/for_window `app_id` (native Wayland) + `class`
  (XWayland): pcmanfm, obsidian, firefox, vlc, transmission, VirtualBox,
  Gnome-boxes, Telegram, remmina, chrome, gvncviewer (`app_id="gvncviewer"` +
  `class="Gvncviewer"`) и xfreerdp (только `class`) — оба на стол 10 —
  `layout tabbed` сохранён (вариант B, как в i3), поэтому окна открываются в
  tabbed, но с одним окном без шапки.
  Плавающие: terminator (`app_id` + `class`, `resize set 1440 px 810 px,
  move absolute position 240 px 135 px`, §2.1.2), org.gnome.Calculator
  (`app_id` + `class`), Gnome-screenshot и pinentry (`^[Pp]inentry([-].*)?$`,
  `app_id` + `class`). `W-S-f` и клик `custom/float` →
  `toggle-floating.py sway`. В конце `for_window [app_id=".*"] urgent enable`
  и `[class=".*"] urgent enable` — аналог Qtile W `make_urgent`: новое окно на
  неактивном столе получает urgent, Sway сбрасывает его при фокусе. Работает и
  для native Wayland Transmission, и для XWayland VLC. Sway не поддерживает
  native Wayland urgency (по man), но `for_window` помечает все новые окна;
- `keys.conf` — все `bindsym` с `--to-code`; канон, нативные `prev_on_output`,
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

Живая сессия принята пользователем. Конфиг только на Lua (`hyprland.conf` не
создаём): точка входа `~/.config/hypr/hyprland.lua`, модули `require`:
`appearance`, `input`, `workspaces`, `apps`, `keys`; `hl.on("hyprland.start")`
вызывает `~/.config/hypr/autostart.sh` → `scripts/autostart.sh hyprland` и
`setbg.sh` (случайные обои на старте; фолбэк swaybg с `WALLPAPER_DEFAULT`).
Утилита `layout-cycle.sh` (cycle|toggle-pair) меняет режим текущего стола и
пишет `.pair`/`.layout`; глиф waybar (read-only) отдаёт `waybar/layout.sh icon
hyprland`: быстрый путь читает active из `$XDG_RUNTIME_DIR/waybar-wsbar/
state.json` (backend `hyprland`, active > 0), фолбэк — `hyprctl -j
activeworkspace` + jq, без создания каталога состояния; без `.layout` глиф:
1–4 — non-max по `.pair` (по умолчанию niri `\uf0c9`, при tiling `\uf0db`),
5–10 — monocle `\uf2d0`.

Карта файлов (значения — в самих файлах; здесь только неочевидное):

- `appearance.lua`: blur/glow выключены на iGPU HD 610 без замера FPS;
  `dim_inactive=true`, `dim_strength=0.20` (неактивные окна ~20 % темнее);
  анимации/fade отключены полностью (никаких `fadeIn/fadeOut/fadeSwitch/
  fadeDim`, slide/popin/workspaces/layers/border/glow/loop); `rounding=5`,
  `shadow range=8`, `render_power=2`, `border_size=1`, цвета §2.4;
  `general.layout` и gaps — только фолбэк (`scrolling`, 3/3), реальные
  значения — в `hl.workspace_rule` на каждый стол (глобал меняет все столы
  сразу); `dwindle.preserve_split=true`,
  `scrolling.fullscreen_on_one_column=true`;
  `groupbar.disable_when_only=true` повторяет sway; режим `master` не
  используется.
- `input.lua`: `resolve_binds_by_sym=false` — иначе бинды ломаются в русской
  раскладке (аналог sway `--to-code`); `follow_mouse=1`,
  `cursor.no_warps=true`; трекбол — §2.9.
- `workspaces.lua`: 10 не-persistent столов, только существующие видны в
  waybar; метки читаются из общего `settings.sh`; 1–4 `scrolling`, 5–10
  `monocle`, пара niri-max по умолчанию. `hl.workspace_rule` задаёт
  layout+gaps и `default_name`; `W-w` — цикл текущей пары, `W-S-w` — смена
  пары niri-max↔tiling-max (в monocle остаётся monocle), `W-e` —
  `group.toggle`; состояние — `.pair`/`.layout`. Monocle определяется по
  `hl.get_active_workspace().tiled_layout == "monocle"`, не по
  `general.layout` (фолбэк).
- `apps.lua`: правила `initial_class` (RE2) назначают столы 5/6/7/8/9/10 через
  `workspace = ws .. " silent"` (без перевода фокуса); на столе 4 правил нет;
  плавающие правила используют `class` (RE2), а не `initial_class`: тот
  применяется слишком поздно на фокусном monocle-столе — окно сначала
  получало размер `full`, и float растягивался на весь экран.
  Плавающие (`float()`, class RE2): terminator (`size =
  "monitor_w*0.75 monitor_h*0.75"`, `move =
  "(monitor_w-window_w)/2 (monitor_h-window_h)/2"`, §2.1.2),
  gnome-screenshot, calculator и pinentry (`^[Pp]inentry([-].*)?$`).
  `W-S-f` и клик `custom/float` → `toggle-floating.py hyprland`
  (Lua через `hyprctl eval`).
  Отдельного urgent-правила нет — urgent определяет `wsbar.py` по новым окнам на
  неактивном столе (§2.5); `special:*` — не обычный стол. Превью ranger —
  правило `ueberzugpp-preview` (class `^ueberzugpp_.*$`, float,
  `no_initial_focus/no_focus/no_follow_mouse/no_anim/no_dim`, `border_size=0`,
  `rounding=0`, `no_blur/no_shadow`), позиция — динамический колбэк
  `hl.on("window.open")` → `hl.dsp.window.move({...})` относительно активного
  терминала. Причина: свои `/keyword windowrule ...` и `/dispatch
  movewindowpixel ...` ueberzugpp через старый IPC в Hyprland 0.57 Lua не
  исполняются — иначе tiled/fullscreen и кража фокуса. Перед внешним
  приложением (например VLC) плагин ranger `clear_preview.py` (хук
  `execute.before`) снимает превью и выключает его отрисовку на ~1.5 с, чтобы
  float ueberzugpp не оставался поверх: главный цикл ranger иначе отправил бы
  `add` повторной перерисовкой; восстановление — фоновым таймером, превью
  возвращается при следующей перерисовке. На X11/Qtile безвредно, Sway не
  затронут; фильтр слотов — §2.5.
- `keys.lua`: канон §2.1 (X11-only-клавиши не биндятся); `A-Tab` —
  `cycle_next({tiled=true})`, `W-Tab` — rofi window chooser; `W-Up/Down` (k/j)
  — в группе prev/next, в monocle цикл окон, иначе направленный фокус;
  `W-Left/Right` (h/l) — обычный направленный фокус,
  `movefocus_cycles_groupfirst=false`; `A-C-Left/Right` — `m±1` в пределах
  монитора, `A-C-Down/Up` — `workspaces.sh move-*`; перенос
  `hl.dsp.window.move` уводит фокус (`follow=true`), как в sway. Сабмап resize
  — статичные шаги 5 px (канон §2.1); только сабмап gaps читает
  `hl.get_config("general.gaps_in")` как CssGap-таблицу.
- панель и вотчеры — §2.5, контракт скриптов — §2.3, проверка — §7.2.

### 3.6 niri (Wayland)

Полноценный WM в матрице приёмки: сессия `Wayland • Niri • Waybar`. Конфиг
разбит по блокам, как в sway/hyprland. Версионные ограничения — Niri 26.04.

Точка входа `~/.config/niri/config.kdl` — только `include` на верхнем уровне
(позиционные, все включённые файлы следятся для live-reload),
`prefer-no-csd`, `hotkey-overlay { skip-at-startup; }`, `xwayland-satellite`
(путь `xwayland-satellite`) для X11-приложений (terminator, rofi),
`spawn-sh-at-startup` на `autostart.sh` и `setbg.sh`. Панель стартует из
`autostart.sh` через `wm_bar_start`, не из конфига WM.

Файлы и их роль (значения — в самих файлах):

- `input.kdl` — `us,ru` с `grp:alt_shift_toggle,grp_led:scroll`, numlock,
  `focus-follows-mouse max-scroll-amount="0%"` (только полностью видимые окна),
  трекбол (§2.9).
- `appearance.kdl` — `layout gaps 3`, `center-focused-column "never"`, пресеты
  ширины 1/3, 1/2, 2/3 и `default-column-width 0.5`; focus-ring 1px
  (#757575/#222222/#bd2c40), `border off`, `geometry-corner-radius 5`,
  `window-rule scroll-factor 0.4`, `open-maximized-to-edges false`;
  `animations off`, `blur off`; `overview backdrop-color #1a1d24` и include
  `overview-zoom.kdl`; курсор `Vanilla-DMZ` 24, hot-corners off. Индикатор
  вкладок `tab-indicator`: `position top`, `width 5`, `length
  total-proportion=1.0`, `place-within-column true` (иначе полоса уходит за
  левый край), цвета §2.4.1.
- `workspaces.kdl` — 10 именованных persistent-столов: метки захардкожены в
  `layout_proto.NAMED_WORKSPACES` (синхронизируются с `settings.sh` вручную),
  вотчер генерирует файл из этого кортежа атомарно на первой публикации/
  реконнекте и toggle, только при изменении; дефолт 1–4 `gaps 3`, 5–10
  `gaps 1`, фактические gaps — по сохранённым режимам `modes.json` (например,
  переключённый ws7 niri имеет `gaps 3`). Файл — рантайм-состояние (как
  `overview-zoom.kdl`), с слепком не синхронизируется. По одному объявлению
  на имя: Niri не объединяет multipart-секции из разных include, дубли дают
  неверный layout. Безымянный #11 обязателен для overview и скрыт в wsbar.
- `apps.kdl` — `open-on-workspace` + `open-focused false` по карте §2.2:
  `false` перекрывает pre-map xdg-activation-токены Telegram/Chrome/Obsidian и
  не даёт Niri фокусировать новое окно; на активном столе его фокусирует вотчер
  (§2.2), другой стол остаётся текущим с urgent от `wsbar.py`; `open-focused
  false` также у `ueberzugpp` (никогда не фокусируется); плавающие
  terminator (`open-floating true`, `default-column-width { fixed 1440; }`,
  `default-window-height { fixed 810; }`, `default-floating-position x=240 y=109`,
  75% по центру от рабочей области с reserve 26 — §2.1.2),
  скриншот/калькулятор/pinentry (`^[Pp]inentry([-].*)?$`, `open-floating true`;
  фиксированный размер не нужен — естественные ~428×129,
  проверено live `is_floating=true`); `ueberzugpp` — float, no-focus, radius 0,
  focus-ring off (позиция окна не настраивается). `open-maximized`
  не используется: полная ширина — от режима Max через вотчер, иначе окно
  становится exempt и выпадает из режимов стола.
- `keys.kdl` — только явные бинды, дефолты Niri не наследуются (§2.1,
  `wm-keys.md`).
- `overview-zoom.kdl` + `overview-zoom.sh` — сохранение масштаба обзора;
  значение — рантайм-предпочтение (меняется горячими клавишами), каждый раз
  со слепком не синхронизируется.
- `autostart.sh` — тонкая обёртка `scripts/autostart.sh niri`.

Скрипты Niri: в `~/.config/niri/` — `cycle-window.sh` (`A-Tab`),
`focus-workspace.sh` (`A-C-Left/Right`, h/l), `layout_proto.py`,
`layout_model.py`, `layout_runtime.py`, `layout_watch.py`, `overview-zoom.sh`;
в `~/.config/waybar/` — `zoom.sh`, `layout.sh`. Тестовый файл вотчера
(`test_layout_watch.py`) после приёмки удалён — разовые тесты в дереве конфигов
не держим; исключение — модульные тесты `evdev-remap` в
`config/evdev-remap/tests`.

Клавиши и раскладка: вместо сабмапов — нативные действия. `W-w` =
`layout.sh click niri` (переключение режима niri↔max), `W-S-w` =
`layout.sh preset niri` (`switch-preset-column-width`), `W-e` =
`toggle-column-tabbed-display`, `W-[`/`W-]` = consume/expel (бывшие
`W-comma`/`W-period` убраны). `W-Space` — overview, `W-minus`/`W-equal` — зум
только при открытом обзоре с `repeat=false` (без автоповтора при удержании),
`W-C-arrows/hjkl` — `set-column-width`/
`set-window-height` ±5. `W-S-r` = `spawn-sh "niri msg action
load-config-file"` (прямое действие в keybind невалидно, авто-reload файлов
тоже работает). `A-S-Tab` нет (конфликт XKB), `A-Tab` — `cycle-window.sh next`.
Скретчпада, mousekeys и `W-C-space` (рантайм-gaps) нет.

Вотчер `layout_watch.py watch`: event-driven IPC через два Unix-сокета
(event+control), без polling и subprocess на событие; `ctl.sock` принимает
toggle от `layout.sh click niri`/`W-w`. Действия и `LoadConfigFile`
сопоставляются с ответами по токенам (`inflight`/`drop_ws` в
`layout_runtime.py`), ответ reload связывается с событием `ConfigLoaded`;
чужой/устаревший ответ игнорируется, а неуспешный ответ reload или
`ConfigLoaded { failed: true }` отменяет отложенный viewport-фикс.
Явные режимы `niri`/`max` персистятся в `modes.json` по стабильному ключу
имени/idx; дефолт 1–4 niri, 5–10 max.
`state.json` публикует `ready`, `pid`, `active_ws`, `active_mode`, `modes`,
`overview_open`, `columns`. Правила: в niri первое окно колонки получает долю
1.0 (auto-full), второе делит обе колонки по 0.5, третье и дальше — 0.5; в max
все новые/существующие при toggle получают 1.0. Ручная правка (`W-S-w`,
`W-C-*`, состояние manual) не перезаписывается, включая одиночное и плавающее
окно и закрытие → 1; закрытие возвращает 1.0 только если не manual.
Плавающие окна не участвуют в раскладке; возврат из floating нормализуется
(`_correct_unfloated`: в niri при ≥2 колонках `SetProportion 50` или
восстановление припаркованной ручной ширины, в max — 100, одна колонка —
full/auto_full). Отложенный nudge viewport взводится после float и после
unfloat на активном niri-столе с ≥2 пригодными колонками (не `exempt_full`, не
fullscreen): флаги `float_viewport_ws`/`unfloat_viewport_ws` снимает
`_arm_viewport_reset` (для float — принудительно, даже если ширина уже
совпадает и width-действий нет; для unfloat без width-действия выравнивание
делает `toggle-floating.py`); `_floated` разбирается после `_finish_unfloat`
при обновлении `Outputs`. Nudge ждёт `_ws_settled` (`MOVE_SETTLE`/cap) и
сохраняет фокус на плавающем окне: при floating-фокусе — левое тайловое окно
(или `FocusColumnFirst`, если тайловых нет), затем `FocusWindow` плавающего;
иначе `FocusColumnFirst` → `FocusWindow` фокусного (фолбэк `FocusColumnLast`).
Закрытие активного тайла и unfloat в одном батче дают один nudge; control-ответ
(`set_outputs`) тоже взводит его. `TouchpadToggled` игнорируется,
floating-записи в `WindowLayoutsChanged` пропускаются вместо reject всего
батча. Одна колонка с табами — одна колонка; запасной exempt для
`open-maximized` оставлен нетронутым, хотя правила его не используют. Toggle
через `W-w`/клик записывает state/modes, затем шлёт
действия и сбрасывает manual; overview берётся из `OverviewOpenedOrClosed`,
waybar обновляется сигналом 12 (custom/zoom) после публикации состояния;
`workspaces.kdl` перегенерируется атомарно только на первой публикации (и
реконнекте) и toggle, только при изменении содержимого. `open-focused false`
компенсируется вотчером: новое не-helper окно на активном столе фокусируется
через `FocusWindow` (`ueberzugpp_*` из событий исключаются и не фокусируются
никогда); на другом столе фокус остаётся текущим, urgent ставит `wsbar.py`.
Viewport после Max→niri toggle и `ConfigLoaded` восстанавливается парой
`FocusColumnFirst` → `FocusWindow` на фокусное окно стола при
`viewport_fix_needed` (режим niri, ≥2 пригодных колонок без `exempt_full` и
`_fs_keys`, обзор закрыт; true и при floating-фокусе — Max→niri с плавающим
окном сбрасывает view, и при тайловом фокусе не в левой колонке, когда слева
есть колонка). `_fs_keys` (множество fullscreen-колонок) пересчитывается на
bootstrap и при dirty `set_outputs`. Фикс взводится при toggle, подтверждается
`Ok` reload и ждёт `ConfigLoaded`; 3 с страховка
(`VIEWPORT_FIX_TIMEOUT`) применяет взведённый фикс или снимает
неподтверждённый, ошибка reload/`ConfigLoaded { failed: true }` отменяет его.
Закрытие тайлового окна на активном столе с тем же условием шлёт nudge сразу
после `_drain`; возврат окна с другого стола взводит event-driven таймер: 50 мс
тишины (`MOVE_SETTLE`) со сбросом на значимых событиях окон/столов/раскладки/
фокуса, ожидание `_ws_settled` (нет outbox/очереди/inflight для стола, у
не-`exempt_full` колонок нет pending и `observed≈managed`) и жёсткий предел
0.5 с (`MOVE_MAX_DELAY`) с фолбэк-логом; кандидаты переезда хранятся 1 с
(`MOVE_CANDIDATE_TTL`) между батчами (live ~88 мс после последних действий).
Состояние viewport-фикса живёт только в памяти (сбрасывается новым toggle/
ошибкой reload/реконнектом).

Устойчивость рантайма: таймаут control-заявки по типу — `action`/`focus` 1 с,
`outputs` 2 с, `config` 3 с; транспортная ошибка/таймаут `action` сбрасывает
очередь стола и восстанавливает его pending через `recover_ws` (ручные колонки
сохраняются), `reconcile` после реконнекта сразу дренируется в IPC; реконнект
control сбрасывает retry/backoff, таймер селектора отбрасывает прошедшие
deadline. Ошибки записи `state.json`/`modes.json`/`workspaces.kdl` логируются
без падения демона; `state.json`/`watch.pid` повторяются с backoff 1 с;
неожиданный `OSError` в `CtlServer.accept` ставит слушатель на паузу с backoff
и восстанавливается; без Niri IPC `ctl.sock` работает: toggle отвечает
`watcher not connected`, `ctl.expire` работает и при отключении.
Fullscreen: `_fs_keys` хранит fullscreen-колонки; вход/выход сохраняют
`manual`/`exempt_full`, закрытие соседней колонки оставляет оставшуюся
управляемой full (не manual); `_fullscreen` проверяет все окна колонки
(stacked), а не только первое.

Запуск — `_wm_waybar_launch` (`wm.sh`), `flock` защищает от дублей, лог
`/tmp/niri-layout-watch.log`; `W-r` вотчер не перезапускает. Контракт вотчеров
панели и выбор бэкенда — §2.5.

Waybar — точка входа `config-niri` (include `base.jsonc` абсолютным путём).
Слева `custom/menu` → `custom/layout` → `custom/float` → `custom/workspaces` →
`custom/zoom` → `custom/ws-0..9`; центр — базовые `custom/taskbar-0..9`; справа
`niri/language` + базовые модули + `custom/wm` (§2.5.1). `W-S-f` и клик
`custom/float` → `toggle-floating.py niri` с `TOP_RESERVE=26` (§2.1.2).
`custom/layout`: `layout.sh icon niri`
читает `state.json` вотчера (`ready` и живой `pid`, без `niri msg`/jq):
`\uf0c9` — niri, `\uf2d0` — max; клик — `layout.sh click niri`: `nc -U -N -w 1`
в `ctl.sock` с `{"cmd":"toggle"}`, сигнал 10 только при ответе
`{"Ok"...}`; фолбэк `layout_watch.py toggle` — лишь без `nc`, при
неоднозначном ответе повтора нет. `W-S-w` — `layout.sh preset niri`
(`switch-preset-column-width`). `custom/zoom`: `zoom.sh` — чистый bash,
только отображение; при закрытом обзоре печатает пусто (модуль скрыт без
зазора), при открытом — красное `NN%`: текущий масштаб из
`overview-zoom.kdl` (25…75 % с шагом 5 %), жёсткий парсинг, мусор → 50 %. CSS
`#custom-zoom` как у меню: цвет `#bd2c40`, красное подчёркивание 2px×85 % и
синий разделитель справа, `padding: 0 7px`. Сигнал 12 (custom/zoom) шлют
вотчер при смене `overview_open` и `overview-zoom.sh` только при реальной
записи; сигнал 10 остаётся за `custom/layout` (wsbar.py при любом изменённом
состоянии/слотах, включая смену видимого стола; layout.sh click/preset).
`overview-zoom.sh` читает сырой
`"OverviewState"` и шлёт `{"Action":{"LoadConfigFile":{}}}` через
`nc -U -N -w 1 "$NIRI_SOCKET"` (фолбэк `niri msg`); гейт по `state.json`
отвергнут из-за гонки с устаревшим состоянием; нативного действия zoom в Niri
26.04 нет. Расчёт — один awk-проход; `flock -w 2` только для `in|out` (`get`
без блокировки), перед записью точный бэкап содержимого и прав через `cp -p`,
temp/бэкап убираются `trap`; reload успешен при `nc` `"Ok"` без `"Err"` либо
`niri msg action load-config-file` (rc0 без `Err`/`Error:`), иначе файл/права
атомарно откатываются (или файл удаляется, если его не было), без сигнала 12,
сообщение в stderr и exit 1. Асинхронная ошибка парсинга после принятого
Niri `LoadConfigFile` не откатывается.

Ограничения: нет нативных `niri/layout`/`niri/overview` и `niri/workspaces`/
`niri/window` в waybar 0.16, нет per-device input rules и scroll-factor в
trackball-блоке, нет сабмапов/скретчпада/мыши с клавиатуры; overview —
вертикальный стек полос, не 2D-сетка; blur/анимации выключены.

## 4. Алгоритм для новой WM

### 4.1 Пакеты — до конфигов

Агент выдаёт команды установки и только после подтверждения пишет конфиги.

- проверить уже установленное (`pacman -Q`), не предлагать лишнего;
- имена пакетов уточнять `pacman -Ss`/`pacman -Si`, AUR — отдельно;
  зависимости скриптов — §2.3;
- **AUR согласуются отдельно и сводятся к минимуму**;
- разделить «обязательно» и «опционально», объяснить каждый;
- **агент не устанавливает ничего сам** — канон §0.1: готовые команды
  (`sudo pacman -S ...`) выполняет пользователь, затем проверка версии и
  конфиги.

Минимальный набор по категориям:

- WM/композитор; session-файл — пакетный (§4.3); порталы
  (`xdg-desktop-portal` + backend), polkit-агент, XWayland для X11-приложений
  (у niri — `xwayland-satellite`);
- панель, уведомления, буфер, lock/idle, обои; терминалы: `alacritty`,
  `terminator`, `xdg-terminal-exec` + `~/.config/xdg-terminals.list`
  (`terminator.desktop`; §2.3, §2.7);
- шрифты/иконки (Nerd Font), `qt5/6-wayland`; уже установленное не дублировать.
  Конкретно для niri: пакет `niri` из `extra`, `xwayland-satellite`; наш
  `files/sessions/niri.desktop` копируется поверх пакетного (§1, §4.3).
  `~/.local/share/icons/Vanilla-DMZ/` — локальный, не пакет (§2.10, §6).

### 4.2 Порядок работ

1. Определить backend (X11/Wayland) и таблицу:
   «каноническая фича → возможно / заменяется на X / невозможно».
2. Настроить устройства ввода — трекбол по §2.9 (в Wayland — в конфиге WM,
   X11-эталон не трогать).
3. Разбить конфиг по блокам: entry → appearance → keys → rules/apps →
   **bar** → session/startup. Бар: X11 — `<wm>.conf` к polybar; Wayland —
   waybar с той же палитрой и модулями (канон — §2.5).
4. Переиспользовать скрипты §2.3; новая WM — конфиг `~/.config/<wm>/` + блок
   в `scripts/wm.sh` (§4.3). WM-исключения в общих скриптах есть
   (`autostart.sh` сброс у qtile, y-offset в `menu.sh`/`calendar.sh` у
   sway/hyprland/niri, §2.6) — новую WM добавлять в них аддитивно. Если
   раскладка WM не описывается нативными правилами, добавлять свой вотчер
   (как `layout_watch.py` у niri, §3.6), а не размножать костыли в панели.
5. Прогнать критерии (раздел 7); отчёт: пакеты, изменения, замены,
   что не работает; репо — только по команде.

### 4.3 Добавление WM в скрипты (wm.sh)

1. Конфиг и wrapper `~/.config/<wm>/autostart.sh` →
   `exec ~/.config/scripts/autostart.sh <wm>`. Session-файл — наш в
   `files/sessions/` слепка `~/tmp/archlinux`, копируется `packages` в
   `/usr/share/wayland-sessions/` или `/usr/share/xsessions/`; стандарт полей
   — §1. Пакетный файл перезаписывается нашим (обновление пакета вернёт
   родной — `packages` копирует снова); у niri наш `files/sessions/niri.desktop`
   совпадает по полям с пакетным. Новую WM добавлять
   так же; sudo агент не запускает и системные файлы не пишет (§0.1).
2. Реестр `wm.sh`: `WM_ORDER`, `WM_PROC`, `WM_BACKENDS` (массив нужен
   `wm_x11_running`; отдельной функции-дубля для бэкендов нет). Функции:
   `wm_list`, `wm_supported`, `wm_name` (override `WM_NAME`),
   `wm_x11_running`, `wm_exit`, `wm_workspaces`, `wm_workspace_action`,
   `wm_set_wallpaper`, `wm_show_desktop`, `wm_bar_kind/start/restart/refresh_updates`,
   `_wm_waybar_config` (точка входа waybar по WM: sway → `config-sway`,
   hyprland → `config-hyprland`, niri → `config-niri`).
3. Ветки по WM внутри этих функций: `wm_exit`, `wm_workspaces`,
   `wm_workspace_action`, `wm_set_wallpaper`, `wm_bar_kind`, `wm_bar_start`,
   `wm_bar_restart`, `wm_bar_refresh_updates`, `_wm_waybar_config`
   (+ `wm_show_desktop`, если есть); точные тела — в живом `scripts/wm.sh`.
   Образцы Wayland:
   - hyprland: `WM_PROC=[hyprland]=Hyprland`, exit —
     `hyprctl dispatch 'hl.dsp.exit()'`, workspace action —
     `hl.dsp.focus`/`hl.dsp.window.move`, общий `swaybg`, `config-hyprland`,
     `_wm_waybar_launch` поднимает оба вотчера;
   - niri: exit — `niri msg action quit --skip-confirmation`, `wm_workspaces` —
     10 именованных из `niri msg --json workspaces` (имя дословно),
     `niri msg action focus-workspace|move-window-to-workspace`, общий
     `swaybg`, `config-niri`, `_wm_waybar_launch` поднимает taskbar/wsbar и
     `layout_watch.py` параллельно, ждёт маркеры, затем waybar; бэкенды
     вотчеров — явно `TASKBAR_BACKEND="$wm"`/`WSBAR_BACKEND="$wm"` (§2.5).
   Новая Wayland-WM: своя точка входа в `_wm_waybar_config` (бар)
   и попадание в y-offset-условие `menu.sh`/`calendar.sh` (меню/календарь).
4. Панель: формат вывода и обновление — ветка по `wm_bar_kind` в `updates.sh`
   и `vpn-singbox.sh` (waybar), не по WM; у vpn — быстрый путь по
   `WAYLAND_DISPLAY` + сокету WM (§2.3), иначе `wm_bar_kind`.
5. `workspaces.sh`, `setbg.sh`, `power.sh` не правятся; `autostart.sh` — общая
   Wayland-ветка плюс сброс порядка раскладки при `wm=qtile`, `session-type.sh`
   — только комментарий. `utils.sh lock` от WM не зависит; `menu.sh`/`calendar.sh`
   — Wayland-toggle и y-offset `0px` при `wm=sway|hyprland|niri`, при новой WM —
   расширить список (канон — §2.5, §2.6).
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
| polybar | waybar (sway, hyprland, niri, §2.5) |
| dunst | работает и в Wayland через D-Bus; mako/swaync — опция |
| clipmenu | cliphist + wl-clipboard (`clipboard.sh`) |
| xdotool (мышь) | `hyprctl`/`ydotool` (ограниченно); `W-Home` не переносится |
| xkill (`C-A-Delete`) | `W-S-q` / `kill` в sway; закрытие средствами WM |
| kblock (`W-S-Pause`) | только X11; в Wayland не биндится |
| feh (обои) | swaybg через `setbg.sh` (sway, hyprland, niri, §2.6), hyprpaper, обои qtile |
| xbindkeys | биндинги WM (`keys.conf`) |
| i3lock | swaylock: обои из кэша (PNG/JPEG берёт напрямую) или `-c 000000`; `magick` для jpeg/webp — только в X11-ветке i3lock (§2.3) |
| redshift | gammastep / hyprsunset |
| xinput (мышь) | sway: `input <identifier>` (§2.9); niri: `input { trackball { … } }` (без per-device match); qtile: `wl_input_rules` |

## 6. Подводные камни

- Температура: гаммой владеет один клиент; смена — `gammastep -O <temp>`;
  hwmon-путь (`hwmon1`, §2.5) может смениться — сверить live.
- GUI через `pkexec`/root (`gufw` и др.) в Wayland не открывается: root теряет
  окружение и XWayland-auth; это не баг WM, firewall — через `ufw` CLI.
- Niri (детали — §2.9, §3.6): `workspace "..."` — multipart, дубли не mergeятся
  и первое объявление без layout побеждает; скорость скролла трекбола — только
  глобальный `window-rule scroll-factor 0.4`, не `mouse.scroll_factor` (кнопочный
  скролл — `AxisSource::Continuous`); прямое действие в `binds {}` невалидно
  (`spawn-sh "niri msg action load-config-file"`), `open-maximized` делает окно
  exempt, `tab-indicator` без `place-within-column true` уходит за левый край.
- Курсорный оверлей: `index.theme` с `Inherits` на самого себя вызывает
  рекурсию/segfault `libxcb-cursor` в Qtile X11; оверлей без `Inherits` (§2.10).
- i3 include, openbox XInclude, `--to-code`/`layout toggle`, `all-outputs`,
  `W-S-Pause`/kblock, трекбол, rofi/y-offset, CSS, env, session-файл — канон
  §1, §2.1, §2.5, §2.9, §2.10, §3.2–§3.5, §4.3, `wm-keys.md`;
  шрифты/масштаб — §8.2; процесс — §8.

### 6.1 Qtile: Wayland

- Раскладка — `Alt+Shift` через XKB; клик по индикатору — `keyboard.sh change`
  (канон — §2.3, waybar — §2.5). Уникальное: LED `input4` захардкожен — на другой
  машине сверить `/sys/class/leds/`; сброс файла порядка на старте Wayland-сессии
  — §2.3.
- Календарь — `calendar.sh`: rofi-dmenu (`cal`), одинаково в X11 и Wayland;
  сегодня подсвечен: `cal --color=always` → Pango-span, rofi `-markup-rows`.
  Позицию в Wayland задаёт WM: клиент её не выбирает. В Qtile Wayland 0.37.1
  нельзя скрывать окно через `window.hide()` перед позиционированием — падает;
  позиция — через rofi/layer-shell (§2.5).
- Блокировка — `swaylock -i` (обои), фолбэк `-c 000000` (§3.4).
- Не переносятся: скругления/тени picom, `xkill`, `W-S-Pause` (только X11),
  `xinput` в рантайме, `W-Home` (только qtile X11/i3; в новых WM не делаем),
  мост буфера X11↔Wayland (не `clip-mirror`, §5).

## 7. Критерии приёмки

Список ниже — критерии live-приёмки любой WM; чекбоксы — шаблон для будущих
WM, не постфактум-отметки. Статус: Sway, Hyprland и Niri приняты (§7.1–§7.3);
ограничения — там же.

- [ ] другие сессии и WM не затронуты: qtile X11, qtile Wayland, i3, openbox,
      sway, hyprland, niri (и любая ранее добавленная WM);
- [ ] терминалы: `W-Return`, `W-S-Return`, `W-C-Return`;
- [ ] меню: `W-d` (X11), `W-a`, `W-S-a`, `W-Tab`, `W-grave`;
- [ ] календарь по клику на часы; lock: обои, снятие паролем;
- [ ] столы: `W-1..0`, `W-S-1..0`, `W-x`, `W-S-x`;
- [ ] трекбол: скролл назначенной кнопкой, ускорение как в X11,
      скорость скролла как в X11 (или зафиксировано ограничение §2.9),
      курсор не «улетает»; X11-конфиг `70-trackball.conf` не изменён;
- [ ] окна: фокус/перенос/размер, `W-S-space`, `W-C-space`, `A-Tab`;
      `W-S-f` и клик `` — 75% полного монитора по центру с исключениями
      нативного размера (§2.1.2); бейдж WM после часов (§2.5.1);
- [ ] `Print`/`W-Print`/`W-S-Print`, громкость, яркость, VPN, обновления;
- [ ] reload (`W-S-r`), рестарт панели (`W-r`), выход, меню питания;
       в sway/hyprland/niri нет `W-C-r` restart;
- [ ] бар: модули, палитра, клики (столы/громкость/часы), трей;
- [ ] Wayland: трей через StatusNotifier/tray-модуль, X11-часть не сломана;
- [ ] автозапуск после логина: апплеты по одному, без дублей;
- [ ] session-файл стартует из LightDM; повторный вход работает;
- [ ] в логах нет ошибок include/конфига.

### 7.1 sway: итоги живой приёмки

Живая сессия проверена, результат принят пользователем — статус: принято.
Канон — §2.2, §2.5, §2.6, §2.8, §2.9, §3.4; общий чек-лист — §7; шаги отката
кастомного `taskbar.py` — §2.5. Ограничения (не требуют «доделать ради
паритета»): панель — §2.5, скорость скролла Qtile W 0.37.1 — §2.9.

Уникальные live-проверки sway: `sway -C -c ~/.config/sway/config` rc0,
`swaymsg` отвечает; бар по скриншоту — 25 px, разделители 16 px с отступами,
подчёркивания 85 % с зазорами, центр taskbar в свободном промежутке,
`tooltip:false`, шрифт 12 px, один waybar без CSS-ошибок в `/tmp/waybar.log`,
клики всех модулей, `%S` тикает, трей SNI справа. `taskbar.py`: одиночное окно,
2+ и скрытые вкладки tabbed/stacking видны и кликабельны, клик по неактивному →
фокус, по активному → предыдущее MRU (одиночный — no-op), скретчпад исключён,
плавающие включены, Unicode/`<&>`/длинные имена, 11+ окон → overflow `+2` и его
клик, reload waybar, синглтон вотчера, без ошибок в `/tmp/waybar*.log`.
`custom/ws-0..9` (`wsbar.py` + `slot-cat.sh`, сигналы слотов 13..22): urgent из
JSON `get_workspaces` (SWAYSOCK, фолбэк `swaymsg`) сбрасывается при фокусе,
клик по активному — на предыдущий. LightDM: `XDG_SESSION_TYPE=wayland`,
`XDG_CURRENT_DESKTOP=sway`, `xdg-desktop-portal-wlr`; обои — случайные на старте
(`setbg.sh`) + `W-C-b`, один `swaybg` (`/tmp/swaybg.log`), lock — `swaylock` с
обоями из кэша (фолбэк `-c 000000`), `clip-mirror` активен,
`clipboard.sh`/cliphist работает, `clipmenud` нет, трекбол сверен по
`swaymsg -t get_inputs`, режимы resize/gaps,
scratchpad, XWayland/Qt/Firefox, dunst/polkit, `swayidle`, эффекты и анимации
(не ставятся); остальное — по общему списку §7.

### 7.2 hyprland: итоги живой приёмки

Живая сессия проверена, результат принят пользователем — статус: принято.
Версии, Lua-only конфиг, session-файл/бэдж и env — §1, §2.10; портал — §4.1;
детали конфига — §3.5, канон клавиш — §2.1, скрипты — §2.3, §4.3; панель и
вотчеры — §2.5; сервисы/окружение/буфер — §2.6, §2.8. Ограничения панели —
§2.5; iGPU HD 610: blur/glow выключены, анимации/fade отключены (§3.5).
Остальные WM проверены статическим паритетом и живой регрессией без изменений.

### 7.3 niri: итоги живой приёмки

Живая сессия `Wayland • Niri • Waybar` проверена, результат принят
пользователем — статус: принято. Конфиг и вотчер — §3.6, клавиши — §2.1
и `wm-keys.md`, панель — §2.5, трекбол/скролл — §2.9, env — §2.10.
Живые проверки:
режимы niri/max и правила 1/2/3 окна, ручные правки не перезаписываются,
закрытие окна, плавающие, табы, overview и его зум с сохранением между
входами, сигналы 12 (zoom) и 10 (layout), `wsbar.py`/`taskbar.py` с прямым
бэкендом `NIRI_SOCKET` через `niri_ipc.py` (фолбэк `niri msg`), скрытый
#11, карта приложений §2.2 без `open-maximized`, трекбол и русская раскладка,
XWayland-приложения через `xwayland-satellite`. Остальные WM проверены
статическим паритетом и живой регрессией без изменений.

Обновлённые вотчер/рантайм и скрипты повторно проверены live на тестовом ws4:
niri 1/2/3 окна, закрытие среднего/активного тайла, перенос окна из другого
стола и обратно с половинными ширинами + nudge viewport и точным фокусом,
niri↔max toggle вместе с восстановлением `modes.json`/`workspaces.kdl`,
открытие/закрытие в max, одиночное окно max↔niri, fullscreen
(вход/закрытие соседа/выход без перехода в manual), `cycle-window.sh`; фокус
возвращён на рабочий стол пользователя; 18/18 PASS. Дополнительно —
синтетические проверки устойчивости (реконнект/таймауты/ручные колонки/
fullscreen/ctl).
Плавающий диалог `pinentry-gtk` проверен live в Niri (`is_floating=true`,
~428×129, фокус возвращён на рабочий стол); для Sway/Hyprland/i3 проведена
только валидация синтаксиса (без live-запуска).

Живая проверка (2026-12-30, сессии пользователя): единый floating toggle
`W-S-f` и клик ``, 75% по центру для Terminator и тайловых окон, виджет ``
и бейдж WM в барах; в Niri обнаружены и исправлены сдвиг viewport и
нормализация колонок при переходе тайла во floating и обратно (в т.ч. 3→2 и
4→3 колонки, сохранение фокуса на плавающем окне, §3.6). Дополнительные live-
проверки 2026-12-30: частые повторы `W-S-f` (8×/0.18 с) сохраняют ширины 955
и viewport при 2/3/4 окнах, max↔niri с плавающим фокусом и переходах 3→2/4→3.

## 8. Уроки: добавление WM

Ниже — чек-лист, чтобы не повторить главную ошибку первого захода со sway:
«готово» по статике/фейкам без живой сверки с эталоном i3/qtile. Готовность
определяется живой сессией (§8.1).

### 8.1 Готовность

Новая WM не готова, пока живая сессия не сравнена с эталоном по скриншотам,
замерам и поведению. Проверять реальные приложения (GTK, Qt, XWayland, native
Wayland), русскую и английскую раскладки, клавиши, rofi, обе панели, urgent,
плавающие/tabbed/stacking окна и трекбол. Статический паритет и ревью — не
приёмка; docs обновлять по фактам после live-прогона.

### 8.2 Конкретные грабли

Уникальные правила, которые не дублируются в разделах выше:

- Шрифты/масштаб X11 и Wayland: `font pango:Sans 7`, waybar 12 px, rofi 11,
  terminator 10; масштаб 1.0 в обеих сессиях, `WINIT_X11_SCALE_FACTOR` не
  задавать.
- Горячий путь панели (прямые IPC/сокеты, coalescing `recv`, per-slot запись и
  сигналы, debounce, `/proc`-скан, `slot-cat.sh` без `cat`/Python) — канон §2.5;
  мерить до/после, не меняя поведения.
- Одна матрица клавиш — `wm-keys.md`; здесь только инварианты и отличия
  (§2.1), идеи по WM — `wm-ideas.md`.
- Остальное (keysym/токены `layout toggle`, `--to-code`, `all-outputs`,
  rofi/y-offset, трекбол, `workspace_rule`, `resolve_binds_by_sym`, multipart
  KDL, `open-maximized`, оверлей курсора) — канон §2.1, §2.5, §2.9,
  §3.4–§3.6, §6.

### 8.3 Процесс

- Процесс (один адаптер `wm.sh`, аддитивные правки общих скриптов, независимое
  ревью и живая приёмка) — канон §2.0, §2.3, §4.3, §7, §8.1; X11-ветки и
  `70-trackball.conf` не переписывать (§2.9).
- Аудит/поиск ссылок и дублей — по явному списку файлов/каталогов, не
  рекурсивным `grep -R` по всему `~/.config` (большое дерево и симлинки —
  риск зависания).
- Разовые тесты (вроде файла вотчера Niri) после приёмки удаляем: в дереве
  конфигов их не держим; модульные тесты `evdev-remap` живут в
  `config/evdev-remap/tests`.
- Проверять `check.sh`, `-C`/валидаторы конфигов, скриншоты и замеры;
  слепок `~/tmp/archlinux` — только по отдельной явной команде (§1).

## 9. Шаблон запроса для новой сессии

```text
Прочитай ~/.config/docs/wm-parity.md — инструкция и описание текущих WM,
и ~/.config/docs/wm-keys.md — матрица клавиш.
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
