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

- **Агент не устанавливает пакеты** (`sudo`, `pacman -S/-U`, AUR-хелперы,
  `pip`/`cargo install`) и не запускает `sudo` вообще, даже «посмотреть»:
  выдаёт точные команды, пользователь выполняет их сам и подтверждает, после
  чего агент пишет конфиги (§4.1). Установка/эксперименты вне `/tmp` запрещены;
  система и пакеты меняет только пользователь.
- **Живые окна/seссия не трогать:** агент не манипулирует пользовательскими
  окнами и не меняет живое состояние WM. Проверки — на временном скрытом/
  плавающем столе без пользовательских окон, тестовые окна по одному,
  закрытие **точным PID** (`kill <pid>`, не `pkill`); после восстановить фокус,
  стол и состояние. Слепок `~/tmp/archlinux` не писать без явной команды;
  живую приёмку выполняет пользователь (§7, `wm-cascade-check.md` §0).
  Сначала изолированный прогон (`wm-isolated-test.md` §1–§4); убийство по имени
  (`pkill`/`killall`) запрещено абсолютно, даже для тестовых окон.
- **Проверки:** `~/.config/opencode/scripts/check.sh FILE` на каждый файл из
  cwd проекта (`~/.config/scripts`, `~/.config/niri`, `~/.config/qtile`,
  `~/.config/docs`), не из `$HOME` с абсолютными hidden-`.config`-путями;
  `.md` через `lintlang`, чистить `__pycache__`/`.ruff_cache` (§8.3).
  `luac -p` ловит только синтаксис Lua, не тайминг Hyprland API (§3.5, §7.3).

## 1. Контекст системы

- Arch Linux, LightDM; рабочие конфиги — `~/.config`. `~/tmp/archlinux` —
  ручной слепок (ветка `master`), не менять без отдельной явной команды; после
  работы сообщить список изменённых файлов для переноса. Предыдущие сессии не
  удаляются, откат — по git-истории слепка; перед следующим шагом сверить
  живое окружение и обновить docs (§8.3).
- Датированные версии и ограничения (`pacman -Q`, 2027-01-01; перед правкой
  перепроверить живьём, факты о целевой WM не помнить наизусть):

| Пакет | Версия | Ограничение / канон |
|---|---|---|
| `niri` | 26.12-1 | IPC без `is_fullscreen`; нет per-device input/скролл-фактора в trackball, нативного zoom; multipart `workspace` не mergeится (§2.9, §3.6, §6) |
| `hyprland` | 0.57.2-6 | только Lua; `window.open` = `openLate`, `window.open_early` → SEGV (§2.1.3, §3.5) |
| `sway` / `i3-wm` | 1:1.12-4 / 4.25.1-1 | `--to-code`; Sway понимает `#RRGGBBAA`, i3 — нет (§2.1, §3.2, §3.4) |
| `qtile` | 0.37.1-1 | `InputConfig` Wayland без `scroll_factor`; `window.hide()` перед позицией падает (§2.9, §6.1) |
| `waybar` / `polybar` | 0.16.0-3 / 3.7.2-3 | в 0.16 нет `niri/layout`/`niri/overview`; action-теги polybar перекрывают built-in mute (§2.5) |
| `openbox` / `alacritty` / `terminator` / `rofi` | 3.6.1-14 / 0.17.0-1 / 2.1.6-1 / 2.1.2-1 | только плавающий; padding 4×3; `-m` только в Openbox (§2.1.1, §2.7) |

- Сессии: `X11 • I3 • Polybar`, `X11 • Openbox • Polybar`,
  `X11 • Qtile • QtileBar`, `Wayland • Hyprland • Waybar`,
  `Wayland • Sway • Waybar`, `Wayland • Qtile • QtileBar` (скрыта),
  `Wayland • Niri • Waybar` (I3 заглавными, у Qtile суффикс QtileBar).
  Session-файлы — из `files/sessions/` слепка, `packages` копирует их в
  `/usr/share/{x,wayland}-sessions/`; поля `Name`, `Comment`, `Exec`,
  `TryExec`, `Type=Application`, `DesktopNames=<wm>`. Наш `niri.desktop`
  кастомизирован против пакетного (`Name`, русский `Comment`,
  `TryExec=niri-session`; `Exec`/`DesktopNames` совпадают,
  `pacman -Qkk niri` — изменён, копируется поверх после обновления);
  `qtile-wayland.desktop` ставится `.hide`, `i3-with-shmlog.desktop`
  переименовывается в `.hide`, `hyprland-uwsm.desktop` удаляет `packages`
  (обновление `hyprland` возвращает файл — повторить); пакетный
  `hyprland.desktop` использует `start-hyprland`/`DesktopNames=Hyprland`,
  бэдж `hyprland_badge-symbolic.svg` из `files/badge/`. Новую WM добавлять
  аддитивно; `sudo` агент не запускает (§0.1, §4.3).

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

1. **Ветвление, а не замена:** новое поведение в `qtile.core.name == "wayland"` /
   `XDG_SESSION_TYPE` / `session-type.sh`; существующая ветка не меняется.
2. **Общий файл — проверяй всех потребителей** (qtile оба backend, i3, openbox,
   sway, hyprland, niri, polybar, waybar, systemd); правки только аддитивно.
3. **systemd:** гейт `session-type.sh x11|wayland`; `ExecStart`/смысл юнита для
   других сессий не меняются. Перед правкой общего файла — бэкап/откат.
4. **Проверка до «готово»:** статический паритет незатронутых окружений +
   живой прогон в затронутом; при правке общего файла — его код-путь в
   остальных WM. **Отчёт:** «Влияние: <сессия> — …; незатронутые — …».
5. **Новая WM аддитивно:** свои конфиги/ветки, session-файл пакетный или от
   пользователя (§4.3), новый backend-бранч в общих скриптах (пример — niri,
   §3.6); все существующие WM остаются в матрице приёмки наравне с новой.

### 2.1 Клавиши: канонический слой

Полная матрица биндингов по всем шести WM — `wm-keys.md` (колонки X11/Wayland,
пометки отсутствующих биндов). Здесь дубли таблицы нет: ниже — инварианты,
происхождение и WM-отличия, которых в матрице нет. `W` = Super, `A` = Alt.

- **Шаг ресайза — 5** (канон): sway/i3 — физические 5 px (`W-C-*`, режим
  `W-S-space`); hyprland — relative ±5 (`{ repeating = true }` у биндов ресайза);
  qtile — 5 логических px через `common.py grow_*_5` (пересчёт единиц Columns;
  ловушка: `grow_amount=5` давал ~48 px); niri — ±5 логич. px (нативные единицы,
  `W-C-arrows/hjkl`, без сабмапов, рантайм-gaps нет); openbox — инкрементального
  ресайза нет (только мышь и snap-половинами). Отступы — ±5 в режиме
  `W-C-space`. Матрица — `wm-keys.md`.
- `W-C-o` — fullscreen toggle (перемещено с `W-C-f`), `W-C-f` — каскад всех
  окон (как клик ``), `W-S-f` — единый floating toggle (канон, §2.1.2,
  §2.1.3); замены и исключения — §3.3, §3.4 и §5; матрица — `wm-keys.md`.
- **X11-only и `x11_only()`** (канон): в sway X11-only-клавиши не биндятся
  (`W-C-r`, `W-p`, `xkill`, `W-C-m`/`W-S-m`, `W-d`, `W-Home`,
  `kblock`/`W-S-Pause`); у qtile X11-only гейтятся через `x11_only()`, но
  `W-d` не помечен им, хотя dmenu — X11-приложение. Матрица и конкретика —
  `wm-keys.md`; замены и исключения — §3.4 и §5.
- `W-Pause` — единая блокировка экрана (`utils.sh lock`: i3lock в X11, swaylock
  в Wayland); `W-S-Pause` (`kblock.py`) — только X11, в Wayland не биндится.
  `A-S-Tab` убран во всех WM (`A-Shift` занят XKB `grp:alt_shift_toggle`),
  `A-Tab` сохранён; у niri это `cycle-window.sh next` по окнам активного стола,
  не нативный `focus-window-previous`. В активном каскаде `A-Tab` дополнительно
  поднимает окно наверх (контракт — §2.1.3, `wm-keys.md`,
  `wm-cascade-check.md` §6).
- Все `bindsym` sway — с `--to-code` (`~/.config/sway/keys.conf`): бинд по
  keycode работает в русской раскладке, как эталон i3; то же проверять у новой
  WM (в hyprland — `resolve_binds_by_sym=false`, §3.5).
- `W-w` задан явным списком, порядок токенов важен; stacking выведен из цикла,
  доступен командой `layout stacking` (реализации — §3.2, §3.4, `wm-keys.md`).
  Канон адаптера — `waybar/layout.sh icon|click <wm>` (только
  hyprland|sway|niri), WM-логика — в конфиге WM. У i3/Sway `W-w` и клик иконки
  идут через `wm-floating.sh layout <wm>`: в тайле — прежняя команда, при каскаде —
  переключение сохранённого layout (`split`↔`tabbed`), которое показывается
  иконкой и применяется при возврате окон в тайлинг.
- У niri вместо сабмапов — нативные действия (`layout.sh click/preset`,
  tabbed, consume/expel, обзор; §3.6, `wm-keys.md`).
- `W-r` в qtile не биндится: `wm_bar_restart` — no-op, бар работает внутри
  процесса WM, отдельного процесса для перезапуска нет.
- Меню (`W-grave`, клик по иконке в баре) — `menu.sh` на rofi-dmenu с темой
  `~/.config/rofi/menu.rasi` (канон — §2.5).
- `W-S-/` (Super+Shift+`/`, физический слеш US, мнемоника `W-?`) — шпаргалка
  клавиш (`wm-cheatsheet.sh`, §2.3, §2.5.1) во всех шести WM; работает в любой
  раскладке, т.к. бинды резолвятся по первой/US-раскладке.
- Если в новой WM клавиша невозможна — заменить минимально и **явно
  перечислить** замены в отчёте.

### 2.1.1 Отступы от краёв до окон

Бар занимает верхние 25 px; у sway/hyprland/niri waybar имеет
`margin-top/left/right = 1`, `border-radius: 5px` → резерв сверху **26 px**
(как margin 1 у bar в qtile); у i3 polybar — `radius = 5`,
`[global/wm] margin-top/bottom = 3` (`polybar/base.ini`). Окна начинаются ниже
бара и отступают от боковых краёв; floating-окна можно двигать вплотную к краю.
Скругление рамок — Hyprland `decoration.rounding=5`, Niri
`geometry-corner-radius 5`; sway и i3 прямоугольные.
Alacritty (`~/.config/alacritty/alacritty.toml`): `[window.padding] x=4 y=3`
глобально; при gaps 1 (Max) и 3 (Niri) полная ширина отличается на 1–4 px,
padding x=4 держит сетку 238 колонок, чтобы `W-w` с одним окном не слал
`SIGWINCH` и не скроллил текст.

### 2.1.2 Единый floating toggle и геометрия Terminator

`W-S-f` (= Super+Shift+F) — только активное окно:
`~/.config/scripts/wm-floating.sh toggle-active <wm>` для i3/sway/hyprland/niri
(аргумент необязателен — автоопределение WM); в Qtile — нативные
`toggle_floating_uniform_now`/`toggle_floating_uniform` в `common.py`.
Клик `` и `W-C-f` — каскад/возврат всех обычных окон текущего стола:
`wm-floating.sh toggle-all <wm>` для i3/sway/hyprland/niri и
`toggle_floating_all_now` в `qtile/common.py`; клики в баре не менялись
(§2.5.1), `W-C-o` — fullscreen toggle (§2.1). `Ctrl` не участвует
(в `W-S-f` входит `Shift`): `Super+Ctrl+ЛКМ` — отдельная хорда ресайза
`evdev-remap` (§2.9).

- `W-S-f`: неисключённое тайловое → floating 75% **полного** монитора по
  центру (1920×1080 → 1440×810 при x=240, y=135); плавающее → tiling.
  Исключённые окна в i3/Sway/Hyprland/Qtile получают обычный floating
  toggle/enable без 75%-ресайза; в Niri — ветку нормализации ширины
  `50%`/`100%` (ниже).
- Клик `` / `W-C-f` без активного состояния (§2.1.3): при наличии
  неисключённого тайлового окна (в i3/Sway/Hyprland/Qtile — не fullscreen;
  в Niri IPC 26.12 флага нет) все неисключённые окна стола (тайловые и уже
  плавающие) → floating в центральной диагональной лесенке 75% с записью
  состояния: `dx=round(ow*60/1920)`, `dy=round(oh*60/1920)` (1920×1080 →
  60×34 px), `x0=base_x-((n-1)*dx)//2`, `y0=base_y-((n-1)*dy)//2`; n=1 —
  база как у `W-S-f`, n=2 — сдвиг 60/34, n=3 — среднее окно в базе; активное
  последним (правый нижний), активно и сверху; остальные — по WM id/адресу.
- Клик `` / `W-C-f` при активном состоянии: все живые неисключённые окна
  стола (включая открытые во время каскада) → tiling, состояние очищается при
  успехе/ошибке/откате; без состояния и всех уже плавающих — прежний
  all-floating unfloat. Исключения (`pinentry*`,
  `gnome-calculator`/`org.gnome.Calculator`, `gnome-screenshot`/
  `org.gnome.Screenshot`, `flameshot`, `ueberzugpp_*`) не трогаются;
  fullscreen пропускается в i3/Sway/Hyprland/Qtile. Terminator — обычное окно.
- Layout: i3/Sway перед первым кликом сохраняют ближайший tiling-layout и
  базовый split; возврат — `layout <сохранённый>` (`tabbed`/`stacked`/`splitv`,
  вложенная ориентация родителя не переприменяется); `W-w`/клик иконки во
  время каскада переключают `tabbed`↔базовый split, второй клик раскладывает
  окна; `W-e` нативный. Qtile: layout группы сохраняется без отдельного
  состояния, `W-w`/`next_layout` и Button1/3 `MyLayout` работают, пока все
  окна плавают, следующий `` раскладывает их (Columns может перестроить
  внутреннее расположение; `W-e` без эффекта). Hyprland (tiling layout) и
  Niri (scrolling/max) не меняют режим — только floating; прежние
  геометрия/порядок/активное окно не восстанавливаются.
- Реализации: i3/sway — фокусный узел + `resize set … px`/
  `move absolute position` (Sway различает `con`/`floating_con`); Qtile
  вычитает `2 * border` при `set_size_floating` (внешняя рамка 75%);
  Hyprland — `hyprctl eval` с Lua; Niri — фиксированные px с
  `TOP_RESERVE=26` (`x=240`, `y=109` = 135 от монитора). px-правила на
  1920×1080 (i3 при открытии `75 ppt`, move px; Sway/Niri — px).
- Гонки: `wm_lock` — эксклюзивный `flock`
  `$XDG_RUNTIME_DIR/toggle-floating-<wm>.lock` (фолбэк
  `/tmp/toggle-floating-<uid>`, владелец/права, `O_NOFOLLOW`, `0600`) на весь
  цикл чтения и действий; частые `W-S-f`, `W-w`, клики `` не пересекаются.
  Layout i3/Sway хранится в том же файле (`layout`/`split`, `version`,
  `session`; §2.1.3); `layout`/`split` — только из цепочки предков (лист i3
  несёт `splith`, Sway — `"none"`), excluded/fullscreen не влияют.
- Niri: floating→tiling перед toggle ставит `50%` (niri, ≥2 колонках) или
  `100%`, после toggle повторяет `set-window-width` (`Fixed(px)` →
  `Proportion` → 955 при 1920×1080), при `50%` при необходимости выравнивает
  viewport; tile→floating проверяет `is_floating` (до 6×50 мс) перед
  1440×810 и `move-floating-window`. IPC 26.12 не отдаёт fullscreen → при
  отказе `toggle_all.py` восстанавливает `is_floating`/фокус/порядок и падает
  с rc1; геометрия обработанных окон не откатывается (нет исходных
  координат), тайловое исключение при `toggle-active` получает `50%`/`100%`
  вместо естественного размера. Маркер/батчи — §2.1.3, `wm-niri-watch.md`
  §6–7.

Terminator плавает по умолчанию во всех тайлинговых WM с той же геометрией
75% по центру (правила — в живых конфигах):

| WM | Правило |
|---|---|
| i3 | `apps.conf`: `floating enable, resize set 75 ppt 75 ppt, move position 240 px 135 px` |
| Qtile | хук `client_managed` → `float_terminator_uniform` в `common.py` |
| Sway | `apps.conf`: `floating enable, resize set 1440 px 810 px, move absolute position 240 px 135 px` |
| Hyprland | `apps.lua`: `size="monitor_w*0.75 monitor_h*0.75"`, `move="(monitor_w-window_w)/2 (monitor_h-window_h)/2"` |
| Niri | `apps.kdl`: `open-floating true`, `default-column-width { fixed 1440; }`, `default-window-height { fixed 810; }`, `default-floating-position x=240 y=109` (reserve 26) |

| WM | Бар | Отступы и рамки | Геометрия окна |
|---|---|---|---|
| sway | waybar 25 + margin 1 (26), radius 5 | `gaps inner 3`; outer 0; borders pixel 0 | отступ 3 px ниже бара |
| hyprland | waybar 25 + margin 1 (26), radius 5 | `border_size=1`; monocle `gaps_out=1`, прочие `gaps_in=3`, `gaps_out={top=3,right=0,bottom=3,left=0}` | внешние gaps 3 px (monocle 1), между колонками 6 |
| i3 | polybar 25, radius 5, `[global/wm] margin-top/bottom=3` | `gaps inner 3`, `border pixel 0` | отступ 3 px + polybar margins |
| niri | waybar 25 + margin 1 (26), radius 5 | `layout gaps 3`; niri → `gaps 3`, max → `gaps 1` (фактические — `workspaces.kdl` из `modes.json`); focus-ring 1px, border off, rounding 5 | niri — колонки 1/2 экрана, max — полная ширина с gaps 1 |
| qtile X11/Wayland | бар `size=25`, `margin=(1,1,1,1)` | группы 1–4 `Columns(margin=3, border_width=1)`, 5–10 `Max(margin=1)` | Columns — 3 px вокруг окна, max — 1 px |
| Openbox | `<margins><top>5</top>` | inner gaps нет, рамка 1 px (Arc-Dark-OSX) | верхний margin 5 px, рамка 1 px |

### 2.1.3 Постоянное состояние каскада и новые окна

Единый контракт для пяти тайлинговых WM (Openbox не участвует):
`~/.config/scripts/wm_cascade/state.py` (`wm_cascade/`), layout-состояние
i3/Sway — `wm_floating/common.py` (`wm_floating/`). Shell-точки входа —
`wm-floating.sh` (`toggle-active`, `toggle-all`, `layout`), `wm-cascade.sh`
(`listen`, `bar-state`, `hypr-open`):
`exec env PYTHONPATH="$dir" python3 -B -m <пакет> "$@"`; именование
`snake_case.py`/`kebab-case.sh` (§2.3). Старые root-скрипты удалены
(`wm_floating.py`, `toggle-floating.py`, `toggle-floating-all.py`,
`floating-layout.py`, `cascade_state.py`, `cascade_listener.py`,
`cascade_bar_state.py`, `cascade-hypr-open.py`); `niri/layout_cascade.py`
остаётся в `~/.config/niri/`.

**Направление `` / `W-C-f` по состоянию:** активная запись текущей сессии
с непустыми `ids`, пересекающимися с живыми окнами стола → unfloat **всех**
живых неисключённых окон, включая открытые во время каскада, затем
`cs.clear` (также при ошибке/откате); иначе — каскад при наличии тайлового
или прежний all-floating unfloat. Геометрия, порядок, layout, маркер Niri и
`wm_lock` не меняются (§2.1.2).

**Файлы и схема.** Один приватный файл на WM/стол в
`wm_floating.lock_dir()` (`$XDG_RUNTIME_DIR`, фолбэк
`/tmp/toggle-floating-<uid>/`, 0700): `cascade-state-<wm>-<ws>.json` для
niri/hyprland/qtile, `toggle-floating-layout-<wm>-<ws>.json` для i3/sway
(плюс `layout`/`split`). `VERSION=1` штампуется при каждой записи; `session`
ставится из отпечатка/явного токена, а для legacy i3/sway без отпечатка
остаётся пустым (иначе запись требует токен). Legacy-файлы без
`version`/`session` читаются и при загрузке получают `version=1`. Поля:
`version`, `wm`, `ws_id`, `session`, `ids` (уникальные `[a-zA-Z0-9_-]{1,64}`),
`ts`; у i3/sway `layout`
(`tabbed|stacked|splith|splitv`) и `split` (`splith|splitv`). Атомарность:
`O_EXCL`-temp 0600 → `fsync` → `os.replace` → `fsync` директории; `clear`
проверяет fd.

**Приватность/stale.** Чтение: `lstat` →
`O_RDONLY|O_NONBLOCK|O_NOFOLLOW|O_CLOEXEC` → `fstat` (обычный файл, свой
uid, `mode & 0o077 == 0`); симлинк, FIFO, чужой/групповой/всемирный файл,
битый UTF-8/JSON, неверная версия/схема не активируют каскад и не
удаляются. Отпечаток: niri/sway/i3 — путь сокета + `st_dev:st_ino`
(`NIRI_SOCKET`/`SWAYSOCK`/`I3SOCK`), hyprland —
`HYPRLAND_INSTANCE_SIGNATURE`, qtile — `qtile-<pid>-<time_ns>` от вызывающего
кода; чужая сессия не принимается (`append_id`/`prune`/`is_active`). API:
`load_state`, `commit`, `clear`, `append_id`, `is_active(..., live=...)`,
`prune`, `reconcile`, `session_fingerprint`, `ws_key`, `float_layout_*`.

**Новые окна при каскаде:** 75% полного монитора по центру
(`wm_floating.float_geometry`), `alter_zorder`/`bring_to_front` сверху,
фокус только на активном столе/группе; id в `state`. `EXCLUDE_PATTERNS`
(`pinentry*`, `gnome-calculator`/`org.gnome.Calculator`,
`gnome-screenshot`/`org.gnome.Screenshot`, `flameshot`, `ueberzugpp_*`) и
helper `ueberzugpp_*` не затрагиваются; fullscreen пропускается в
Sway/i3/Hyprland/Qtile, в Niri best-effort. Закрытие prune-ит id и очищает
файл при отсутствии живых id в Niri, Sway/i3 и Qtile; у Hyprland очистка
ленивая (нет хука закрытия).

- **Niri (сжато).** `CascadeInterceptor` (`layout_cascade.py`) до `model.feed`
  подменяет сырой event на `is_floating=True`, шлёт прямые IPC-действия; state
  переживает рестарт вотчера, fullscreen best-effort. Маркер `cascade.marker`
  (TTL 5 с) приостанавливает модель/буферизует EventStream, ctl-toggle queue,
  ack на откате; `$NIRI_SOCKET` напрямую, CLI-фолбэк только без сокета.
  Механика маркера/батчей/сокетов — `wm-niri-watch.md` §6–7, живые шаги —
  `wm-cascade-check.md` §1 (Niri).
- **Hyprland (канон; детали — §3.5, §7.3).** Единственный
  `hl.on("window.open", …)` (`window.openLate` в 0.57.2 — конец
  `CWindow::mapWindow()`, layout target уже прикреплён) проверяет адрес
  `^0x[%x]+$`, normal-стол, не hidden/fullscreen/excluded, паритет
  `STATIC_PLACE_PATTERNS`/`STATIC_FLOAT_PATTERNS`/`CASCADE_EXCLUDE`,
  живую таблицу `_G.hypr_cascade` для стола и её id против
  `hl.get_workspace_windows` (кроме нового). Pre-map `window.open_early`
  удалён: до `newTarget` нет layout space → SEGV в
  `Layout::CSpace::resizeTarget` (исходники 0.57.2). Геометрия/фокус/z-order
  ставятся inline `hl.dispatch` после map: float → resize/move 75% по центру
  (повтор убирает 1 px drift 0.57.2) → `alter_zorder top` → focus только на
  активном столе; без Python и `hyprctl` на пути окна. Lua не делает файлового
  I/O: `_G.hypr_cascade` строго синкается из `wm_cascade/hypr_open.py` через
  `hyprctl eval` **после** проверки долговечного JSON (схема, `version`,
  `session`, уникальные id, лимиты):
  `wm-cascade.sh hypr-open --append-only <address> <ws>` валидирует state,
  делает `cs.append_id` и затем `hyprctl eval`; `config.reloaded` →
  `hypr-open --sync` (пересборка глобала без геометрии; без `--sync` globals
  сбрасывается). Append **до** eval: при ошибке eval адрес уже в state, а
  `_G.hypr_cascade` устаревает до следующего успешного append/sync. Хука
  `window.close` нет → stale id не удаляются сразу; `cs.is_active` требует
  пересечения с живыми окнами, поэтому после закрытия последнего участника
  новые окна открываются тайлом; клик при нуле пригодных окон возвращается до
  чтения state и файл не чистит (перезапишет следующий каскад, удалит второй
  клик с живыми окнами или `rm "$XDG_RUNTIME_DIR/cascade-state-hyprland-"*.json`).
  Краткая вспышка tiling/её отсутствие ждут живого retest пользователем.
- **Sway/i3 (канон; шаги — `wm-cascade-check.md` §3).**
  `wm-cascade.sh listen <wm>` (`wm_cascade/listener.py` + `ipc.py`) шлёт
  `SUBSCRIBE ["window"]` на `SWAYSOCK`/`I3SOCK`, обрабатывая
  `WINDOW_EVENT = 0x80000003` (`window::new`/`close`; `0x80000002` — mode
  event); синглтон — `flock` `cascade-listener-<wm>.lock` + `.pid` (0600) в
  `lock_dir()`. `on_new` под `wm_lock` сверяет active state/живые id стола,
  float 75% по центру, фокус при `ws.focused`, `cs.append_id`; `on_close`
  prune-ит id по всем файлам. Живой сокет ищется пробой/discovery под
  `$XDG_RUNTIME_DIR` (`i3/ipc-socket.*`, `sway-ipc.<uid>.*.sock`), при
  подключении `os.environ[I3SOCK/SWAYSOCK]` обновляется для дочерних CLI и
  отпечатка сессии; приватная PID-запись
  `cascade-listener-<wm>-<pid>.sock` (0600, `O_NOFOLLOW`, свой uid) хранит
  живой путь: `/proc/<pid>/environ` — начальный stale env, поэтому держателя
  классифицируют по PID-записи/fd, не правкой `/proc`; нечитаемый environ/fd
  или неразборчивый `ss` трактуются консервативно («здоров»); фолбэк для
  мёртвого сокета — `/proc/<pid>/fd` + `ss -xapn` (только подключённые
  client inodes с `realpath`-сверкой), handover шлёт SIGTERM одному точному
  stale-PID без strand-убийства; `stale_listener_pid` принимает и legacy
  `cascade_listener.py <wm>` в `/proc/<pid>/cmdline` (upgrade/relogin),
  backoff 0.5→5 с stop-aware (сон по 0.05 с). Запуск `setsid` из
  `sway/autostart.sh`/`i3/autostart.sh`: первый подхват требует релогина,
  при рестарте WM сокет находится сам; без слушателя первые два клика ``
  работают по состоянию.
- **Qtile (канон; §3.1, §7.3).** `client_managed` → `cascade_client_managed`,
  `client_killed` → `cascade_client_killed` (`common.py`, `_safe_qtile_hook`):
  новое обычное окно со state текущего `_QTILE_SESSION` получает
  `cs.append_id`, `enable_floating`, `_float_uniform` (75% с рамкой),
  `bring_to_front` + фокус только на текущей группе; на Wayland
  `call_later(0.2)` повторно проверяет состояние; при ошибке возвращается
  прежний `floating`, `cs.prune` восстанавливает id. Отдельный хук
  `float_terminator_uniform` при каскаде поднимает Terminator наверх и
  фокусирует (та же 75%; вне каскада неизменно), после успеха `cs.append_id`
  (Wayland — `_cascade_defer_configure`); `client_killed` исключает окно из
  `group.windows` и prune-ит состояние, включая Terminator. `reload_config`
  меняет `_QTILE_SESSION` → старые state игнорируются.

- **Zero-flash Sway (1.12; гонка `window::new` ↔ первый commit).** `window::new`
  приходит до первого commit клиента; commit сбрасывает floating-размер к
  естественному, сохраняя перемещённую позицию. `wm_cascade/listener.py` для
  Sway (только) после всех guards шлёт одну атомарную команду
  `[con_id="..."] floating enable, opacity 0, resize set W px H px, move
  absolute position X px Y px` (+ `[con_id="..."] focus`, если стол фокусный):
  окно скрыто до применения целевой геометрии, без видимой большой рамки.
  Ожидающий `_pending` опрашивает дерево каждые `SWAY_HIDE_POLL = 0.005` с
  (`_pending_timeout` ограничивает `select`, event loop не блокируется) под
  `wm_lock`, повторно применяет `resize`/`move` при расхождении и хранит
  `reset_seen` (виден сброс к естественному размеру > целевого). `opacity 1`
  восстанавливается, когда геометрия совпала и (`reset_seen` либо прошло
  ≥ `SWAY_HIDE_MIN = 0.08` с); жёсткий дедлайн `SWAY_HIDE_DEADLINE = 0.6` с
  всегда восстанавливает видимость. Restore также при провале guard,
  выключении каскада/удалении state, ошибке команды, stop/reconnect
  (best-effort `_restore_opacity`); `window::close` сбрасывает pending без
  restore. Окно скрыто ~первый commit + reapply (live ~87–166 мс от map),
  затем появляется уже 75% по центру. Путь i3 не менялся: ни `opacity`,
  ни дополнительного поллинга; патч Sway-only не затронул код i3,
  Hyprland, Qtile и Niri.
- **`A-Tab` в каскаде: фокус + подъём (обычная раскладка неизменна).** В активном
  каскаде текущего стола/группы цикл обходит участников с wrap и поднимает
  новоактивное окно; вне каскада — прежний focus-only цикл раскладки. Niri/i3
  не менялись и эмпирически подтверждены (i3 — реальный Alt+Tab в Xvfb; Niri —
  точная команда цикла во вложенном headless Sway; 3 перекрывающихся окна,
  скриншот/стек; тайловый фокус-only проверен). Пользователь live-проверил
  `A-Tab` в каскаде на всех пяти WM (ранее реализованный путь). Sway — новый
  `wm_cascade/focus_next.py` (`wm-cascade.sh focus-next sway`,
  `sway/keys.conf:156`): пригодные floating активного стола в порядке
  `floating_nodes` снизу вверх с wrap через `[con_id=<id>] focus` (в Sway focus
  floating также поднимает); без каскада — нативный `focus next`. Hyprland —
  `hypr/keys.lua` с строгой проверкой `_G.hypr_cascade` (сессия/стол/живые id):
  каскад → `cycle_next()` (floating+tiled) + `alter_zorder({mode="top"})`,
  иначе ровно прежний `cycle_next({tiled=true})` без подъёма. Qtile —
  `alt_tab_next(qtile)` в `common.py` через `lazy.function(alt_tab_next)`
  (`qtile/keys.py:244`): каскад → живые окна в порядке `state["ids"]` с wrap
  через `group.focus(target, warp=False)` + `target.bring_to_front()`, иначе
  прежний `current_layout.next()`; guard на отсутствующие объекты.

Клавиши `W-C-f` (каскад = клик ``) и `W-C-o` (fullscreen) — во всех пяти
тайлинговых WM; Openbox не тронут (§2.1, `wm-keys.md`). Тесты, статус и
чек-листы — §7.1, `wm-cascade-check.md` §6; изоляция — `wm-isolated-test.md`.

### 2.2 Рабочие столы

10 столов `1: … 10: ` с приватными глифами Nerd Font; метки в
`~/.config/scripts/settings.sh` (include в i3/sway, парсят `wm.sh`, `setbg.sh`,
`workspaces.lua`, `groups.py`). У Niri метки захардкожены в
`layout_proto.NAMED_WORKSPACES` (и `apps.kdl`), синхронизируются вручную;
вотчер генерирует `workspaces.kdl` (§3.6). Меню — `scripts/workspaces.sh change|move`;
контракт `wm_workspaces` — `display<TAB>target<TAB>is_current` (`display` — метка
для меню/`-select`, `target` — нативный селектор: метка в qtile/i3/sway/niri,
числовой id в hyprland, индекс wmctrl в openbox).

Режимы: Qtile 1–4 Columns / 5–10 `max`; Hyprland 1–4 `scrolling` / 5–10
`monocle` (не persistent, метки через `hl.workspace_rule.default_name`,
`W-1..W-0` числовые, пара niri-max меняется `layout-cycle.sh
cycle|toggle-pair`, `W-w`/`W-S-w`); Niri дефолт 1–4 `gaps 3` / 5–10 `gaps 1`
по `modes.json` (persistent, по одному объявлению на имя, #11 для overview
скрыт в wsbar); Sway/i3 — default split + `for_window layout tabbed` для
назначенных приложений; Openbox — 4 десктопа без режимов (§3.3).

Назначение приложений (кроме Openbox): Firefox → 5; pcmanfm + Obsidian → 6
(в Qtile группа 6 — `max` + `[Pp]cmanfm`/Obsidian, в Sway/i3 `$workspace6`);
VLC → 7; Transmission → 8; VirtualBox/Boxes/Telegram → 9;
Remmina/xfreerdp/gvnc/Chrome → 10; на 1–4 авто-назначений нет.
У Niri `apps.kdl`: `open-on-workspace` по карте выше; `open-focused false`,
компенсация фокуса вотчером и отказ от `open-maximized` — §3.6.
Диалог GnuPG pinentry (`pinentry-gtk`/`Pinentry-gtk`,
`^[Pp]inentry([-].*)?$`) плавает во всех WM: Qtile `groups.py:108`, X11 —
дефолтные dialog-правила, Niri/Sway/Hyprland/i3 — явные; в Niri естественный
размер (~428×129), фиксированный не нужен.

### 2.3 Скрипты: контракт

Действия — через готовые скрипты (таблица ниже); инлайн допустим только для
команд самой WM и запуска приложений. Новые скрипты/WM-ветки — по согласованию.
Именование — `global-engineering` (§File Naming): Python `snake_case`, shell
`kebab-case.sh`; обёртки `wm-floating.sh`, `wm-cascade.sh` передают
`PYTHONPATH="$dir" python3 -B -m <пакет> "$@"`; все вызовы из конфигов/баров/
тестов идут через обёртки; runtime-имена lock/state не менялись (§2.1.3).

| Скрипт | Контракт / точка входа |
|---|---|
| `wm.sh` | source-only: реестр/детекция WM, команды WM и бара (§4.3), `wm_bar_restart` (W-r), `wm_workspaces` (§2.2) |
| `bar-restart.sh` | без аргументов → `wm_bar_restart`; W-r в i3/niri/openbox/sway/hyprland (qtile — no-op) |
| `settings.sh` | `$workspace1..10`, `WALLPAPER_DIR`, `WALLPAPER_DEFAULT`; include в i3/sway, парсится `wm.sh`/`setbg.sh`/`workspaces.lua`/`groups.py` (не source; метки Niri — `layout_proto.NAMED_WORKSPACES`) |
| `workspaces.sh`, `menu.sh`, `calendar.sh` | `change\|move\|move-prev\|move-next`; rofi-dmenu (`menu.rasi`/`cal.rasi`) |
| `wm-cheatsheet.sh` (+ пакет `wm_cheatsheet/`) | `W-S-/` и клик бейджа: `source wm.sh; wm_name`, flock+PID, rofi-only, источник — живые конфиги/адаптеры, не `wm-keys.md` (§2.5.1) |
| `screenshot.sh`, `volume.sh` | `full\|region\|edit` (maim / grim+slurp+swappy); без аргумента — статус (`wpctl`, фолбэк `pactl`), `change` — меню |
| `brightness.sh`, `power.sh`, `password.sh` | яркость (`change`/`temperature`); power `exit\|suspend\|reboot\|poweroff`; password `generate` |
| `vpn-singbox.sh`, `updates.sh`, `memory.sh` | статус/change по `wm_bar_kind` (быстрый VPN-формат — `WAYLAND_DISPLAY`+`WM_NAME`+сокет, §4.3); `memory.sh [compact]` — htop-формула по `/proc/meminfo` (`2.09 Gb•7.65 Gb` / `2.09G•7.65G`), не `MyMemory`/psutil |
| `shell.sh`, `mouse-utils.sh`, `utils.sh`, `kblock.py` | `alacritty\|terminator`; `left_right\|scroll_button`; `picom\|lock\|desktop` (lock: `i3lock`/`swaylock`); `kblock.py` — `XGrabKeyboard`, X11-only |
| `keyboard.sh` | `change`: sway `xkb_switch_layout next`, hyprland `switchxkblayout`, niri `switch-layout next`, X11 `xkb-switch --next`, Qtile Wayland `qtile cmd-obj -o core -f set_keymap` + файл порядка `${XDG_RUNTIME_DIR:-/tmp}/qtile-keyboard-layout.order` (0600), сброс в `autostart.sh` при `wm=qtile` |
| `clipboard.sh`, `clip-mirror.sh` | `W-c`: `cliphist list`→rofi→`wl-copy` (в X11 `clipmenu`, скрипт rc0). CLIPBOARD→PRIMARY для обеих сессий (§1.1, §2.8); Wayland — `wl-paste --watch`, MIME из первой строки `timeout 1 wl-paste --list-types`, stale `WAYLAND_DISPLAY` → живой `wayland-*` (`timeout 0.3 wl-paste --watch true`, rc=124) |
| `setbg.sh`, `firefox-bookmarks-backup.sh` | случайные обои (X11/sway/hyprland/niri + `W-C-b`; Qtile Wayland — `config.py`) или `default` из `settings.sh`; rsync закладок по таймеру |
| `session-type.sh`, `autostart.sh`, `vnc-session.sh` | `x11\|wayland` через `loginctl` для systemd/вне сессии; `autostart.sh <wm>` → `wm_supported`, `WM_NAME`, `wm_bar_start`, `vnc-session.sh`. **Канон VNC-безопасности:** без аутентификации и слушает `0.0.0.0:5900` (`wayvnc`/`x11vnc`), защита только firewall/доверенной LAN; для удалённого доступа привязать к localhost (`wayvnc 127.0.0.1:5900`, `x11vnc -localhost`) и/или пароль/tunnel |
| `xbindkeys.sh` | X11-only, из autostart |
| `cycle-window.sh`, `focus-workspace.sh` | Niri `A-Tab` / `A-C-Left/Right` (h/l), jq, `timeout --kill-after=1 3`, `flock -w 2` (таймаут → rc0), helper `ueberzugpp_*` без регистра |
| `overview-zoom.sh`, `overview-zoom.kdl`, `zoom.sh` | Niri зум обзора ±0.05 в 0.25..0.75, один awk, `flock -w 2` на `in\|out`, `cp -p` бэкап, атомарный откат при отказе reload; `zoom.sh` — только отображение `NN%` |
| `layout.sh` | Waybar-адаптер `icon\|click <wm>` и `preset niri`; `icon sway` → `wm-floating.sh layout sway state` в каскаде, иначе jq; `click sway` → `wm-floating.sh layout sway toggle` + сигнал 10; `icon niri` читает `state.json`, `click niri` → `nc` в `ctl.sock` (сигнал 10 только при `{"Ok"...}`), фолбэк `layout_watch.py toggle` лишь без `nc` |
| `wm-floating.sh` (+ `wm_floating/`) | `toggle-active <wm>` (`W-S-f`, только активное окно), `toggle-all [wm]` (клик ``/`W-C-f`, §2.1.2–2.1.3), `layout <i3\|sway> [toggle\|state]` (в тайле — прежняя команда, в каскаде — переключение сохранённого layout; `state` — только для фокусного плавающего из каскада) |
| `wm-cascade.sh` (+ `wm_cascade/`) | `listen [i3\|sway]`, `bar-state waybar <niri\|hyprland\|sway> \| bar-state polybar i3`, `hypr-open --append-only <address> <ws> \| --sync` (§2.1.3, §2.5.1) |
| `layout_watch.py` (+ `layout_proto/model/runtime/cascade.py`) | Niri вотчер: `state.json`/`modes.json`, `workspaces.kdl`, фокус/viewport, перехват каскада (§2.1.3, §3.6, `wm-niri-watch.md`) |
| `niri_ipc.py`, `hypr_ipc.py`, `sway_ipc.py` | приватные модули `~/.config/waybar/`: снимки прямо по `$NIRI_SOCKET`/`.socket.sock`/`$SWAYSOCK`, события — `NiriStream`/socket2/`SwayEventStream`, фолбэки CLI (§2.5) |
| `slot-cat.sh` | `kind N`: ровно 2 аргумента (иначе rc2), читает готовый JSON встроенным `read` без `cat`/форков (hot-path §2.5) |

Рантайм-зависимости (ставятся `packages`): `rofi`, `cal`, `dmenu`, `magick`,
`swaylock`/`i3lock`, `feh`, `gammastep`/`redshift`, `clipnotify`/`xclip`/
`clipmenud`, `cliphist`/`wl-copy`/`wl-paste`, `grim`/`slurp`/`swappy`/`maim`,
`pactl`/`brightnessctl`/`wpctl`, `xdotool`/`wmctrl`/`jq`, `openssl`/`pass`/
`gpg`/`xsel`, `python`, `xdg-terminal-exec` (`~/.config/xdg-terminals.list` =
`terminator.desktop`; desktop `Terminal=true` → terminator, ranger —
`alacritty --command ranger`, §2.7).

Тип сессии: в сессионных скриптах `${XDG_SESSION_TYPE:-x11}`, `session-type.sh`
для systemd (`ExecCondition`) и вне сессии. Основной канал детекции WM —
`scripts/wm.sh` (`wm_name`; override `WM_NAME`), прямые исключения:
`wm-floating.sh toggle-active` (автоопределение), `polybar/wm-icon.sh`
(`WM_NAME`/`pgrep`), `waybar/layout.sh` с явным `<wm>`. Панель выбирается по
`wm_bar_kind`, активный WM — первый по `WM_ORDER` (§4.3).
`move-window.sh` — в `~/.config/i3/`, не в `scripts/` (§3.2).

### 2.4 Палитра

Источник — `~/.config/colorschemes/palette.ini`, `[colors]`; цвета только
оттуда, кроме исключений (§2.4.1). Роли: `gray #757575` рамки/фокус,
`panel_gray #444444` панель, `light_gray #f3f4f5` стек, `yellow #ffb52a`
статус/акценты/бейдж WM, `red #bd2c40` меню/раскладка/язык/urgent,
`green #55aa55` подчёркивание active, `light_blue #99d3ff` часы/активное окно;
полный набор — в `palette.ini`. polybar — `include-file`, qtile —
`configparser`; i3 и waybar (GTK CSS) INI не читают → цвета в
`i3/appearance.conf` и `waybar/style.css` продублированы вручную (sync).
Конфиг/высота/точки входа — §2.5.

### 2.4.1 Единый стиль (обязателен)

Все WM и панели — одна система: цвета только из `palette.ini` (§2.4), кроме
исключений: `#666666` (неактивный слот taskbar), `#ffff00`/`#ffff0080` (рамки
групп hyprland, стек qtile, индикатор вкладок niri — §3.1, §3.5, §3.6),
`#e5e9f0`/`#2b303b` (сегодня в `scripts/calendar.sh`). Одинаковые смыслы —
одинаковые иконки/акценты: меню и индикатор раскладки/языка — красный
`#bd2c40`, бейдж WM, глиф раскладки окон и `` (вне каскада) — жёлтый
`#ffb52a`; при активном каскаде на фокусном столе `` красный `#bd2c40`,
разделители/подчёркивания — §2.5. Синхронизация: красный `U+F11C`
в waybar (`sway/language`, `hyprland/language`, `niri/language`, CSS `#language`),
polybar `[module/xkeyboard]` и qtile `bar.py`; без «своего стиля» в новой WM.

### 2.5 Панель

Панель — отдельный слой; точные списки модулей, JSON/CSS-значения и цвета —
в живых конфигах (`polybar/base.ini`, `polybar/<wm>.conf`,
`waybar/base.jsonc`, `config-sway|hyprland|niri`, `style.css`,
`qtile/bar.py`; канон — §2.4, §2.4.1).

- **Порядок модулей (смысл сохранять):** слева — меню, бейдж WM (второй,
  жёлтый), раскладка, ``, столы, режимы i3; центр — `polywins` (X11) /
  `custom/taskbar-0..9` (waybar); справа — xkeyboard/нативная раскладка,
  громкость, яркость, температура, память, диск, VPN, обновления, часы,
  трей (последний). У waybar перед столами `sway/mode`/`hyprland/submap`/
  `custom/zoom`.
- **Клики (все бары):** столы — `workspaces.sh change|move`; `i3_layout`
  (polybar) и `custom/layout` (waybar) эмулируют W-w (в i3/Sway — через
  `wm-floating.sh layout`, включая сохранённый layout во время каскада);
  громкость — левый `volume.sh change`, правый mute, колесо ±2 % (action-теги
  внутри `format` перекрывают built-in левый mute, подтверждено в polybar
  3.7.2 и живым кликом); часы — `calendar.sh` (одиночный левый), пункт меню —
  двойной клик; память — htop, диск — `terminator -x ncdu`; `` и бейдж WM
  — §2.5.1.
- **X11 (polybar):** `polybar/base.ini` — палитра через `include-file`,
  `modules-center = polywins`, `modules-right` от `xkeyboard` (красный
  `U+F11C`) до `date_click`, трей — legacy в `[bar/base]`, `[module/tray]` нет,
  `wm-restart` выключен; `polybar/<wm>.conf` — `inherit = bar/base` +
  `modules-left`. Запуск `polybar.sh <wm>` через `wm_bar_start`; W-r —
  `wm_bar_restart` (`polybar-msg cmd restart`, фолбэк `polybar.sh <wm>`,
  plank не трогается); `set-configs.sh` подставляет интерфейсы в `base.ini`.
  Новая X11 WM: `<wm>.conf` + ветка `polybar.sh` + блок `wm.sh` (§4.3); если
  у WM свой бар (qtile) — выбрать один, не держать два.
- **Wayland: waybar** — дефолт для новой Wayland-WM (кроме qtile со встроенным
  баром). Канон: `base.jsonc`, точки входа `config-sway|hyprland|niri`, общий
  `style.css` (§2.4): JSONC (`//`), GTK CSS (`/* */`), `height: 25`,
  `spacing: 0`, `fixed-center: false`, `margin-top/left/right: 1`, без
  анимаций. Раскладка event-driven: точки входа переопределяют `modules-right`,
  нативный модуль — красный `U+F11C` + `{shortDescription}` (waybar 0.16),
  `on-click` `keyboard.sh change`, CSS `#language`. Нативные
  `sway/workspaces`, `hyprland/workspaces`, `niri/workspaces`, `niri/window`
  не используются: везде `custom/ws-0..9` (`wsbar.py`) и
  `custom/taskbar-0..9` (`taskbar.py`) через `slot-cat.sh` (в 0.16 нет
  `niri/layout`/`niri/overview`). Столы — только существующие, urgent, клик по
  активному — на предыдущий (в i3 нет); `tooltip: false`. Точки входа:
  `custom/menu` → `menu.sh`, `custom/layout` → `layout.sh icon|click <wm>`,
  `custom/float` → `wm-cascade.sh bar-state waybar <wm>` (exec, interval 1),
  `custom/workspaces` — левый `change`/правый `move`, `sway/mode`/
  `hyprland/submap` нативные; `pulseaudio` scroll-step 2; `temperature` —
  hwmon1 (`coretemp.0/hwmon/hwmon1/temp1_input`), critical 80; `custom/memory`
  — `memory.sh compact`, жёлтый ``; `disk` — корень; `•` (U+2022) без
  пробелов только в памяти/диске; `singbox`/`updates` — JSON (`escape: false`,
  классы `active|inactive`/`updates|no-updates`); `clock` `%S`; `tray` SNI
  последний; интервалы/форматы — в `base.jsonc`.
  **Сигналы и запуск** (номера слотов/CSS — в конфигах): `layout.sh`/
  `layout-cycle.sh` и `wsbar.py` шлют сигнал layout (+10) при изменённом
  состоянии/слотах (включая смену стола), taskbar +10 не шлёт; `updates` +8,
  фолбэк — рестарт waybar. `wm_bar_start` поднимает detached `taskbar.py watch`
  и `wsbar.py watch` (`flock`), ждёт маркеры до 5 с и `layout_watch` до 1 с,
  затем waybar `-c config-sway|config-hyprland|config-niri`. **Waybar signal
  guard:** `SigCgt`-ожидание (`/proc/<pid>/status`, до ~1 с) только у вотчеров
  перед сигналами своих слотов, чтобы свежий waybar не гибнул от сигналов с
  действием по умолчанию; `wsbar.py` ждёт +10 в той же пачке, +8/+12 отдельно
  не ждутся. W-r — `wm_bar_restart` (убить waybar, ждать до 1 с,
  `_wm_waybar_launch`).
- **Контракт `taskbar.py` / `wsbar.py`** (общие для sway, hyprland, niri;
  причина — `all-outputs` и скрытые/«тихие» окна): приватные модули
  `sway_ipc.py`/`hypr_ipc.py`/`niri_ipc.py` дают снимки/события прямо по
  `SWAYSOCK`/`.socket.sock`/`.socket2.sock`/`NIRI_SOCKET` (фолбэки CLI, без
  дочерних CLI на событиях); приоритет
  `TASKBAR_BACKEND`/`WSBAR_BACKEND` (per-command env вотчеров из `wm.sh`) →
  `WM_NAME` → socket env (по умолчанию taskbar — sway, wsbar — hyprland).
  Hyprland не фильтрует `hidden`, исключает `special:*`, порядок/фокус по
  адресу. Состояние в `$XDG_RUNTIME_DIR/waybar-taskbar|waybar-wsbar/`
  (0700/0600, фолбэк `$XDG_CACHE_HOME`), atomic write, симлинки отвергаются,
  `watch.pid` после начального снимка; синглтон `flock`, пачка событий → один
  снимок/сигнал, старт/EOF — все сигналы слотов, далее только изменённые.
  Слоты: ≤10 — по одному окну в стабильном порядке (пустые скрыты); >10 —
  0..8 первые 9, слот 9 `+N` (overflow + active, если фокус на скрытом);
  клик по неактивному — фокус, по активному — предыдущее MRU стола (>1,
  иначе no-op), overflow — новейшее скрытое MRU / предыдущее (MRU в памяти).
  Taskbar (Sway): все окна активного стола, включая скрытые tabbed/stacking и
  плавающие; исключения `__i3_scratch`, `scratchpad_state != none`,
  `ueberzugpp_*`; имя `node.name` → title → app_id/class → «окно», ≤20
  кодпоинтов + `…`, Pango-escape; монохромный FontAwesome, фолбэк `\uf2d2`.
  `custom/taskbar-0..9` → `slot-cat.sh taskbar N` (rc2 при неверных аргументах;
  `render 99` — exit 2 без traceback), `on-click` → `taskbar.py click N`;
  `custom/ws-0..9` → `slot-cat.sh wsbar N` (`render 99` — пустой JSON/rc0),
  `return-type: json`, `escape: false`, `hide-empty-text: true`,
  `tooltip: false`, без `interval`. wsbar: только существующие столы
  (hyprland non-persistent), имя дословно, активный важнее urgent, клик по
  активному — на предыдущий; urgent: sway `for_window ... urgent enable` (§3.4)
  со сбросом при фокусе, hyprland — новое окно на неактивном столе помечает
  вотчер (клики/фокус через `hyprctl`, не `activewindow*`); Niri скрывает #11
  и пустые неактивные столы, активный виден всегда (`snapshot_niri`).
  Ограничения: 10 слотов (`+N`, скролла нет), монохромные глифы,
  средний/правый клик не задействованы, MRU сбрасывается при рестарте вотчера.
  Откат (sway) — §7.3.
- **Qtile (встроенный бар):** те же порядок/роли/клики (§2.4.1, §2.5.1),
  `qtile/bar.py` (§3.1); нативного белого PNG `CurrentLayout` нет,
  подчёркиваний у виджетов нет.
- **Меню/календарь в Wayland** (`menu.sh`, `calendar.sh`): повторный клик
  закрывает rofi; sway, hyprland, niri → `y-offset: 0px` (layer-shell уже
  учитывает высоту бара), qtile/i3/openbox → 25px из темы.
- **Трей:** polybar — legacy X11 XEmbed в `[bar/base]`; qtile —
  `StatusNotifier` (Wayland, ядро qtile) / `Systray` (X11); waybar — `tray`
  (SNI); последний справа (qtile — перед `Spacer(5)`).

### 2.5.1 Виджет `` и бейдж WM

`` (U+F0C5) — четвёртый слева во всех тайлинговых барах (`menu` → бейдж WM →
раскладка → `` → столы), жёлтый `#ffb52a` с подчёркиванием, клик — каскад всех
обычных окон текущего стола; `W-C-f` делает то же самое (§2.1.2, §2.1.3),
`W-S-f` по-прежнему только активное окно; клики в баре не менялись,
в Openbox виджета нет. Рядом слева в i3 — `i3_layout` (§3.2) и `i3_mode`.
В i3/Sway при каскаде иконка раскладки показывает сохранённый layout и
переключает его кликом, а `` применяет его при возврате.

**Индикатор активного каскада** (`wm_cascade/bar_state.py`): каскад активен на
**фокусном** столе → `#bd2c40` (красный), иначе `#ffb52a` (жёлтый).
Waybar: JSON `{"text":"","class":"cascade-active|cascade-inactive"}`,
`#custom-float.cascade-active` красит глиф и подчёркивание в красный.
**Polybar** (не Pango): `%{F<c>}%{u<c>}%{+u}      %{-u}%{F-}` (3+3 пробела,
ведущие теги не дают обрезать пробелы; весь виджет и подчёркивание одного
цвета, без полужёлтого подчёркивания); `format-padding = 0` и без статического
`format-underline` (пиксельно проверено в изолированном Xvfb, обе ширины 30 px).
**Qtile**: красный/жёлтый глиф `` через `MyGenPollText` без подчёркивания,
локальное состояние без подпроцесса (`cascade_active_now`). Бюджет опроса
Waybar/Polybar (`wm_cascade/bar_state.py`) — **один общий** wall-clock
deadline 0.55 с (`POLL_BUDGET`) на все запросы WM одной активной проверки;
таймаут каждого подпроцесса — остаток бюджета, не новые 0.55 с; первая
ошибка/таймаут → inactive (жёлтый).

| Бар | `` | Бейдж WM (вторым после меню, `#ffb52a`, клик — шпаргалка) |
|---|---|---|
| polybar (i3) | `i3_float` в `base.ini`: exec `wm-cascade.sh bar-state polybar i3` (interval 1), `format-padding = 0`, без `format-underline`; `click-left` → `wm-floating.sh toggle-all i3 &`; у Openbox модуля нет | `menu → wm_icon` → `polybar/wm-icon.sh`: глиф i3 `U+F35A`, Openbox — куб `U+F1B2` (SVG в текстовых модулях не рендерится), `format-foreground`/`format-underline` `${colors.yellow}`, `click-left` → `wm-cheatsheet.sh &`; трей legacy последний справа |
| waybar (sway/hyprland/niri) | `custom/float`: exec `wm-cascade.sh bar-state waybar <wm>` (точки входа переопределяют `<wm>`, interval 1, `return-type: json`), красный глиф + подчёркивание при каскаде; `on-click` → `wm-floating.sh toggle-all <wm>` | `custom/menu → custom/wm`, локальные жёлтые SVG `~/.config/waybar/icons/wm/<wm>_badge-symbolic.svg` (`#ffb52a`), `icon-size: 13`, `on-click` в `base.jsonc` → `wm-cheatsheet.sh` (наследуется всеми тремя); трей последний справа |
| qtile (встроенный бар) | `MyGenPollText` (`_cascade_indicator`, update_interval 0.5) → красный/жёлтый глиф `` без подчёркивания; Button1 → `toggle_floating_all_now` | `menu → Sep → widget.Image` `~/.config/qtile/icons/wm/qtile_badge-symbolic.svg` (`#ffb52a`), `margin=6`, Button1 → spawn `wm-cheatsheet.sh`; `Sep → MyLayout` (``/``, жёлтый); трей последний |

Ассеты локальны для своего бара, без смешивания; у Qtile подчёркиваний нет
(вместо нативного белого PNG `CurrentLayout` — `MyLayout` с жёлтым глифом),
в waybar `#custom-wm` входит в жёлтую группу с подчёркиванием, в polybar
`[module/wm_icon]` использует `${colors.yellow}`. Точные значения — в живых
конфигах (`style.css`, `base.ini`, `base.jsonc`, `bar.py`; §2.5, §3.1).

Клик по бейджу и `W-S-/` (§2.1, `wm-keys.md`) открывают
`~/.config/scripts/wm-cheatsheet.sh`: `source wm.sh; wm_name`, синглтон
`flock`+PID (точный SIGTERM, cleanup trap,
`PYTHONPATH=~/.config/scripts python3 -B -m wm_cheatsheet`); второй вызов,
Esc, Enter, клик вне закрывают rofi, Enter — no-op. Только rofi
(`cheatsheet.rasi`, тёмная палитра, хорошие подписи, без вырезания русского):
`-dmenu -i -no-custom -markup-rows`, `-p "Клавиши <Title>: "`, легенда в
`-mesg`. Источник — живые конфиги/адаптеры, не `wm-keys.md`: i3/sway
(include/переменные/режимы), Niri `keys.kdl`, Openbox `keyboard.xml`+
`mouse.xml`, Qtile headless `keys.py` (`x11_only`/KeyChord/мышь), Hyprland
`hyprctl binds -j` + маркеры `-- @section:` из `keys.lua` (сверяет
`wm_cheatsheet/runtime.py`, при расхождении — фолбэк `Клавиши`); подписи —
`desc`/`description`/комментарии (EN→RU в UI), PUA/Nerd-глифы вырезаются;
режимы/сабмапы/мышь/хорды; CLI
`python3 -B -m wm_cheatsheet --wm|--format rofi|json`.

### 2.6 Автозапуск

`~/.config/scripts/autostart.sh <wm>`: `wm_supported`, `export WM_NAME`,
`wm_bar_start`; общие апплеты — polkit-gnome, `dunst`, `blueman-applet`.
X11: numlockx, `xset`, `xbindkeys.sh`, picom, `nm-applet`, `setbg.sh`,
redshift, restart `clipmenud`/`clip-mirror` (§1.1, §2.8). Wayland:
`gammastep`, `wl-paste --watch cliphist store`, restart `clip-mirror`,
stop `clipmenud`, `nm-applet --indicator`. `pkill -x gammastep` — один раз
до ветвления. В обеих ветвях — `vnc-session.sh` (канон безопасности — §2.3).

Импорт env в systemd --user (до рестартов буфера): X11 — `DISPLAY`,
`XAUTHORITY`, `XDG_CURRENT_DESKTOP`, `XDG_SESSION_TYPE`; Wayland —
`WAYLAND_DISPLAY`, `XDG_CURRENT_DESKTOP`, `XDG_SESSION_TYPE` (иначе stale
переменные прошлой сессии); sway дополнительно из
`/etc/sway/config.d/50-systemd-user.conf`. Проверять
`systemctl --user show-environment`. WM-обёртки тонкие (`sway`, `hyprland`
из `hl.on("hyprland.start")`, `niri` из `spawn-sh-at-startup`).
WM-исключения в общих скриптах: сброс порядка раскладки при `wm=qtile`,
`y-offset: 0px` в `menu.sh`/`calendar.sh` при `wm=sway|hyprland|niri` (§2.3,
§2.5). Новая WM — аргумент + `wm_bar_kind`/`_wm_waybar_config` (§4.3);
старые ветки не переписываются.

`sway/autostart.sh` и `i3/autostart.sh` запускают через `setsid`
`wm-cascade.sh listen sway|i3` (§2.1.3; первый подхват требует релогина).
`wm.sh` передаёт `TASKBAR_BACKEND`/`WSBAR_BACKEND` только как per-command env
вотчеров (§2.5). `swayidle` не ставится, эффекты/анимации выключены
(§3.5, §3.6). Обои на старте: X11/sway/niri — `setbg.sh` (общий `swaybg` из
`wm.sh`), qtile Wayland — `common.startup_wallpaper()`,
hyprland — `setbg.sh || swaybg -i WALLPAPER_DEFAULT -m fill` из
`hyprland.lua` (лог `/tmp/swaybg-hyprland.log`); смена — `W-C-b` → `setbg.sh`.

### 2.7 Терминалы и приложения

alacritty — основной (`W-Return`), terminator — второй (`W-S-Return`, в openbox
`terminator -m`), `W-C-Return` — ranger; Firefox и htop — на своих клавишах
(`wm-keys.md`). Alacritty `[window.padding] x=4 y=3` глобально (§2.1.1).
`xdg-terminal-exec` + `~/.config/xdg-terminals.list` = `terminator.desktop`:
desktop-записи с `Terminal=true` открываются в terminator; исключение —
`~/.local/share/applications/ranger.desktop` (`Exec=alacritty --command ranger`).
Terminator плавает по умолчанию и открывается 75% полного монитора по центру
правилами WM (§2.1.2); `/usr/share/applications/terminator.desktop` имеет
`Exec=terminator` (без `-m`/`--geometry`, без обёртки), а `-m` используется
только в Openbox — на `W-S-Return` и в пункте меню Terminator
(`~/.config/openbox/menu.xml`, `menu-maker.sh`; §3.3).

### 2.8 Сервисы (systemd --user)

`clipmenud` — только X11 (`ExecCondition=%h/.config/scripts/session-type.sh x11`);
`clip-mirror` — зеркало CLIPBOARD → PRIMARY после TUI, один юнит на обе
сессии (§1.1, §2.3); `autostart.sh` перезапускает его в каждой и останавливает
`clipmenud` в Wayland. WM в systemd-юнитах не перечисляют: действия — через
`wm.sh` (§4.3); `yay_update`, `firefox-bookmarks-backup`, `gigaam-dictate`
от WM не зависят. Сессионные скрипты — `${XDG_SESSION_TYPE:-x11}`,
`session-type.sh` — для юнитов (`loginctl` → `show-session`, фолбэки
`wayland-*`/`wm_x11_running`) и вне сессии; импорт env — §2.6.

### 2.9 Устройства ввода: трекбол (обязательно)

Цель — сохранить поведение X11-эталона `/etc/X11/xorg.conf.d/70-trackball.conf`
(кнопки, метод скролла, ускорение, lock, скорость); в X11-сессии его не трогать.
В Wayland глобального файла нет: правила живут в конфиге композитора —
qtile `wl_input_rules` (`config.py`), sway `input <identifier> { … }`,
Hyprland `hl.device({ name = "...", ... })` (`input.lua`), niri `input { … }`
в KDL (только по типу `trackball`; per-device match в 26.12 нет).

| X11 | Wayland / libinput |
|---|---|
| `ScrollMethod button` | `scroll_method on_button_down` |
| `ScrollButton 3` (Kensington) | `scroll_button 0x111` (BTN_RIGHT) |
| `ScrollButton 9` (Elecom/Orbit) | в шаблонах принят `279` (`0x117`/BTN_TASK); если мапится иначе — проверить `0x114` |
| `AccelSpeed 0.10` | `pointer_accel 0.10` (в Hyprland `sensitivity`, в Niri `accel-speed`) |
| `ScrollPixelDistance 25` | задать нельзя; аналог `scroll_factor 0.4` (live; 0.6 быстро); в Qtile Wayland 0.37.1 недоступно |
| `ScrollPixelDistance 30` (Elecom/Orbit) | задать нельзя — скролл чуть быстрее |
| `ScrollButtonLock` | sway `scroll_button_lock enabled`; hyprland `scroll_button_lock=true`; в qtile `InputConfig` нет |
| `ButtonMapping` | аналога в libinput нет; рабочий механизм — `evdev-remap` на уровне evdev |

Идентификатор: `vendor:product:name` (`qtile cmd-obj -o core -f get_inputs`,
`swaymsg -t get_inputs`, `hyprctl devices`). **Известный VID:PID — только
Kensington Expert (`1149:4128` / `047d:1020`)**; для Elecom Deft Pro, Elecom
Huge, Kensington Orbit Fusion, Logitech MX Ergo и Nordic 2.4G в
`sway/input.conf` и `hypr/input.lua` даны шаблоны с `VID:PID`/нормализованным
именем — заполнить по факту подключения, правила держать на устройство, не на
«мышь». `files/hwdb.d/70-mouse-remap.hwdb` и `files/evsieve/evsieve.example` —
неиспользуемые заготовки.

Дельты по WM (общие значения — из таблицы):

- **Sway** (`input.conf`): `input "1149:4128:Kensington_Expert_Mouse"` (live; у
  него в X11 `ScrollButtonLock` выключен, параметр не задан); остальные —
  шаблоны `VID:PID:Name_With_Underscores` (пробелы → `_`), раскомментировать
  после заполнения; где в X11 `ScrollButtonLock 1` → `scroll_button_lock enabled`;
- **Hyprland** (`input.lua`): имя в нижнем регистре, пробелы/запятые → `-`;
  `hl.device({ name = "kensington-expert-mouse", ... })` и для дубликата
  `-1` (от mirror); глобально `sensitivity=0`, `follow_mouse=1`,
  `cursor.no_warps=true` (клик по taskbar и фокус с клавиатуры не двигают
  курсор); `scroll_button_lock` и `scroll_factor` на уровне устройства
  поддерживаются; шаблоны для остальных — по `hyprctl devices`;
- **Niri** (`input.kdl`): `layout "us,ru"` с
  `grp:alt_shift_toggle,grp_led:scroll`, numlock,
  `focus-follows-mouse max-scroll-amount="0%"`; блок по типу `trackball` без
  `scroll-factor` (`mouse`/`touchpad` не влияют на `AxisSource::Continuous`);
  скорость — глобальным `window-rule { scroll-factor 0.4 }` в `appearance.kdl`;
- **Qtile Wayland 0.37.1**: в `InputConfig` (`libqtile/backend/wayland/inputs.py`)
  нет `scroll_factor`/`ScrollPixelDistance` — скорость скролла конфигом не
  настраивается (известный пробел); прочие указатели — `type:pointer` с `0x117`.

Демон `evdev-remap` (Python + `python-evdev`) решает задачу на уровне evdev, не
меняя `70-trackball.conf`. Установка (код, launcher, udev, группа
`evdev-remap`, `evdev-remap.service`) — по `~/tmp/archlinux/README.md`,
«Настройка трекбола»: нужны системная группа, `80-evdev-remap.rules` и
пользовательский юнит. Физический Kensington Expert захватывается через
`EVIOCGRAB`; uinput-mirror повторяет имя/VID/PID/bustype/version (отличается
`phys=evdev-remap:mirror`), поэтому правила WM и `MatchProduct` в X11
продолжают действовать. Отдельный `evdev-remap chord helper`
(`phys=evdev-remap:chord`) излучает только синтетический `BTN_RIGHT` (273).

Триггер ресайза — `Super+Ctrl+ЛКМ`: `BTN_LEFT` подавляется, на chord helper
уходит `BTN_RIGHT`, настоящие `Super+Ctrl` остаются нажатыми → WM видит
`Super+ПКМ` (свободный ресайз, не пропорциональный). `Shift`/`Alt`
отклоняются; правая кнопка остаётся кнопкой скролла. Бинды: Hyprland
`Super+CONTROL+mouse:273` (`keys.lua`), Qtile `Drag([mod, "control"],
"Button3", ...)` (`keys.py`), Sway/i3 `floating_modifier $mod`, Niri
`Mod+RMB`; Openbox хорды нет, но скролл через mirror работает. Остановка/падение
демона освобождает захват и виртуальные устройства.

Тесты: `python3 -m unittest discover -s ~/.config/evdev-remap/tests -v`.
Проверка: скролл назначенной кнопкой, ускорение и скорость скролла как в X11
(или зафиксировано ограничение WM), курсор не «улетает».

### 2.10 Переменные окружения (`~/.profile`)

Живой `~/.profile` (в репо — `files/profile`): список WM
`qtile|i3|openbox|sway|hyprland|niri` (добавлять новые); в Wayland
`XDG_CURRENT_DESKTOP` не перезаписывается, если задан (в т.ч. из
`DesktopNames` session-файла), иначе фолбэк —
`${XDG_SESSION_DESKTOP%%-wayland}`; `autostart.sh` импортирует его в
systemd/D-Bus (§2.6). `GDK_BACKEND` не задаётся; X11-ветки не
изменены; незакреплённый regex может матчить похожие имена DE.

- **Firefox:** с 121 сам выбирает Wayland — `MOZ_ENABLE_WAYLAND` не задаётся;
  **Qt:** `QT_QPA_PLATFORM=wayland` гарантирует native Wayland для Qt6;
  **Electron** (Obsidian): свой `ELECTRON_OZONE_PLATFORM_HINT` /
  `--ozone-platform-hint=auto`.
- **Cursor:** `XCURSOR_THEME=Vanilla-DMZ`, `XCURSOR_SIZE=24`; локальный оверлей
  `~/.local/share/icons/Vanilla-DMZ/` (30 alias-симлинков и `index.theme` с
  `Name=DMZ (White)` **без** `Inherits`: самонаследование даёт рекурсию/segfault
  `libxcb-cursor` в Qtile X11, а без оверлея Niri подменяет имена на Adwaita).

## 3. Существующие WM: что уникально

### 3.1 qtile (X11 и Wayland)

- Python, блоки: `config.py` (entry, hooks, screens), `common.py` (mod/alt,
  палитра, скрипты), `keys.py`, `groups.py` (группы, ScratchPad, layouts,
  floating), `bar.py` (виджеты и бар). Столы — группы `1: …`, ScratchPad вне
  нумерации; `W-1..0`/`W-S-1..0` —
  `lazy.group[name].toscreen()`/`lazy.window.togroup(name, switch_group=True)`;
  `A-C-Left/Right` (h/l) — `prev_group/next_group(skip_empty=True)`,
  `A-C-Down/Up` (j/k) — `move_prev_group`/`move_next_group` из `common.py`.
  IPC `qtile cmd-obj` — в `wm.sh` (меню/`workspaces.sh`, §2.3).
- `groups.py`: стек внутри Columns — жёлтые рамки
  `border_focus_stack=["#ffff00", "#ffff00"]`,
  `border_normal_stack=["#ffff0080", "#ffff0080"]` (исключение §2.4.1).
  Wayland: правила ввода, обои в `Screen`.
- Плавающие и каскад: `toggle_floating_uniform`, `toggle_floating_all_now` в
  `common.py` (§2.1.2, §2.1.3). Layout группы переживает float/unfloat без
  отдельного состояния раскладки (`W-w`/`next_layout` и Button1/3 `MyLayout`
  работают, пока все окна плавают; `W-e` без эффекта); правки кода Qtile для
  этого не требовалось. Хуки `client_managed`/`client_killed` →
  `cascade_client_managed`/`cascade_client_killed` (`common.py`) и
  `float_terminator_uniform` (Terminator) — канон §2.1.3; `_QTILE_SESSION` и
  Wayland `call_later(0.2)`; reload меняет токен (§7.3). `A-Tab` —
  `alt_tab_next` через `lazy.function` (§2.1.3).
- Бар (`bar.py`): бейдж WM (`widget.Image`, жёлтый SVG `#ffb52a`) вторым после
  меню; вместо нативного белого PNG `widget.CurrentLayout` — `MyLayout`
  (`widget.GenPollText`, `update_interval=0.5`,
  `qtile.current_layout.name` → `` U+F2D0 для `max`, иначе `` U+F0DB,
  жёлтый `fmt`, Button1 — `next_layout`, Button3 — `prev_layout`); трей
  (`StatusNotifier`/`Systray`) последний справа перед `Spacer(5)`,
  подчёркиваний нет. Индикатор `` — красный/жёлтый глиф `` через
  `MyGenPollText` без подчёркивания (§2.5.1), локальное состояние без
  подпроцесса (`cascade_active_now`).
- Громкость — `MyVolume` (`bar.py`) event-driven: постоянный daemon-поток
  `pactl subscribe` выставляет флаг, `update_interval=0.25` читает кэш;
  `volume.sh` по событию или раз в 2 с (страховка), без 10 форков/с.
  Клики: Button1 `volume.sh change`, Button3 mute, Button4/5 ±2 %;
  состояние на ядре qtile, переживает reload.
- Проверка: `qtile check -c <config>` — при отсутствии `mypy`/`stubtest`
  типовая проверка пропускается; reload перезагружает подмодули; IPC
  `qtile cmd-obj` дорог, минимизировать вызовы.

### 3.2 i3

- Разбит: `config` (entry: `$mod`, `$alt`, font, `floating_modifier`, include
  `~/.config/scripts/settings.sh` с `$workspace1..10`, остальные include, exec),
  `appearance.conf`, `keys.conf`, `apps.conf` (assign/for_window); режимы
  resize/gaps/мышь — в `keys.conf`.
- `apps.conf`: плавающие Terminator (`resize set 75 ppt 75 ppt, move position
  240 px 135 px`, §2.1.2), gnome-screenshot, gnome-calculator, pinentry
  (`^[Pp]inentry([-].*)?$`). `W-S-f` → `wm-floating.sh toggle-active i3`,
  клик `i3_float` → `wm-floating.sh toggle-all i3` (индикатор —
  `wm-cascade.sh bar-state polybar i3`), `W-C-o`/`W-C-f`, `W-S-/` и клик
  `wm_icon` → `wm-cheatsheet.sh`; слушатель `wm-cascade.sh listen i3` из
  `autostart.sh` (§2.1.3, §2.6).
- `W-w` (`keys.conf`) и клик `i3_layout` (`polybar/base.ini`) →
  `wm-floating.sh layout i3`: в тайле `i3-msg layout toggle tabbed split`
  (i3 4.25.1: `split` первым меняет ориентацию, как `W-e`), в каскаде —
  переключение сохранённого layout (`tabbed`↔`split`). Иконка —
  `~/.config/polybar/i3-layout.sh` (interval 1, у i3 нет IPC-события
  раскладки; в каскаде сначала `wm-floating.sh layout i3 state`), сигнал 10
  не шлётся; `W-e` не оборачивается.
- `$mod`/`$alt` в entry, `$workspace1..10` в `settings.sh` (include), не
  дублируются. `move-window.sh` в `~/.config/i3/` читает метки из
  `settings.sh` (НЕ из `config`), как и i3-ветка `wm.sh`; при переименовании
  обновить ссылки. Проверка: `i3 -C -c config`, IPC `i3-msg`.

### 3.3 openbox (только плавающий)

- `rc.xml` — entry + `<xi:include>` на `theme.xml`, `keyboard.xml`,
  `mouse.xml`, `applications.xml` (один элемент на файл, каждый фрагмент —
  XML с `xmlns`). Рамка 1 px (Arc-Dark-OSX, §2.1.1).
- 4 десктопа: `W-1..4` `GoToDesktop`, `W-S-1..4` `SendToDesktop`,
  `W-F1..F4` алиасы, `<follow>` не задан (Openbox следует за окном);
  `W-space` показать стол, `W-S-space` окно на 100 %, `W-S-arrows` половины.
- Нет tiling-бинов (`W-w`/`W-e`, `W-C-f`/`W-S-f`, `W-C-space`, `W-arrows`,
  `W-hjkl`, `A-C-h/l/j/k`), `W-m`/`W-S-m`, скретчпада и resize-режима —
  нормально для плавающего WM; `W-S-space` не resize-режим,
  `C-A-Left/Right` — `GoToDesktop`; новые `W-C-f`/`W-C-o` и каскадное
  состояние Openbox не затрагивают (§2.1.3).
- Терминалы: `W-Return` alacritty, `W-S-Return` `terminator -m`;
  `W-S-/` и клик `wm_icon` → `wm-cheatsheet.sh` (§2.5.1).
- `menu-maker.sh` (`mmaker` + `sed`) генерирует `menu.xml` вручную и перетирает
  ручные правки; автозапуск `openbox-autostart` + XDG-autostart (дубли гасят
  приложения). Проверка: `xmllint --noout --xinclude rc.xml`,
  `openbox --reconfigure`.

### 3.4 sway (Wayland)

Sway принят пользователем после живой сессии. Ограничения панели — §2.5
(кастомный taskbar вместо `wlr/taskbar`). Разбивка `~/.config/sway/`:

- `config` — `$mod`/`$alt`, `floating_modifier $mod`, `font pango:Sans 7`,
  include `settings.sh` и appearance/apps/keys/input, `xwayland enable`,
  `include /etc/sway/config.d/*`, `exec autostart.sh`, `exec setbg.sh`;
  блока `bar {}` нет (§2.6).
- `appearance.conf` — цвета §2.4, `default_border pixel 0`,
  `default_floating_border pixel 0`, `gaps inner 3`,
  `hide_edge_borders --i3 none` (скрывает заголовок tabbed/stacked с ОДНИМ
  окном; при 2+ заголовок виден). `$gray_alpha=#757575bf`,
  `$dark_gray_alpha=#222222bf` (25 % прозрачности): Sway понимает
  `#RRGGBBAA`, i3 — НЕТ, поэтому `i3/appearance.conf` без alpha.
  `W-w`/клик `custom/layout` — `layout.sh click sway` →
  `wm-floating.sh layout sway toggle` (в тайле `swaymsg layout toggle split
  tabbed`, в каскаде сохранённый layout; сигнал 10 сразу, глиф из
  `waybar/layout.sh`, в каскаде из `wm-floating.sh layout sway state`, §2.5);
  `W-e` не оборачивается, stacking — только `layout stacking`;
  столы — `custom/ws-*`, не нативные `sway/workspaces` (§2.5).
- `apps.conf` — assign/for_window `app_id` (native) + `class` (XWayland):
  pcmanfm, obsidian, firefox, vlc, transmission, VirtualBox, Gnome-boxes,
  Telegram, remmina, chrome, gvncviewer (`app_id` + `class`) и xfreerdp
  (только `class`) на стол 10 с `layout tabbed` (как в i3). Плавающие:
  terminator (`resize set 1440 px 810 px, move absolute position 240 px 135 px`,
  §2.1.2), org.gnome.Calculator, Gnome-screenshot, pinentry; `W-S-f` →
  `wm-floating.sh toggle-active sway`, клик `custom/float` →
  `wm-floating.sh toggle-all sway` (§2.5.1). В конце
  `for_window [app_id=".*"] urgent enable` и `[class=".*"] urgent enable` —
  аналог Qtile Wayland `make_urgent`: новое окно на неактивном столе urgent,
  сброс при фокусе (native Wayland urgency Sway не поддерживает по man).
- `keys.conf` — все `bindsym` с `--to-code`; `A-Tab` →
  `wm-cascade.sh focus-next sway`, zero-flash `opacity 0` до геометрии в
  слушателе (§2.1.3); `W-Pause` → `utils.sh lock` → `swaylock`;
  `W-S-/` и клик `custom/wm` → `wm-cheatsheet.sh` (§2.1, §2.5.1).
- `input.conf` — трекбол §2.9; `autostart.sh` —
  `scripts/autostart.sh sway` + `setsid wm-cascade.sh listen sway` (§2.1.3).
  Кастомные taskbar/wsbar и вотчеры — `~/.config/waybar/` (§2.5).

Проверка: `sway -C -c ~/.config/sway/config` (синтаксис; семантика команд
частично только live — `swaymsg`), include — §2.6. Портал —
`xdg-desktop-portal-wlr` с пакетным `sway-portals.conf` (`default=gtk`,
`ScreenCast/Screenshot=wlr`, `Inhibit=none`; `UseIn` содержит `sway`; свой
файл не создавался). Lock — `swaylock` (обои из кэша, фолбэк `-c 000000`).
Буфер — `clipboard.sh`/`cliphist` + `wl-copy`; `clip-mirror` Wayland-ветка,
`clipmenud` гейтится (§1.1, §2.8).

### 3.5 hyprland (Wayland)

Живая сессия принята пользователем. Конфиг только на Lua (`hyprland.conf` не
создаём): `~/.config/hypr/hyprland.lua` с `require` модулей `appearance`,
`input`, `workspaces`, `apps`, `keys`; все 89 `hl.bind` в `keys.lua` несут
русские `description` в opts (129 runtime-биндов в `hyprctl binds -j`);
`hl.on("hyprland.start")` зовёт `autostart.sh` и
`setbg.sh || swaybg -i WALLPAPER_DEFAULT -m fill` (лог
`/tmp/swaybg-hyprland.log`, §2.6). `layout-cycle.sh cycle|toggle-pair` меняет
режим стола и пишет `.pair`/`.layout`; `waybar/layout.sh icon hyprland`
читает active из `$XDG_RUNTIME_DIR/waybar-wsbar/state.json` (фолбэк
`hyprctl -j activeworkspace` + jq), тип стола — из `ws-$id.layout`, иначе
фолбэк по номеру: 1–4 non-max по `.pair` (`\uf0c9` niri, `\uf0db` tiling),
5–10 monocle `\uf2d0`.

Карта файлов (значения — в самих файлах; здесь только неочевидное):

- `appearance.lua`: blur/glow выключены на iGPU HD 610; анимации/fade off;
  `dim_inactive=true`, `dim_strength=0.20`, `rounding=5`, `shadow range=8`,
  `render_power=2`, `border_size=1`; `general.layout`/gaps — только фолбэк
  (`scrolling`, 3/3), реальные значения — в `hl.workspace_rule`;
  `dwindle.preserve_split=true`, `scrolling.fullscreen_on_one_column=true`,
  `groupbar.disable_when_only=true`, режим `master` не используется.
- `input.lua`: `resolve_binds_by_sym=false` (аналог sway `--to-code`, иначе
  бинды ломаются в русской раскладке), `follow_mouse=1`,
  `cursor.no_warps=true`; трекбол — §2.9.
- `workspaces.lua`: 10 non-persistent столов (в waybar только существующие),
  метки из `settings.sh`; 1–4 `scrolling`, 5–10 `monocle`; `hl.workspace_rule`
  задаёт layout+gaps и `default_name`; `W-w` — цикл пары, `W-S-w` —
  niri-max↔tiling-max (в monocle остаётся monocle), `W-e` — `group.toggle`;
  состояние `.pair`/`.layout`. Monocle определяется по
  `hl.get_active_workspace().tiled_layout == "monocle"`, не `general.layout`.
- `apps.lua`: `initial_class` (RE2) назначает столы 5/6/7/8/9/10 через
  `workspace = ws .. " silent"`; на столе 4 правил нет. Плавающие правила
  используют `class` (RE2), не `initial_class`: тот применяется слишком поздно
  на фокусном monocle-столе (float растягивался на экран). `float()`:
  terminator, gnome-screenshot, calculator, pinentry (`^[Pp]inentry([-].*)?$`),
  §2.1.2; `W-S-f` → `wm-floating.sh toggle-active hyprland` (через
  `hyprctl eval`), клик `` → `wm-floating.sh toggle-all hyprland`. Urgent
  определяет `wsbar.py`, `special:*` — не обычный стол. Превью ranger —
  `ueberzugpp-preview` (`class ^ueberzugpp_.*$`, float,
  `no_initial_focus/no_focus/no_follow_mouse/no_anim/no_dim`, `border_size=0`,
  `rounding=0`, `no_blur/no_shadow`), позиция — `hl.on("window.open")` →
  `hl.dsp.window.move({...})` относительно терминала (старые IPC-команды в
  Hyprland 0.57 Lua не исполняются). Каскад новых окон — `hl.on("window.open")`
  (`window.openLate`), `wm-cascade.sh hypr-open --append-only/--sync` (§2.1.3,
  §7.3); `luac -p` ловит только синтаксис, не тайминг API.
- `keys.lua`: канон §2.1; `W-C-o` fullscreen, `W-C-f` каскад, `A-Tab` условно
  (каскад → `cycle_next()` + `alter_zorder top`, иначе `cycle_next({tiled=true})`,
  §2.1.3), `W-Tab` rofi; `W-Up/Down` (`W-K/J`) — вкладки
  группы / цикл тайловых в monocle / направленный фокус (`hl.dsp.focus`),
  `movefocus_cycles_groupfirst=false`; `A-C-Left/Right` `m±1` в пределах
  монитора, `A-C-Down/Up` `workspaces.sh move-*`, перенос
  `hl.dsp.window.move` уводит фокус (`follow=true`); сабмап resize — 5 px,
  gaps читает `hl.get_config("general.gaps_in")`; `W-S-/` и клик `custom/wm`
  → `wm-cheatsheet.sh` (10 разделов через `-- @section:`, §2.5.1).

Панель/вотчеры — §2.5, скрипты — §2.3, приёмка — §7.2.

### 3.6 niri (Wayland)

Полноценный WM в матрице приёмки: сессия `Wayland • Niri • Waybar`,
версия 26.12 (§1). Конфиг разбит по блокам, как в sway/hyprland.

Точка входа `~/.config/niri/config.kdl` — только `include` на верхнем уровне
(позиционные, все включённые файлы следятся для live-reload),
`prefer-no-csd`, `hotkey-overlay { skip-at-startup; }`,
`xwayland-satellite` (для X11-приложений: terminator, rofi),
`spawn-sh-at-startup` на `autostart.sh` и `setbg.sh`. Панель стартует из
`autostart.sh` через `wm_bar_start`, не из конфига WM.

Файлы и их роль (значения — в самих файлах):

- `input.kdl` — `us,ru` с `grp:alt_shift_toggle,grp_led:scroll`, numlock,
  `focus-follows-mouse max-scroll-amount="0%"`, трекбол (§2.9).
- `appearance.kdl` — `layout gaps 3`, `center-focused-column "never"`,
  пресеты 1/3, 1/2, 2/3, `default-column-width 0.5`; focus-ring 1px,
  `border off`, `geometry-corner-radius 5`, `window-rule scroll-factor 0.4`,
  `open-maximized-to-edges false`; `animations off`, `blur off`; overview
  `backdrop-color #1a1d24` + `overview-zoom.kdl`; курсор `Vanilla-DMZ` 24.
  `tab-indicator`: `position top`, `width 5`, `length total-proportion=1.0`,
  `place-within-column true` (иначе полоса уходит за левый край), цвета §2.4.1.
- `workspaces.kdl` — 10 именованных persistent-столов: метки захардкожены в
  `layout_proto.NAMED_WORKSPACES` (синхронизируются с `settings.sh` вручную);
  вотчер генерирует файл атомарно на первой публикации/реконнекте/toggle,
  только при изменении; gaps по `modes.json` (дефолт 1–4 niri `gaps 3`,
  5–10 max `gaps 1`; фактические значения — в живом `workspaces.kdl`).
  Файл — рантайм-состояние, со слепком не синхронизируется. По одному
  объявлению на имя: Niri не объединяет multipart-секции из разных include.
  Безымянный #11 обязателен для overview и скрыт в wsbar.
- `apps.kdl` — `open-on-workspace` + `open-focused false` по карте §2.2:
  `false` перекрывает pre-map xdg-activation-токены Telegram/Chrome/Obsidian;
  на активном столе окно фокусирует вотчер, другой стол остаётся текущим с
  urgent от `wsbar.py`; `ueberzugpp` тоже `open-focused false`; плавающие
  terminator (`open-floating true`, `default-column-width { fixed 1440; }`,
  `default-window-height { fixed 810; }`,
  `default-floating-position x=240 y=109`, reserve 26 — §2.1.2),
  скриншот/калькулятор/pinentry (`^[Pp]inentry([-].*)?$`, естественный
  размер ~428×129, фиксированный не нужен), `ueberzugpp` (float, no-focus,
  radius 0, focus-ring off). `open-maximized` не использовать: полная ширина —
  от режима Max через вотчер, иначе окно становится exempt.
- `keys.kdl` — только явные бинды, дефолты Niri не наследуются (§2.1,
  `wm-keys.md`). `W-w` = `layout.sh click niri` (niri↔max),
  `W-S-w` = `layout.sh preset niri`, `W-e` =
  `toggle-column-tabbed-display`, `W-[`/`W-]` = consume/expel;
  `W-Space` — overview, `W-minus`/`W-equal` — зум только в обзоре
  (`repeat=false`), `W-C-arrows/hjkl` — ±5 логич. px (§2.1),
  `W-S-r` = `spawn-sh "niri msg action load-config-file"`, `W-C-r` =
  `layout_watch.py restart` (`repeat=false`), `W-C-o` = `fullscreen-window`,
  `W-C-f` = `wm-floating.sh toggle-all niri`; `A-Tab` — `cycle-window.sh next`,
  `W-S-/` → `wm-cheatsheet.sh`. Скретчпада, mousekeys, `W-C-space` нет.
- `overview-zoom.kdl` + `overview-zoom.sh` — сохранение масштаба обзора
  (рантайм-предпочтение, со слепком не синхронизируется); механика
  блокировки/бэкапа/отката — §2.3.
- `autostart.sh` — тонкая обёртка `scripts/autostart.sh niri`.

Скрипты Niri: в `~/.config/niri/` — `cycle-window.sh`, `focus-workspace.sh`,
`layout_proto.py`, `layout_model.py`, `layout_runtime.py`, `layout_watch.py`,
`layout_cascade.py`, `overview-zoom.sh`; в `~/.config/waybar/` — `zoom.sh`,
`layout.sh`. Разовые тесты после приёмки удаляются; модульные тесты —
`~/.config/evdev-remap/tests` и `~/.config/scripts/tests` (§7.1).

**Вотчер `layout_watch.py watch` (контракт; механика — `wm-niri-watch.md`
§1–7, живые проверки — `wm-niri-watch.md` §8 и `wm-cascade-check.md`
раздел Niri):** event-driven IPC, `ctl.sock` принимает toggle от
`layout.sh click niri`/`W-w`; режимы `niri`/`max` в `modes.json`,
`state.json` публикует `ready`, `pid`, `active_ws`, `active_mode`, `modes`,
`overview_open`, `columns`. Раскладка: в niri первое окно колонки → 1.0,
второе делит обе колонки по 0.5, дальше 0.5; в max при toggle → 1.0; ручная
правка (`W-S-w`, `W-C-*`, manual) не перезаписывается, закрытие возвращает
1.0 только если не manual; плавающие не участвуют. Компенсация
`open-focused false`, nudge/fix после float/unfloat и `set_outputs` с
сохранением фокуса (таймаут фикса 3 с), `workspaces.kdl` — выше;
координация с каскадом — §2.1.2, §2.1.3 и `wm-niri-watch.md` §6–7.
Сигналы: 12 (`custom/zoom`) — только при изменении `overview_open` после
успешной записи `state.json`; 10 (`custom/layout`) — `layout.sh`/`wsbar.py`.
Запуск `_wm_waybar_launch` (`flock`, `/tmp/niri-layout-watch.log`); `W-r`
вотчер не перезапускает (§2.5), `W-C-r` — `restart`: SIGTERM после проверки
`/proc/<pid>/cmdline`, ожидание `watch.lock`, detached `watch` + ожидание
`state.json`/`watch.pid` до 3 с (без сокета вотчер жив, но не ready).

Waybar (`config-niri`, include `base.jsonc`): дельты к канону (§2.5, §2.5.1) —
`custom/zoom` перед столами; `W-S-f` → `wm-floating.sh toggle-active niri`,
клик `` → `wm-floating.sh toggle-all niri` (`TOP_RESERVE=26`), индикатор —
`wm-cascade.sh bar-state waybar niri`; `custom/layout`:
`layout.sh icon niri` читает `state.json` (`ready` + живой `pid`, без
`niri msg`/jq) — `\uf0c9` niri, `\uf2d0` max; клик — `nc` в `ctl.sock`
с `{"cmd":"toggle"}`, сигнал 10 только при `{"Ok"...}`, фолбэк
`layout_watch.py toggle` лишь без `nc`. `custom/zoom` (`zoom.sh`) — красное
`NN%` только в обзоре; `overview-zoom.sh in|out|get` (±0.05) шлёт
`{"Action":{"LoadConfigFile":{}}}` через `nc` → `NIRI_SOCKET` (фолбэк
`niri msg`; гейт по `state.json` отвергнут из-за гонки; нативного zoom в
26.12 нет; сигнал 12 при реальной записи). Ограничения: waybar 0.16 (§2.5),
нет per-device input rules и `scroll-factor` в trackball-блоке, сабмапов/
скретчпада/мыши с клавиатуры; overview — вертикальный стек, не 2D-сетка;
blur/анимации выключены.

## 4. Алгоритм для новой WM

### 4.1 Пакеты — до конфигов

Канон установки — §0.1 (агент не устанавливает ничего, готовые команды
выполняет пользователь), зависимости — §2.3, версии — §1. Агент:
- проверяет уже установленное (`pacman -Q`), не предлагает лишнего;
- уточняет имена `pacman -Ss`/`pacman -Si`, AUR согласуются отдельно и
  сводятся к минимуму;
- делит «обязательно»/«опционально», объясняет каждый пункт, выдаёт точные
  команды и ждёт подтверждения перед правкой конфигов.

Минимальные категории: WM/композитор + session-файл (пакетный или наш в
`files/sessions/`, §1, §4.3), порталы (`xdg-desktop-portal` + backend),
polkit-агент, XWayland для X11-приложений (у niri — `xwayland-satellite`);
панель, уведомления, буфер, lock/idle, обои; `alacritty`, `terminator`,
`xdg-terminal-exec`; шрифты/иконки (Nerd Font), `qt5/6-wayland`.
Для niri: пакет `niri` из `extra`, `xwayland-satellite`, наш
`files/sessions/niri.desktop` копируется поверх пакетного (§1, §4.3);
`~/.local/share/icons/Vanilla-DMZ/` — локальный оверлей, не пакет (§2.10, §6).

### 4.2 Порядок работ

1. Определить backend (X11/Wayland) и таблицу:
   «каноническая фича → возможно / заменяется на X / невозможно».
2. Настроить устройства ввода — трекбол по §2.9 (в Wayland — в конфиге WM,
   X11-эталон не трогать).
3. Разбить конфиг по блокам: entry → appearance → keys → rules/apps →
   **bar** → session/startup. Бар: X11 — `<wm>.conf` к polybar; Wayland —
   waybar (дефолт для новой WM; исключение — qtile со встроенным баром) с той
   же палитрой и модулями (§2.5).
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
   `exec ~/.config/scripts/autostart.sh <wm>`; session-файл — пакетный или
   наш (§1), `sudo` не запускать (§0.1).
2. Реестр `wm.sh`: `WM_ORDER`, `WM_PROC`, `WM_BACKENDS` (нужен
   `wm_x11_running`); функции `wm_list`, `wm_supported`, `wm_name` (override
   `WM_NAME`), `wm_x11_running`, `wm_exit`, `wm_workspaces`,
   `wm_workspace_action`, `wm_set_wallpaper`, `wm_show_desktop`,
   `wm_bar_kind/start/restart/refresh_updates`, `_wm_waybar_config`
   (sway → `config-sway`, hyprland → `config-hyprland`, niri → `config-niri`).
3. Ветки по WM внутри этих функций (тела — в живом `wm.sh`). Образцы Wayland:
   hyprland — `WM_PROC=[hyprland]=Hyprland`, exit `hl.dsp.exit()`,
   workspace `hl.dsp.focus`/`hl.dsp.window.move`, общий `swaybg`,
   `_wm_waybar_launch` поднимает оба вотчера; niri — exit
   `niri msg action quit --skip-confirmation`, `wm_workspaces` из 10
   именованных `niri msg --json workspaces` (имя дословно),
   `focus-workspace|move-window-to-workspace`, общий `swaybg`,
   `_wm_waybar_launch` поднимает taskbar/wsbar и `layout_watch.py`, ждёт
   маркеры, затем waybar (бэкенды `TASKBAR_BACKEND`/`WSBAR_BACKEND`, §2.5).
   Новая WM: точка входа в `_wm_waybar_config` + y-offset в
   `menu.sh`/`calendar.sh`.
4. Панель: `updates.sh`/`vpn-singbox.sh` по `wm_bar_kind` (быстрый VPN-формат
   — `WAYLAND_DISPLAY`+`WM_NAME`+сокет, §2.3).
5. `workspaces.sh`, `setbg.sh`, `power.sh`, `utils.sh lock` не правятся;
   `autostart.sh` — общая Wayland-ветка + сброс порядка при `wm=qtile`;
   `session-type.sh` — комментарий. Аддитивно расширять `keyboard.sh`,
   `wm-floating.sh toggle-active` (`BACKENDS`: i3/sway/hyprland/niri; Qtile —
   `common.py`), `toggle-all` (`wm_floating/common.py`), `menu.sh`/
   `calendar.sh` (y-offset `0px` при `wm=sway|hyprland|niri`) — §2.3,
   §2.5, §2.6.
6. Клавиши — свои в `~/.config/<wm>/`, канон §2.1; `~/.profile` (§2.10) —
   единый список WM, Wayland-env без перезаписи `XDG_CURRENT_DESKTOP`.
7. systemd-юниты (`session-type.sh`, §2.8) и session-файл (+ `packages`, §1):
   где хватает `XDG_SESSION_TYPE`/`session-type.sh`, WM не перечислять;
   списки — в одном месте (`wm.sh`, `.profile`).
8. Дублей не создавать: навигация по столам — только `workspaces.sh`.
   Общие скрипты аддитивно; после правок — ревью/аудит, проверка дублей и
   мёртвого кода, живая приёмка (§7, §8). Docs — по фактам live-приёмки.

## 5. Замены для Wayland

| X11 | Wayland-аналог |
|---|---|
| picom | композитор WM (встроен) |
| polybar | waybar — дефолт для Wayland-WM (sway, hyprland, niri; исключение qtile — встроенный бар, §2.5) |
| dunst | работает и в Wayland через D-Bus; mako/swaync — опция |
| clipmenu | cliphist + wl-clipboard (`clipboard.sh`) |
| xdotool (мышь) | `hyprctl`/`ydotool` (ограниченно); `W-Home` не переносится |
| xkill (`C-A-Delete`) | `W-S-q` / `kill` в sway; закрытие средствами WM |
| kblock (`W-S-Pause`) | только X11; в Wayland не биндится |
| feh (обои) | swaybg через `setbg.sh` (sway, hyprland, niri, §2.6), обои qtile; `hyprpaper` — неиспользуемая альтернатива (не стоит) |
| xbindkeys | биндинги WM (`keys.conf`) |
| i3lock | swaylock: обои из кэша (PNG/JPEG напрямую) или `-c 000000`; `magick` для jpeg/webp — только X11-ветка i3lock (§2.3) |
| redshift | gammastep; `hyprsunset` — неиспользуемая альтернатива (не стоит) |
| xinput (мышь) | sway: `input <identifier>` (§2.9); niri: `input { trackball { … } }` (без per-device match); qtile: `wl_input_rules` |

## 6. Подводные камни

- Температура: гаммой владеет один клиент; смена — `gammastep -O <temp>`;
  hwmon-путь (`hwmon1`, §2.5) может смениться — сверить live.
- GUI через `pkexec`/root (`gufw` и др.) в Wayland не открывается: root теряет
  окружение и XWayland-auth; это не баг WM, firewall — через `ufw` CLI.
- **Индекс канонических pitfalls:** каскад/состояние/новые окна — §2.1.2,
  §2.1.3, §7.3 (`wm-cascade-check.md`); клавиши/`--to-code`/`x11_only` — §2.1,
  `wm-keys.md`; трекбол/скорость скролла — §2.9, §6.1; панель/Polybar
  `format-padding=0`/Qtile глиф без подчёркивания/waybar signal guard —
  §2.5, §2.5.1; Niri multipart `workspace`, `scroll-factor`, `spawn-sh`,
  `open-maximized`, `tab-indicator` — §2.9, §3.6; курсорный оверлей — §2.10;
  i3 include, openbox XInclude, `layout toggle`, `all-outputs`, rofi/y-offset,
  CSS, env, session-файл — §1, §2.1, §2.5, §2.9, §2.10, §3.2–§3.5, §4.3;
  шрифты/масштаб — §8.2; процесс — §8; изолированные прогоны, zero-flash
  Sway и запрет `pkill`/`killall` — §0.1, §2.1.3, §7.3, `wm-isolated-test.md`
  §1–§4.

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

Чекбоксы ниже — шаблон live-приёмки любой WM, не постфактум-отметки.
Базовый статус и доказательства — единая матрица §7.1; шаги приёмки каскада
и новых окон — `wm-cascade-check.md` (§1 Niri, §2 Hyprland, §3 Sway/i3,
§4 Qtile).

- [ ] другие сессии/WM не затронуты (qtile X11/Wayland, i3, openbox, sway,
      hyprland, niri); терминалы `W-Return`, `W-S-Return`, `W-C-Return`;
- [ ] меню `W-d` (X11), `W-a`, `W-S-a`, `W-Tab`, `W-grave`; календарь по клику
      на часы; lock: обои, снятие паролем; столы `W-1..0`, `W-S-1..0`,
      `W-x`, `W-S-x`;
- [ ] трекбол: скролл назначенной кнопкой, ускорение/скорость как в X11
      (или зафиксировано ограничение §2.9), курсор не «улетает»;
      `70-trackball.conf` не изменён;
- [ ] окна: фокус/перенос/размер, `W-S-space`, `W-C-space`, `A-Tab`;
      `W-S-f` — 75% по центру, клик `` — лесенка 75% с исключениями (§2.1.2);
      жёлтый бейдж вторым после меню, клик и `W-S-/` — шпаргалка (§2.5.1);
- [ ] `Print`/`W-Print`/`W-S-Print`, громкость, яркость, VPN, обновления;
      reload `W-S-r`, рестарт панели `W-r`, выход, меню питания (в
      sway/hyprland нет `W-C-r` restart; в niri `W-C-r` — рестарт вотчера);
- [ ] бар: модули, палитра, клики (столы/громкость/часы), трей (в Wayland —
      StatusNotifier/tray-модуль), X11-часть не сломана;
- [ ] автозапуск без дублей; session-файл стартует из LightDM и при повторном
      входе; в логах нет ошибок include/конфига.

### 7.1 Статус и доказательства по WM

Единство статуса: **базовый layout/каскад (`W-C-f`, `W-S-f`, клик ``) и
сохранение layout подтверждены пользователем вживую на всех пяти тайлинговых
WM** (Niri, Hyprland, Sway, Qtile, i3); Openbox — только плавающий.
**Долговечное состояние + перехват новых окон (§2.1.3) пользователем
live-приняты на Niri (два прогона PASSED) и Sway (zero-flash PASSED)**.
Изолированные эмпирические прогоны (`wm-isolated-test.md` §3) подтверждают
механику на Sway headless, i3/Qtile Xvfb и Niri во вложенном headless Sway;
для Hyprland 0.57.2 изоляция на этой машине невозможна (протоколы/аллокатор,
`wm-isolated-test.md` §3.5), живому фолбэку соответствует
`wm-isolated-test.md` §4. `A-Tab` в каскаде (фокус + подъём + wrap) пользователь
**live-проверил на всех пяти WM** (ранее реализованный путь); изолированные
эмпирические прогоны — на i3 (реальный Alt+Tab в Xvfb) и Niri (вложенный
headless Sway, 3 перекрывающихся окна, скриншот/стек; тайловый baseline
focus-only), Sway/Hyprland/Qtile покрыты регрессионными тестами. Живая приёмка
каскада и новых окон для i3, Hyprland и Qtile **остаётся ожидаемой**
(`wm-cascade-check.md`).

| WM | Статус (база / каскад+новые окна) | Живые доказательства | Статика / ограничения |
|---|---|---|---|
| qtile X11/Wayland | принят / офлайн (live ожидается) | кастомный `MyLayout`, бейдж/клики/шпаргалка, сохранение layout группы | headless X11 153, Wayland 127; `qtile check` (без mypy/stubtest типы пропускаются); §3.1, §2.9 |
| i3 | принят / пользовательская live **ожидается** (изолированный Xvfb PASS — не приёмка) | polybar клики/громкость, бейдж/шпаргалка, сохранение tabbed; в Xvfb — слушатель/обёртки/индикатор/перехват 3-го окна | headless 151; `i3 -C`; §3.2, `wm-cascade-check.md` §3 |
| Openbox | принят / не участвует | polybar клики/громкость, бейдж/шпаргалка | headless 108; XML; §3.3 |
| Sway | принят / **live PASSED** (zero-flash) | `sway -C`, `swaymsg`, taskbar MRU/overflow `+2`, urgent, сохранение tabbed, портал/lock/буфер/трекбол; каскад+новые окна: 1920×1080 → 1440×810@240,135, пиксельные проверки, toggle-off без залипшего скрытого окна, рестарт слушателя без релогина, вспышки нет («отлично») | headless 124; Sway 1.12: `opacity 0` ~87–166 мс от map; §3.4, §2.5 |
| Hyprland | принят / офлайн (live ожидается) | Help: человеческие подписи и секции сверены, 129 биндов | `luac -p` (только синтаксис), `hyprctl binds -j`; §3.5, §7.3 |
| Niri | принят / **live PASSED** (2 прогона) | `W-S-/`, Help, вотчер 18/18, viewport/zoom; правила раскладки, каскад, новые окна, `W-C-r`, parked/manual, смена режима, гонка toggle — live | `niri validate`; §3.6, `wm-niri-watch.md` §8, `wm-cascade-check.md` §1 |

Офлайн-база (единственный авторитетный счётчик): **185/185** (ранее 176/176;
+9 тестов zero-flash/прозрачности Sway в `test_cascade_listener.py`; патч
Sway-only, i3/Hyprland/Qtile/Niri не менялись) —
`test_cascade_state.py` 15, `test_floating_layout.py` 14,
`test_cascade_direction.py` 13, `test_cascade_listener.py` 28 +
`test_cascade_listener_ipc.py` 13 = listener 41 (с `listener_support.py` и
`fake_wmmsg.py`), `test_hypr_cascade.py` 24 + `test_hypr_alt_tab.py` 3 = 27,
`test_qtile_cascade.py` 27, `test_sway_focus_next.py` 4,
`test_niri_cascade_open.py` 29, `test_cascade_bar_state.py` 13,
`test_cli_wrappers.py` 2. Ранняя кросс-WM матрица 25/25;
`check.sh`/`lintlang`/`ruff`/`ty`/`py_compile`, `shellcheck`, `i3 -C`,
`sway -C`, `qtile check`, `niri validate`, `luac -p`, XML, JSONC,
`rofi -rasi-validate` — rc0; ревью ACCEPTED (единственный nit — импорт в
`test_qtile_cascade.py`).
Общие живые проверки: жёлтый бейдж вторым после меню, единый `W-S-f`
(75% по центру) и клик `` (диагональная лесенка 75%), своп кликов
громкости (левый — меню, правый — mute) во всех барах, включая polybar
i3/Openbox и waybar Niri; шпаргалка без пустых/сырых/PUA меток.

### 7.2 Уникальные доказательства

- **Sway:** бар 25 px, разделители/подчёркивания, `%S`, SNI-трей, без
  CSS-ошибок; `taskbar.py` — скрытые вкладки tabbed/stacking, MRU,
  11+ окон → `+2`, синглтон; `custom/ws-0..9` — urgent со сбросом при фокусе,
  клик по активному — на предыдущий; LightDM
  (`XDG_CURRENT_DESKTOP=sway`, `xdg-desktop-portal-wlr`), один `swaybg`,
  `swaylock`, `clip-mirror`/cliphist, трекбол по `swaymsg -t get_inputs`,
  `W-r`, `/tmp/waybar*.log` без ошибок, `clipboard.sh` на `W-c`.
- **Hyprland:** Lua-only конфиг, 89 `hl.bind` с русскими `description`,
  129 runtime-биндов (`has_description=true`), 10 глобальных секций
  (111 биндов) и 2 сабмапа (18 биндов); `--wm hyprland --format json` —
  129 человеческих подписей, фолбэк хелпера при расхождении проверен; без
  `HL.`/`function:`/hex/ref id/snake_case, латиница — только имена приложений.
- **Каскад `` (Sway/i3/Qtile):** Sway — tabbed сохраняется, `W-w` во время
  каскада переключает сохранённый layout и обновляет иконку; i3 — tabbed
  сохраняется, `W-w`/клик `i3_layout` переключают сохранённый layout, возврат
  в tabbed; Qtile — layout группы переживает float/unfloat, `W-w` и
  MyLayout Button1/3 работают при всех плавающих, `W-e` без эффекта.
  Офлайн — 14/14 `test_floating_layout.py` (i3 leaf, очистка при ошибке,
  excluded/fullscreen-сосед).
- **Niri:** режимы niri/max, правила 1/2/3 окна, ручные правки не
  перезаписываются, закрытие/плавающие/табы, overview с зумом, сигналы 12/10,
  `wsbar.py`/`taskbar.py` на `NIRI_SOCKET`, скрытый #11, трекбол/русская
  раскладка, `xwayland-satellite`; повторный прогон вотчера — 18/18 PASS +
  синтетика реконнекта/таймаутов/ctl; tile→floating→tile, 8×/0.18 с `W-S-f`,
  max↔niri; `pinentry-gtk` live `is_floating=true` (~428×129); два живых
  прогона каскада и новых окон. Точные замеры и доказательства —
  `wm-niri-watch.md` §8 и `wm-cascade-check.md` §1 (Niri).

### 7.3 Ограничения и откат

Панель/waybar 0.16 — §2.5; трекбол в Qtile Wayland — §2.9; iGPU HD 610 —
§3.5; вотчер/overview Niri — §3.6, `wm-niri-watch.md`; откат `taskbar.py`
(sway) — замена конфигов/стиля/`wm.sh` из git-истории слепка
`~/tmp/archlinux` (или бэкапа), остановка вотчера по `watch.pid`, удаление
`taskbar.py`, reload waybar → stock `wlr/taskbar`; непереносимые X11-фичи —
§5, §6.1. Ограничения каскада и новых окон (§2.1.3):

- Niri 26.12 не отдаёт `is_fullscreen` → best-effort; при ошибке каскада
  геометрия обработанных окон не откатывается;
- Hyprland: `hl.on("window.open")` (`openLate`) + inline dispatch и синк
  `_G.hypr_cascade` через `--append-only`/`--sync` без поллинга; `open_early`
  удалён (SEGV в `Layout::CSpace::resizeTarget`); окна без layout target
  (auto-grouped) вне гарантии; краткая вспышка tiling и отсутствие вспышки
  ждут живого retest (`Hyprland --verify-config` = config ok, но валидатор
  запускать только в изолированном env — `wm-isolated-test.md` §1; живой
  тайминг не замерен, state проверен только офлайн); `config.reloaded` требует
  `--sync`; append до eval → при ошибке eval Lua-глобал устарел; нет хука
  закрытия → stale id удаляются лениво (`rm` вручную при нуле пригодных окон);
- Qtile: `reload_config` меняет `_QTILE_SESSION` → state прошлого запуска
  игнорируется (кандидат в удаление при следующем клике каскада);
- Sway/i3: без работающего `wm-cascade.sh listen <wm>` (релогин после первого
  включения) новые окна не ловятся, но первый/второй клик `` работают по
  сохранённому состоянию; legacy-файлы без `version`/`session` читаются и
  при загрузке трактуются как `version=1`; каждая запись всегда штампует
  `version=1`, а `session` остаётся пустым только при отсутствии отпечатка
  сессии (для legacy-файла; иначе требуется явный токен); в Sway 1.12
  `window::new` предшествует первому commit → атомарное скрытие `opacity 0`
  на время commit + reapply (поллинг 5 мс, `SWAY_HIDE_MIN` 0.08 с,
  `SWAY_HIDE_DEADLINE` 0.6 с; live ~87–166 мс от map; §2.1.3). Путь i3 и
  код остальных трёх WM этим патчем не менялись.

Канон конфигов — §1–§6.

## 8. Уроки: добавление WM

Главная ошибка первого захода со sway — «готово» по статике без живой сверки с
эталоном i3/qtile; готовность определяется живой сессией (§8.1).

### 8.1 Готовность

Новая WM не готова, пока живая сессия не сравнена с эталоном по скриншотам,
замерам и поведению: реальные приложения (GTK, Qt, XWayland, native Wayland),
русская/английская раскладки, клавиши, rofi, панели, urgent,
плавающие/tabbed/stacking, трекбол. Статический паритет и ревью — не приёмка;
docs обновлять по фактам после live-прогона (§7).

### 8.2 Конкретные грабли

Правила, не дублирующиеся в разделах выше:
- Шрифты/масштаб X11 и Wayland: `font pango:Sans 7`, waybar 12 px, rofi 11,
  terminator 10; масштаб 1.0 в обеих сессиях, `WINIT_X11_SCALE_FACTOR` не
  задавать.
- Горячий путь панели (прямые IPC/сокеты, coalescing `recv`, per-slot запись
  и сигналы, debounce, `/proc`-скан, `slot-cat.sh` без `cat`/Python) —
  канон §2.5; мерить до/после, не меняя поведения.
- Сохранение tiling-layout и каскадного состояния — один модуль
  `scripts/wm_cascade/state.py`, приватные файлы и гейты (§2.1.2, §2.1.3),
  `layout`/`split` только из цепочки предков, `W-e` нативный.

### 8.3 Процесс

- Один адаптер `wm.sh`, аддитивные правки общих скриптов, независимое ревью
  и живая приёмка (§2.0, §2.3, §4.3, §7); X11-ветки и `70-trackball.conf`
  не переписывать (§2.9).
- **Проверка файлов:** `~/.config/opencode/scripts/check.sh FILE` на каждый
  изменённый файл из cwd проекта (`~/.config/scripts`, `~/.config/niri`,
  `~/.config/qtile`, `~/.config/docs`), не из `$HOME` с абсолютными hidden-
  `.config`-путями; `.md` идёт через `lintlang`. Чистить `__pycache__` и
  `.ruff_cache`. `luac -p` проверяет только синтаксис Lua, не тайминг
  Hyprland API (§3.5); `qtile check` без `mypy`/`stubtest` пропускает
  типовую проверку (§3.1).
- Аудит/поиск ссылок — по явному списку файлов/каталогов, не рекурсивным
  `grep -R` по всему `~/.config` (симлинки — риск зависания); разовые тесты
  после приёмки удалять (модульные — в `~/.config/evdev-remap/tests` и
  `~/.config/scripts/tests`, §3.6). Проверять `check.sh`, `-C`/валидаторы
  (`niri validate`, `i3 -C`, `sway -C`, `qtile check`, `luac -p`), скриншоты
  и замеры; слепок `~/tmp/archlinux` — только по явной команде (§1).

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
