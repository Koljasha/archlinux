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

- Arch Linux, LightDM; рабочие конфиги — в `~/.config`; `~/tmp/archlinux` —
  ручной слепок (ветка `master`), не менять без отдельной явной команды, после
  работы сообщить список изменённых файлов для переноса. Предыдущие сессии не
  удаляются, откат — по git-истории слепка; перед следующим шагом проверить
  живое окружение и обновить docs (§8.3).
- Версии/пакеты — живые (`pacman -Q`, документация); версионные ограничения:
  §2.1, §2.5, §2.9, §3.4–§3.6, §6.1.
- Сессии: `X11 • I3 • Polybar`, `X11 • Openbox • Polybar`,
  `X11 • Qtile • QtileBar`, `Wayland • Hyprland • Waybar`,
  `Wayland • Sway • Waybar`, `Wayland • Qtile • QtileBar` (скрыта),
  `Wayland • Niri • Waybar` (I3 заглавными, у Qtile суффикс QtileBar).
  Session-файлы — из `files/sessions/` слепка, `packages` копирует их в
  `/usr/share/xsessions/` и `/usr/share/wayland-sessions/`; стандарт полей:
  `Name`, `Comment`, `Exec`, `TryExec`, `Type=Application`, `DesktopNames=<wm>`.
  Наш `niri.desktop` намеренно кастомизирован (`Name=Wayland • Niri • Waybar`,
  русский `Comment`, `TryExec=niri-session`) против пакетного (`Name=Niri`,
  английский `Comment`, без `TryExec`); `Exec`/`DesktopNames=niri` совпадают,
  `pacman -Qkk niri` — изменён, копируется поверх после обновления пакета.
  `qtile-wayland.desktop` ставится сразу `.hide`, `i3-with-shmlog.desktop`
  переименовывается в `.hide`, `hyprland-uwsm.desktop` удаляет `packages`
  (обновление пакета `hyprland` возвращает файл — перезапустить `packages`
  или удалить вручную); пакетный `hyprland.desktop` использует
  `start-hyprland`/`DesktopNames=Hyprland`, бэдж `hyprland_badge-symbolic.svg`
  ставится из `files/badge/`.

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
  ловушка: `grow_amount=5` давал ~48 px); niri — ±5 логич. px (нативные единицы,
  `W-C-arrows/hjkl`, без сабмапов, рантайм-gaps нет); openbox — инкрементального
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
- `W-w` задан явным списком, порядок токенов важен; stacking выведен из цикла,
  доступен командой `layout stacking` (реализации — §3.2, §3.4, `wm-keys.md`).
  Канон адаптера — `waybar/layout.sh icon|click <wm>` (только
  hyprland|sway|niri), WM-логика — в конфиге WM. У i3/Sway `W-w` и клик иконки
  идут через `floating-layout.py <wm>`: в тайле — прежняя команда, при каскаде —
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
`margin-top/left/right = 1` и `border-radius: 5px` → резерв сверху **26 px**
(25 + 1; как margin 1 у bar в qtile); у i3 polybar — `radius = 5`,
`[global/wm] margin-top/bottom = 3` (`polybar/base.ini`). Окно начинается ниже
бара и отступает от боковых краёв; floating-окна можно двигать вплотную к краю.
Скругление рамок окон — у Hyprland (`decoration.rounding=5`) и Niri
(`geometry-corner-radius 5`); sway и i3 окна прямоугольные.

### 2.1.2 Единый floating toggle и геометрия Terminator

`W-S-f` (= Super+Shift+F) — только активное окно:
`~/.config/scripts/toggle-floating.py <wm>` для i3/sway/hyprland/niri
(аргумент необязателен — автоопределение WM); в Qtile — нативные
`toggle_floating_uniform_now`/`toggle_floating_uniform` в `common.py`.
Клик по виджету `` — все обычные окна текущего стола:
`~/.config/scripts/toggle-floating-all.py <wm>` для i3/sway/hyprland/niri
и `toggle_floating_all_now` в `qtile/common.py`.

- `W-S-f` (активное окно): тайловое → floating с 75% **полного** монитора по
  центру (на 1920×1080 — 1440×810 при x=240, y=135); плавающее → tiling;
- клик `` (первый): если на столе есть хотя бы одно неисключённое тайловое
  окно (в i3/Sway/Hyprland/Qtile — не fullscreen; у Niri флага fullscreen в IPC
  нет), все неисключённые окна стола (тайловые и уже плавающие) переходят в
  floating в центральной диагональной лесенке 75%:
  шаг пропорционален выводу (`dx=round(ow*60/1920)`,
  `dy=round(oh*60/1920)`; на 1920×1080 — 60×34 px), каскад центрирован
  относительно базы (`x0=base_x-((n-1)*dx)//2`, `y0=base_y-((n-1)*dy)//2`);
  при n=1 — база как у `W-S-f`, при n=2 — сдвиг ровно 60/34, при n=3 —
  среднее окно точно в базе; активное окно получает последний индекс
  (правый нижний) и остаётся активным и верхним; порядок остальных — по
  WM id/адресу;
- клик `` (второй): если неисключённых тайловых окон не осталось (все
  такие окна плавают), они все возвращаются в тайлинг. i3/Sway перед первым
  кликом сохраняют ближайший tiling-layout и базовую ориентацию split, после
  возврата выполняют `layout <сохранённый>` (включая `tabbed`/`stacked`/`splitv`;
  вложенная ориентация родителя отдельно не переприменяется);
  `W-w` или клик иконки во время каскада меняют сохранённый layout между
  tabbed и базовым split, иконка отражает его, а второй клик раскладывает окна
  в выбранный layout; `W-e` не оборачивается и остаётся нативным. У Qtile layout
  группы сохраняется между каскадом и возвратом без отдельного состояния:
  `W-w`/`next_layout` и Button1/3 `MyLayout` работают, пока все окна плавают,
  следующий `` раскладывает их в выбранный layout (в Columns внутреннее
  расположение может перестроиться, `W-e` при всех плавающих без визуального
  эффекта). У Hyprland (tiling layout) и Niri (scrolling/max) режим раскладки
  не меняется — меняется только состояние floating; прежние геометрия, порядок
  и активное окно из снимка не восстанавливаются;
- исключения (`pinentry*`, `gnome-calculator`/`org.gnome.Calculator`,
  `gnome-screenshot`/`org.gnome.Screenshot`, `flameshot`, `ueberzugpp_*`)
  не трогаются ни при одном из кликов; fullscreen-окна пропускаются в
  i3/Sway/Hyprland/Qtile. В Niri IPC (26.12) нет флага fullscreen → каскад
  best-effort: начальное `is_floating` сохраняется для каждого окна; при
  отказе любой команды откат восстанавливает floating/tiling (с ожиданием
  отложенных действий Niri) и фокус/активное окно, скрипт печатает ошибку
  и завершается с rc1. Геометрия уже обработанных окон каскада
  (размер/позиция) не откатывается: IPC не даёт исходных координат плавающих
  окон; при отказе до фазы геометрии ширина тайловых окон не менялась. Тайловое
  исключение в Niri при переключении через `toggle-floating.py` попадает в ту же ветку
  unfloat/нормализации и получает целевую ширину колонки `50%`/`100%`
  (→ 955 при 1920×1080 для `50%`), при необходимости выравнивается viewport,
  а не естественный размер; в остальных WM переключение нативное. Terminator —
  обычное окно, не исключение;
- `Ctrl` не участвует (в `W-S-f` входит `Shift`): `Super+Ctrl+ЛКМ` —
  отдельная хорда ресайза `evdev-remap` (§2.9).

Реализации (детали — в §3.x и живых конфигах): i3/sway — фокусный узел дерева +
`resize set … px`/`move absolute position` (Sway различает `con`/`floating_con`);
Qtile вычитает `2 * border` при `set_size_floating` (внешняя рамка остаётся 75%);
Hyprland — `hyprctl eval` с Lua-выражением; Niri — фиксированные px с
`TOP_RESERVE=26` относительно рабочей области (`x=240`, `y=109` = 135 от
монитора). px-правила рассчитаны на 1920×1080 (i3 при открытии — `75 ppt`,
move — px; Sway и Niri — px).

Защита от гонок: `wm_lock` держит эксклюзивный `flock` на
`$XDG_RUNTIME_DIR/toggle-floating-<wm>.lock` (фолбэк `/tmp/toggle-floating-<uid>`,
проверка владельца/прав, `O_NOFOLLOW`, `0600`) на весь цикл чтения состояния и
действий — частые `W-S-f`, `W-w` и клики `` не пересекаются.

Состояние раскладки i3/Sway при каскаде:
`$XDG_RUNTIME_DIR/toggle-floating-layout-<wm>-<ws_id>.json` (фолбэк
`/tmp/toggle-floating-<uid>/`, как у `wm_lock`; `ws_id` — id стола; `0600`,
проверка владельца/прав, `O_NOFOLLOW`, атомарная запись) с полями
`wm`, `ws_id`, `layout` (`tabbed|stacked|splith|splitv`), `split`
(`splith|splitv` — база переключения `W-w`), `ids` (участвующие con_id), `ts`.
Пишется перед первым кликом каскада (до
команд float) и удаляется при ошибке этого клика; при возврате в тайлинг
очищается в `finally` (при успехе и при ошибке команды). Листовые окна i3
имеют `layout: "splith"` (в Sway — `"none"`), поэтому `layout`/`split`
берутся только из цепочки предков, не из самого окна; excluded/fullscreen
при определении layout не участвуют.

В Niri floating→tiling перед toggle ширина плавающего выставляется в целевое
значение (`50%` при режиме niri и ≥2 колонках, иначе `100%`), после toggle
`set-window-width <target>` повторяется для тайловой колонки (конвертирует
`Fixed(px)` в `Proportion` → 955 при 1920×1080, без переполнения вывода); при
`50%` при необходимости выравнивается viewport. Переход tile→floating проверяет
`is_floating` (до 6×50 мс) перед 1440×810 и `move-floating-window`.
В `toggle-floating-all.py` Niri-каскад не может отфильтровать fullscreen (в IPC
26.12 нет такого поля), поэтому при отказе команды откат возвращает затронутые
окна к исходному `is_floating` (повторно с учётом отложенных действий),
восстанавливает фокус/порядок и падает с rc1; геометрия обработанных окон
остаётся каскадной. Оба клика выставляют маркер `cascade.marker` (TTL 5 с,
ограничен mtime+5 с, живой pid, права 0600, `O_NOFOLLOW`, уникальный `id` фазы,
мёртвый pid снимает маркер) в `$XDG_RUNTIME_DIR/niri-layout-watch/` и снимают
только свою фазу в `finally`: пока маркер активен, вотчер не отдаёт события
потока в модель и не выполняет outbox/таймеры, а буферизует сырые строки по
порядку (лимит 4096 строк, при переполнении — сброс в модель); при смене `id`
(включая отсутствие зазора между быстрыми кликами) сначала проигрывает буфер
прежней фазы отдельным батчем, затем буферизует новую; просыпается по таймеру
≤20 мс при каскаде (≤50 мс в простое) даже без новых событий и публикует
`cascade.ack` с `done_id` фазы. Обычный клик использует одно прямое
Unix-соединение `$NIRI_SOCKET`: запросы `"Windows"`/`"Workspaces"`/
`"FocusedWindow"`/`"FocusedOutput"` → `{"Ok":{...}}`, конвейер
`{"Action":{...}}` → `{"Ok":"Handled"}` (ошибка `{"Err":...}` → откат);
CLI-фолбэк только при недоступном сокете (или подменённом `niri` в PATH) и не
ждёт вотчер; только на пути отката фаза каскада
закрывается с ограниченным file-polling ожиданием ack (≤0.15 с, шаг 5 мс),
после чего открывается новая фаза для undo. Модель видит итог
каскада: parked-ширины и `50%`/parked manual (niri) или `FULL` (max) без
промежуточных resizes и лишнего viewport-нudge. Маркер общий для всех столов
(транзиентно, ≤5 с); ctl-toggle во время маркера ставится в очередь (до 4),
сохраняется при EOF EventStream/реконнекте и выполняется после проигрывания
буфера при готовой модели. При недоступном вотчере второй клик — фолбэк со
свежим `state.json` (без известного режима → `100%`), при известном `niri`
доля `50%` считается по всем тайловым колонкам стола, включая исключённые.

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
| sway | waybar 25 + margin 1 (резерв 26), radius 5 | `gaps inner 3`; outer 0; `default_border pixel 0`, `default_floating_border pixel 0` | отступ 3 px внутри доступной области ниже бара |
| hyprland | waybar 25 + margin 1 (резерв 26), radius 5 | `border_size=1` (#757575/#222222); monocle `gaps_out=1`, прочие `gaps_in=3`, `gaps_out={top=3,right=0,bottom=3,left=0}` | внешние gaps 3 px (monocle 1 px), между колонками 6 |
| i3 | polybar 25, radius 5, `[global/wm] margin-top/bottom=3` | `gaps inner 3`, `border pixel 0` | отступ 3 px + заданные polybar margins |
| niri | waybar 25 + margin 1 (резерв 26), radius 5 | `layout gaps 3`; niri → `gaps 3`, max → `gaps 1` (фактические значения — в `workspaces.kdl`, генерируемом из `modes.json`); focus-ring 1px, border off, rounding 5 | niri — колонки 1/2 экрана, max — полная ширина с gaps 1 |
| qtile X11/Wayland | бар `size=25`, `margin=(1,1,1,1)` | группы 1–4 `Columns(margin=3, border_width=1)`, 5–10 `Max(margin=1)` | Columns — 3 px вокруг окна, max — 1 px |
| Openbox | `<margins><top>5</top>` | inner gaps нет, рамка 1 px (Arc-Dark-OSX) | верхний margin 5 px, рамка 1 px |

Alacritty (`~/.config/alacritty/alacritty.toml`): `[window.padding] x=4 y=3`
глобально. При gaps 1 (Max) и gaps 3 (Niri) ширина полного окна отличается на
1–4 px; padding x=4 удерживает сетку 238 колонок, чтобы `W-w` с одним окном не
слал `SIGWINCH` и не скроллил текст.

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

Действия — через готовые скрипты (таблица ниже). Инлайн допустим только для
команд самого WM и запуска приложений. Новые скрипты и WM-ветки — по согласованию.

| Скрипт | Аргументы / поведение |
|---|---|
| `wm.sh` | source-only: реестр/детекция WM, команды WM и панели (§4.3), `wm_bar_restart` (W-r), `wm_workspaces` (§2.2) |
| `bar-restart.sh` | без аргументов: `wm_bar_restart`; W-r в i3/niri/openbox/sway/hyprland (в qtile — no-op, не биндится) |
| `settings.sh` | общие `$workspace1..10`, `WALLPAPER_DIR`, `WALLPAPER_DEFAULT`; include в i3/sway, парсится `wm.sh`/`setbg.sh`/`workspaces.lua`/`groups.py` (не source; метки Niri — `layout_proto.NAMED_WORKSPACES`) |
| `workspaces.sh` | `change\|move\|move-prev\|move-next`: меню или перенос окна на соседний стол с заворотом; через `wm.sh` |
| `menu.sh`, `calendar.sh` | rofi-dmenu, темы `menu.rasi`/`cal.rasi`; календарь (`cal`, ◀/▶) справа, обе сессии |
| `wm-cheatsheet.sh` (+ пакет `wm_cheatsheet/`: `__init__.py`, `__main__.py`, `i18n.py`, `labels.py`, `parsers.py`, `runtime.py`, `hypr.lua`) | `W-S-/` и клик по бейджу: `source wm.sh; wm_name`, flock+PID singleton, rofi-only тема; источник — живые конфиги/адаптеры, не `wm-keys.md` (см. §2.5.1) |
| `screenshot.sh` | `full\|region\|edit`; X11 `maim`, Wayland `grim`/`slurp`, правка `swappy` |
| `volume.sh` | без аргумента — один `wpctl get-volume @DEFAULT_AUDIO_SINK@` + парсинг в bash, фолбэк `pactl`; `change` — меню |
| `brightness.sh`, `power.sh`, `password.sh` | яркость: вывод/`change`/`temperature`; power: меню или `exit\|suspend\|reboot\|poweroff`; password: меню/`generate` (`openssl` + `wl-copy`/`xsel`) |
| `vpn-singbox.sh` | без аргумента — статус (один `systemctl is-active sing-box.service`); быстрый формат waybar по `WAYLAND_DISPLAY` + `WM_NAME` (`sway`→`SWAYSOCK`, `hyprland`→`HYPRLAND_INSTANCE_SIGNATURE`, `niri`→`NIRI_SOCKET`), иначе `wm_bar_kind`; `change` — toggle |
| `updates.sh` | формат по `wm_bar_kind`: polybar/waybar — статус / `change` — `terminator -x yay -Su --removemake --cleanafter`; qtile (в т.ч. `W-S-u` в `keys.py`) вызывает только `change`, без аргумента — пусто |
| `memory.sh` | `[compact]`: один awk по `/proc/meminfo` по формуле htop `Meter_humanUnit` (total=MemTotal, used=total−(MemFree+Buffers+Cached+SReclaimable)+Shmem, точность 2/1/0); `2.09 Gb•7.65 Gb` (polybar) / `2.09G•7.65G` (waybar interval 2, qtile `MyGenPollText` interval 2); не `MyMemory`/psutil |
| `shell.sh`, `mouse-utils.sh` | `alacritty\|terminator` (каталог из `/tmp/whereami` только если терминал запущен, иначе `$HOME`); `left_right\|scroll_button` |
| `utils.sh`, `kblock.py` | `picom\|lock\|desktop` (lock: обои из кэша, `i3lock`/`swaylock`; desktop — openbox); `kblock.py` — `XGrabKeyboard`, только X11 |
| `keyboard.sh` | `change` — смена раскладки; sway `xkb_switch_layout next`, hyprland `switchxkblayout <main> next`, niri `switch-layout next` (индикатор — `niri msg --json keyboard-layouts`, фолбэк LED `input4`), X11 `xkb-switch --next`; qtile Wayland — `qtile cmd-obj -o core -f set_keymap` (оба ключа в одном `-k`) + файл порядка `${XDG_RUNTIME_DIR:-/tmp}/qtile-keyboard-layout.order` (0600, `us,ru`/`ru,us`, иначе `us,ru`) и LED `input4`; сброс файла в `autostart.sh` при `wm=qtile` |
| `clipboard.sh`, `clip-mirror.sh` | Wayland `W-c`: `cliphist list` → rofi → `wl-copy` (в X11 `clipmenu`, скрипт rc0). CLIPBOARD→PRIMARY, один юнит на обе сессии: X11 `clipnotify`+`xclip`; Wayland `wl-paste --watch` → MIME из первой строки `timeout 1 wl-paste --list-types` (фолбэк `text/plain;charset=utf-8`), не `xdg-mime`; stale `WAYLAND_DISPLAY` → свежий живой `wayland-*` (`timeout 0.3 wl-paste --watch true`, rc=124) |
| `setbg.sh`, `firefox-bookmarks-backup.sh` | случайные обои (старт X11/sway/hyprland/niri и `W-C-b`; qtile W — `config.py`) или `default` из `settings.sh`; X11 `feh`, Wayland `wm_set_wallpaper`, кэш; закладки Firefox — rsync по таймеру |
| `session-type.sh`, `autostart.sh` | `x11\|wayland` через `loginctl` (фолбэки `wayland-*`/`wm_x11_running`) для systemd/вне сессии; `autostart.sh <wm>` проверяет `wm_supported`, экспортирует `WM_NAME`, зовёт `wm_bar_start` и `vnc-session.sh` (§2.6) |
| `vnc-session.sh` | без аргументов: `session-type.sh` → Wayland `wayvnc 0.0.0.0:5900`, X11 `x11vnc -auth guess -loop -forever -shared -rfbport 5900` (лог в кэше); дубли гасит `pgrep`. **Без аутентификации и слушает на всех интерфейсах (0.0.0.0)** — безопасность только за счёт firewall/доверенной LAN; для удалённого доступа привязать к localhost (`wayvnc 127.0.0.1:5900`, `x11vnc -localhost`) и/или добавить пароль/tunnel |
| `xbindkeys.sh` | X11-only, из autostart |
| `cycle-window.sh`, `focus-workspace.sh` | Niri: `A-Tab` (цикл по окнам активного стола) и `A-C-Left/Right` (h/l) по именованным столам, пропуск #11; jq, `timeout --kill-after=1 3`, `flock -w 2` (таймаут → rc0, без flock — без блокировки); helper `ueberzugpp_*` без учёта регистра; focus-workspace: быстрый путь при `active_window_id != null`, `windows` только при пустом результате |
| `overview-zoom.sh`, `overview-zoom.kdl` | Niri: `in\|out\|get`, масштаб ±0.05 в 0.25..0.75 только в обзоре; состояние/reload — `nc` → `NIRI_SOCKET`, фолбэк `niri msg`; один awk, `flock -w 2` только для `in\|out`, `cp -p` бэкап содержимого/прав; reload success = `nc` `"Ok"` без `"Err"` либо `niri msg action load-config-file` (rc0 без `Err`/`Error:`), при отказе атомарный откат без сигнала 12, stderr + exit 1 |
| `zoom.sh` | Waybar/Niri: печать `NN%` только в обзоре, иначе пусто; только отображение |
| `layout.sh` | Waybar-адаптер: `icon\|click <wm>` и `preset niri` (W-S-w); `icon sway` сначала читает сохранённый layout через `floating-layout.py sway state`, иначе — jq по дереву; `click sway` → `floating-layout.py sway toggle` + сигнал 10; `icon niri` читает `state.json` без `niri msg`/jq; `click niri` — `nc` → `ctl.sock`, сигнал 10 только при `{"Ok"...}`, фолбэк `layout_watch.py toggle` лишь без `nc` |
| `floating-layout.py` | `<i3\|sway> [toggle\|state]` (по умолчанию `toggle`): W-w и иконка раскладки; `toggle` в тайле — прежняя команда (`layout toggle split tabbed` / `tabbed split`), при каскаде — переключение сохранённого layout (`tabbed`↔`split`), без состояния — criteria по тайловому окну или rc1; `state` печатает сохранённый layout только для сфокусированного плавающего окна из каскада; общий `wm_lock` |
| `layout_watch.py` (+ `layout_proto.py`, `layout_model.py`, `layout_runtime.py`) | Niri: event-driven вотчер (event+control сокеты, `ctl.sock`), `state.json`/`modes.json`, перегенерация `workspaces.kdl`, фокус и viewport (§3.6; механика — `wm-niri-watch.md`) |
| `niri_ipc.py`, `hypr_ipc.py`, `sway_ipc.py` | Приватные модули `~/.config/waybar/`: снимки прямо по `NIRI_SOCKET`/`.socket.sock`/`SWAYSOCK`, события — `NiriStream`/socket2/`SwayEventStream` без дочерних CLI; фолбэки `niri msg`/`hyprctl -j`/`swaymsg` |
| `slot-cat.sh` | `kind N`: ровно 2 аргумента (иначе rc2); читает готовый JSON встроенным `read` без `cat`/лишних форков (hot-path — §2.5, §8.2) |
| `toggle-floating.py` | `[i3\|sway\|hyprland\|niri]` (автоопределение): `W-S-f`, только активное окно; `flock`, 75% полного монитора по центру, возврат в tiling (в Niri — с нормализацией ширины/viewport), исключения — без 75%-геометрии (естественный размер у уже плавающих/открытых плавающими; в Niri тайловое исключение проходит нормализацию `50%`/`100%`, §2.1.2) |
| `toggle-floating-all.py` (+ `wm_floating.py`) | `[i3\|sway\|hyprland\|niri]` (автоопределение): клик ``, все обычные окна текущего стола; общие константы/геометрия/`wm_lock`, детекция layout и состояние каскада в `wm_floating.py`; первый клик — центральная диагональная лесенка 75% (шаг 60×34 на 1920×1080, активное последним/сверху), второй — возврат всех неисключённых в tiling с восстановлением layout в i3/Sway; исключения не трогаются, fullscreen пропускается в i3/Sway/Hyprland/Qtile, у Niri best-effort с откатом floating/tiling и фокуса, без отката геометрии (§2.1.2) |

Рантайм-зависимости (ставятся `packages`): `rofi`, `cal`, `dmenu`, `magick`,
`swaylock`/`i3lock`, `feh`, `gammastep`/`redshift`, `clipnotify`/`xclip`/
`clipmenud`, `cliphist`/`wl-copy`/`wl-paste`, `grim`/`slurp`/`swappy`/`maim`,
`pactl`/`brightnessctl`/`wpctl`, `xdotool`/`wmctrl`/`jq`, `openssl`/`pass`/
`gpg`/`xsel`, `python`, `xdg-terminal-exec` (`~/.config/xdg-terminals.list` =
`terminator.desktop`). Desktop-записи с `Terminal=true` открываются в terminator
(75% по центру — §2.1.2), переопределение ranger — `alacritty --command ranger`.

Тип сессии: в сессионных скриптах — `${XDG_SESSION_TYPE:-x11}`; `session-type.sh`
— для systemd (`ExecCondition`) и вне сессии. Основной канал детекции WM —
`scripts/wm.sh` (`wm_name`; override `WM_NAME` для тестов), но уже есть
прямые исключения: `toggle-floating.py` (автоопределение по
`XDG_CURRENT_DESKTOP`/`WM_NAME`), `polybar/wm-icon.sh` (`WM_NAME`/`pgrep`) и
`waybar/layout.sh` с явным аргументом `<wm>`. Панель выбирается по
`wm_bar_kind`, а не по процессу панели; активный WM — первый по `WM_ORDER` (§4.3).

`move-window.sh` — в `~/.config/i3/`, не в `scripts/` (§3.2).

### 2.4 Палитра

Источник — `~/.config/colorschemes/palette.ini`, `[colors]`; цвета берутся только
оттуда, кроме явных исключений (§2.4.1). Роли: `gray #757575` — рамки/фокус,
`panel_gray #444444` — панель, `light_gray #f3f4f5` — стек, `yellow #ffb52a` —
статус/акценты/бейдж WM, `red #bd2c40` — меню/раскладка/язык/urgent,
`green #55aa55` — подчёркивание active, `light_blue #99d3ff` — часы/активное окно;
полный набор значений — в `palette.ini`. Исключение: `#666666` неактивного слота
taskbar задаётся в `~/.config/waybar/style.css` (§2.5).

polybar — `include-file`, qtile — `configparser`; i3 и waybar (GTK CSS) INI не
читают, поэтому цвета в `i3/appearance.conf` и `~/.config/waybar/style.css`
продублированы вручную (комментарий sync). Конфиг/высота/точки входа — §2.5.

### 2.4.1 Единый стиль (обязателен)

Все WM и панели — одна система: цвета только из `palette.ini` (§2.4), кроме
исключений: `#666666` (неактивный слот taskbar), `#ffff00`/`#ffff0080` (рамки
групп hyprland, стек qtile, индикатор вкладок niri — §3.1, §3.5, §3.6),
`#e5e9f0`/`#2b303b` (сегодня в `scripts/calendar.sh`). Одинаковые смыслы —
одинаковые иконки/акценты: меню и индикатор раскладки/языка — красный
`#bd2c40`, бейдж WM, глиф раскладки окон и `` — жёлтый `#ffb52a`,
разделители/подчёркивания — §2.5. Синхронизация: красный `U+F11C`
в waybar (`sway/language`, `hyprland/language`, `niri/language`, CSS `#language`),
polybar `[module/xkeyboard]` и qtile `bar.py`; без «своего стиля» в новой WM.

### 2.5 Панель

Панель — отдельный слой; точные списки модулей, JSON/CSS-значения и цвета — в
живых конфигах (`polybar/base.ini`, `polybar/<wm>.conf`, `waybar/base.jsonc`,
`config-sway|hyprland|niri`, `style.css`, `qtile/bar.py`; канон — §2.4).

- **Порядок модулей (смысл сохранять):** слева — меню, бейдж WM (второй,
  жёлтый), раскладка, ``, столы, режимы i3; центр — `polywins` (X11) /
  `custom/taskbar-0..9` (waybar); справа — `xkeyboard`/нативная раскладка,
  громкость, яркость, температура, память, диск, VPN, обновления, часы, трей
  (последний). У waybar перед столами `sway/mode`/`hyprland/submap`/
  `custom/zoom`; точные списки — в конфигах.
- **Клики (все бары):** столы — `workspaces.sh change|move`; `i3_layout`
  (polybar) и `custom/layout` (waybar) эмулируют W-w (в i3/Sway — через
  `floating-layout.py`, включая сохранённый layout во время каскада); громкость — левый
  `volume.sh change` (меню), правый mute, колесо ±2 % (в polybar action-теги
  внутри `format` перекрывают built-in левый mute; подтверждено по исходнику
  3.7.2 и живым кликом пользователя); часы — `calendar.sh`; память — htop;
  диск — `terminator -x ncdu`; `` и бейдж WM — §2.5.1. Пункт меню — двойной
  клик (rofi `MouseDPrimary`), календарь — одиночный левый.
- **X11 (polybar):** `polybar/base.ini` — палитра через `include-file`,
  `modules-center = polywins`, `modules-right` начинается с `xkeyboard`
  (красный `U+F11C`) и заканчивается `date_click`; трей — legacy в `[bar/base]`,
  `[module/tray]` нет, мёртвые модули закомментированы, `wm-restack` выключен;
  `polybar/<wm>.conf` — `inherit = bar/base` и `modules-left`. Запуск —
  `polybar.sh <wm>` через `wm_bar_start`; W-r — `wm_bar_restart`
  (`polybar-msg cmd restart`, фолбэк `polybar.sh <wm>`, plank не трогается);
  `set-configs.sh` подставляет интерфейсы в `base.ini`.
- **Новая X11 WM:** `<wm>.conf` + ветка `polybar.sh` + блок `wm.sh`
  (`wm_bar_kind/start/restart/refresh_updates`, §4.3). В `autostart.sh` новую
  X11 WM не добавлять; существующие ветки/исключения (qtile) уже есть. Если у
  WM свой бар (как у qtile) — выбрать один, не держать два.
- **Wayland: waybar** — дефолт для новых Wayland-WM (исключение — qtile с
  встроенным баром, §2.1). Канон: `~/.config/waybar/base.jsonc`, точки входа
  `config-sway`, `config-hyprland`, `config-niri`, общий `style.css` (§2.4):
  JSONC (`//`), GTK CSS (`/* */`), `height: 25`, `spacing: 0`,
  `fixed-center: false` (taskbar в свободном промежутке между группами),
  `margin-top/left/right: 1`, без анимаций/переходов.
  - раскладка event-driven, без polling: все три точки входа переопределяют
    `modules-right`, нативный модуль — красный `U+F11C` + `{shortDescription}`
    (waybar 0.16 — во всех трёх), `on-click` — `scripts/keyboard.sh change`,
    CSS `#language`;
  - нативные `sway/workspaces`, `hyprland/workspaces`, `niri/workspaces` и
    `niri/window` не используются: везде `custom/ws-0..9` (`wsbar.py`) и
    `custom/taskbar-0..9` (`taskbar.py`) через `slot-cat.sh`. В waybar 0.16
    `niri/layout`/`niri/overview` нет, а `niri/workspaces`/`niri/window` есть,
    но заменены кастомными (§3.6). Столы — только существующие, urgent, клик по
    активному — на предыдущий (в i3 такого нет); `tooltip: false`, без
    `tooltip-format`;
  - точки входа и сигналы: `custom/menu` → `menu.sh`; `custom/layout` →
    `layout.sh icon|click sway|hyprland|niri` (WM-логика в конфиге WM; Sway
    `split↔tabbed`, Hyprland `layout-cycle.sh cycle`, Niri §3.6);
    `custom/float` → `toggle-floating-all.py <wm>` (§2.5.1); `custom/workspaces` —
    левый `workspaces.sh change`, правый `move`; `sway/mode`/`hyprland/submap` —
    нативные; слоты taskbar — левый `taskbar.py click N`, средний/правый без
    действия; `pulseaudio` scroll-step 2; `temperature` — hwmon1
    (`coretemp.0/hwmon/hwmon1/temp1_input`), critical 80; `custom/memory` —
    `memory.sh compact`, жёлтый ``; `disk` — корневой раздел; `•` (U+2022) без
    пробелов — только в выводах памяти/диска (`memory.sh`, disk, `MyDF`, §2.3);
    `custom/singbox`/`custom/updates` — JSON (`escape: false`), классы
    `active|inactive`/`updates|no-updates`; singbox — быстрый формат (§2.3),
    updates + `signal: 8`, клик `change`; `clock` — `%S`; `tray` — SNI последний;
    интервалы/форматы — в `base.jsonc`. `signal: 10` (SIGRTMIN+10) у всех трёх
    точек входа шлют `layout-cycle.sh`/helper, `layout.sh click/preset` и
    `wsbar.py` при любом изменённом состоянии/слотах (включая смену активного
    стола); taskbar +10 не шлёт; `interval: 3600`, опроса раз в секунду нет;
  - CSS (точные значения — `~/.config/waybar/style.css`, канон §2.4):
    `window#waybar`, `border-radius: 5px`, шрифт 12 px; разделитель/подчёркивание
    — градиент (не `border`); жёлтая группа `#custom-layout`/`#custom-float`/
    `#custom-workspaces`/`#custom-wm`, красные только меню/язык/zoom; `#clock` и
    `#language` — `#99d3ff`; active — зелёная линия (у taskbar прозрачный фон);
    **`#custom-ws-N.urgent`** — фон `#bd2c40`, текст `#f3f4f5`;
    `#custom-taskbar-N` — `#666666` (исключение §2.4); пустые слоты скрыты; `* { border: none }`;
  - запуск (`wm_bar_start`, §2.6): параллельно detached `taskbar.py watch`
    (`/tmp/waybar-taskbar.log`) и `wsbar.py watch` (`/tmp/waybar-wsbar.log`),
    `flock` против дублей; `wm_bar_start` ждёт маркеры taskbar/wsbar до 5 с
    (100×0.05) и `layout_watch` до 1 с, затем поднимает waybar с
    `-c config-sway|config-hyprland|config-niri` (общий `style.css`).
    `SigCgt`-ожидание (`/proc/<pid>/status`, до ~1 с) — только у вотчеров
    перед сигналами своих слотов (+9/+11, +13..+22, +23..+30), чтобы свежий
    waybar не гибнул от сигналов с действием по умолчанию; `wsbar.py` ждёт +10
    в той же пачке `wait_for_handlers`, +8/+12 отдельно не ждутся.
    `wm_bar_refresh_updates` шлёт SIGRTMIN+8 (фолбэк — рестарт waybar);
    W-r — `wm_bar_restart`: убить waybar, ждать до 1 с, `_wm_waybar_launch`
    (без дубля, лог `/tmp/waybar.log`).

  Кастомные `taskbar.py` (Python 3 stdlib) и `wsbar.py` — общие для sway,
  hyprland и niri; причина — `all-outputs` и скрытые вкладки/«тихие» окна.
  Приватные IPC-модули `sway_ipc.py`, `hypr_ipc.py`, `niri_ipc.py`: снимки и
  события прямо по `SWAYSOCK` (i3-ipc + SUBSCRIBE),
  `.socket.sock`/`.socket2.sock` и `NIRI_SOCKET` (`NiriStream`), фолбэки
  `swaymsg`/`hyprctl -j`/`niri msg --json`, без дочерних CLI на событиях.
  Приоритет бэкенда: override `TASKBAR_BACKEND`/`WSBAR_BACKEND` (per-command env
  при запуске вотчеров в `wm.sh`, не экспортируется в шелл, §2.6) → `WM_NAME` →
  socket env; по умолчанию taskbar — sway, wsbar — hyprland. Hyprland не
  фильтрует `hidden`, исключает `special:*`, фокус и порядок по адресу окна.

  - модули: `custom/taskbar-0..9` → `slot-cat.sh taskbar N` (без Python/`cat` в
    горячем пути, rc2 при неверных аргументах; `taskbar.py render 99` — exit 2
    без traceback, `wsbar.py render 99` — пустой JSON/rc0), `on-click` →
    `taskbar.py click N`; слоты 0..7 → +23..+30, 8 → +9, 9 → +11;
    `custom/ws-0..9` → `slot-cat.sh wsbar N`, 0..9 → +13..+22; `return-type: json`,
    `escape: false`, `hide-empty-text: true`, `tooltip: false`, без `interval`;
  - состояние: `$XDG_RUNTIME_DIR/waybar-taskbar/` и `waybar-wsbar/` (0700,
    файлы 0600, фолбэк `$XDG_CACHE_HOME`), atomic write, симлинки отвергаются,
    `watch.pid` — после начального снимка. Синглтон `flock`, события
    `window`/`workspace`/`output`, debounce 10/5 мс; пачка `recv` → один
    снимок/сигнал, старт/EOF — все сигналы слотов, далее только изменённые;
    неизменившаяся пара state+слотов не пишется. Поиск waybar —
    `os.listdir('/proc')` + `st_uid`/`comm`; SIGTERM/SIGINT — уборка, EOF —
    очистка слотов и выход;
  - данные taskbar: Sway — все окна активного стола, включая скрытые
    tabbed/stacking и плавающие; исключаются `__i3_scratch`,
    `scratchpad_state != none`, `ueberzugpp_*` (превью ranger, §3.5); имя —
    `node.name` → title → app_id/class → «окно», до 20 кодпоинтов + `…`,
    Pango-escape; глиф — монохромный FontAwesome, фолбэк `\uf2d2`;
    Hyprland/Niri собирают окна иначе (`clients[]` / `niri msg --json windows`,
    свои `hidden`/`special:*` и helper-фильтр), контракт общий (§3.5, §3.6);
  - слоты/MRU: ≤10 — по одному окну в стабильном порядке, пустые скрыты; >10 —
    0..8 первые 9 окон, слот 9 `+N` (`overflow` + `active`, если фокус на
    скрытом окне). Клик по неактивному — фокус, по активному — предыдущее MRU
    стола (>1, иначе no-op); overflow — новейшее скрытое MRU / предыдущее.
    MRU — в памяти вотчера;
  - wsbar: только существующие столы (у hyprland non-persistent), имя дословно,
    активный важнее urgent; клик по активному — на предыдущий. Urgent: sway —
    `for_window ... urgent enable` (§3.4), сброс при фокусе; hyprland — новое
    окно на неактивном существующем столе помечает вотчер; клики/фокус у
    hyprland — `hyprctl`, `activewindow*` не берутся;
  - Niri: тот же контракт с бэкендом `NIRI_SOCKET` (§3.6); #11 и пустые
    неактивные столы скрыты, активный виден всегда (`snapshot_niri`).
  - откат (sway): старые config/style.css и `wm.sh` из git-истории слепка
    `~/tmp/archlinux` (или бэкапа), остановить вотчер по `watch.pid`, удалить
    `taskbar.py`, reload waybar → stock `wlr/taskbar`. Статус — §7.1–§7.3.

  Ограничения waybar 0.16 + taskbar.py/wsbar.py: 10 фиксированных слотов
  (`+N` при >10, скролла нет); монохромные глифы вместо иконок приложений;
  средний/правый клик не задействованы; MRU сбрасывается при рестарте вотчера.
- **Qtile (встроенный бар):** те же порядок/роли/клики (§2.4.1, §2.5.1);
  реализация — `qtile/bar.py` (§3.1). Нативного белого PNG `CurrentLayout` нет,
  подчёркиваний у виджетов нет.
- **Меню/календарь в Wayland** (`menu.sh`, `calendar.sh`): повторный клик по
  виджету закрывает rofi; sway, hyprland и niri → `y-offset: 0px` (Waybar через
  layer-shell уже учитывает высоту бара), qtile/i3/openbox → 25px из темы.
- **Трей:** polybar — legacy X11 system tray/XEmbed в `[bar/base]`, последний
  справа; qtile — `StatusNotifier` (Wayland, ядро qtile, extras не нужен) /
  `Systray` (X11), последний справа перед `Spacer(5)`; waybar — `tray` (SNI),
  последний справа (детали — §2.4.1, §3.1).

### 2.5.1 Виджет `` и бейдж WM

`` (U+F0C5) — четвёртый слева во всех тайлинговых барах (`menu` → бейдж WM →
раскладка → `` → столы), жёлтый `#ffb52a` с подчёркиванием, клик — каскад всех
обычных окон текущего стола; `W-S-f` по-прежнему только активное окно
(§2.1.2); в Openbox виджета нет. Рядом слева в i3 — `i3_layout` (§3.2) и
`i3_mode`. В i3/Sway при каскаде иконка раскладки (аналог W-w) показывает
сохранённый layout и переключает его кликом, а `` применяет его при возврате.

| Бар | `` | Бейдж WM (вторым после меню, `#ffb52a`, клик — шпаргалка) |
|---|---|---|
| polybar (i3/Openbox) | `i3_float` в `polybar/base.ini` → `toggle-floating-all.py i3 &` | `menu → wm_icon`, `wm_icon` → `polybar/wm-icon.sh`: глиф i3 `U+F35A`, Openbox — куб `U+F1B2`; SVG в текстовых модулях не рендерится; `format-foreground`/`format-underline` `${colors.yellow}`, `click-left = "~/.config/scripts/wm-cheatsheet.sh &"`; трей legacy последний справа |
| waybar (sway/hyprland/niri) | `custom/float` (`printf ''`) → `toggle-floating-all.py <wm>` | `custom/menu → custom/wm`, локальные жёлтые SVG `~/.config/waybar/icons/wm/<wm>_badge-symbolic.svg` (`#ffb52a`), `icon-size: 13`, `on-click` в `base.jsonc`: `~/.config/scripts/wm-cheatsheet.sh` (наследуется всеми тремя); трей последний справа |
| qtile (встроенный бар) | `widget.TextBox` → `toggle_floating_all_now` (`common.py`) | `menu → Sep → widget.Image` `~/.config/qtile/icons/wm/qtile_badge-symbolic.svg` (`#ffb52a`), `margin=6`, `mouse_callbacks` Button1 → spawn `expanduser("~/.config/scripts/wm-cheatsheet.sh")`; `Sep → MyLayout` (``/``, жёлтый); трей последний |

Ассеты лежат локально для своего бара, без смешивания; у Qtile подчёркивания
у бейджа нет (вместо нативного белого PNG `CurrentLayout` — `MyLayout` с жёлтым
глифом ``/``), в waybar `#custom-wm` входит в жёлтую группу с подчёркиванием,
в polybar `[module/wm_icon]` использует `${colors.yellow}`. Точные значения —
в живых конфигах (`style.css`, `base.ini`, `base.jsonc`, `bar.py`; §2.5, §3.1).

Клик по бейджу и `W-S-/` (§2.1, `wm-keys.md`) открывают
`~/.config/scripts/wm-cheatsheet.sh`: `source wm.sh; wm_name`, синглтон через
`flock`+PID (закрытие точным SIGTERM, проверка `/proc`, cleanup trap,
`PYTHONPATH=~/.config/scripts python3 -B -m wm_cheatsheet`); второй вызов,
Esc, Enter, клик вне закрывают rofi, Enter —
no-op (без копирования/выполнения). Только rofi: `-dmenu -i -no-custom
-markup-rows -theme ~/.config/rofi/cheatsheet.rasi` (тёмная палитра/шрифт из
`menu.rasi`/`cal.rasi`, `android_notification.rasi`, центр 72%×75%, одна
колонка, scrollbar), `-p "Клавиши <Title>: "`, `-mesg` с легендой
`<b>W</b>=Super ... <b>Esc</b> — закрыть`. Источник — живые конфиги/адаптеры,
не `wm-keys.md`: i3/sway (include/переменные/режимы), Niri `keys.kdl`,
Openbox `keyboard.xml`+`mouse.xml`, Qtile headless import `keys.py`
(Wayland-фильтр `x11_only`/KeyChord/мышь), Hyprland `hyprctl binds -j`
(modmask по `Keys.hpp`, сабмапы resize/gaps); подписи — `desc` в Qtile,
`description` из `hl.bind` opts в `~/.config/hypr/keys.lua`, комментарии
i3/sway (известный EN→RU в UI), словари команд с фолбэком; секции Hyprland —
маркеры `-- @section: <название>` в `keys.lua`: хелпер
`~/.config/scripts/wm_cheatsheet/hypr.lua` грузит `keys.lua` со stub `hl` и
отдаёт `[{section, description}]`; `wm_cheatsheet/runtime.py` сверяет порядок
и `description` списка с `hyprctl binds -j` (при расхождении/ошибке —
фолбэк `Клавиши`), сабмапы сохраняют `Режим ...`; адаптер
нормализует `HL.Dispatcher(...)`/`function:` и числовой LuaRef в `arg`
(человеческий русский фолбэк, без сырых идентификаторов);
PUA/Nerd-глифы вырезаются; режимы/сабмапы/мышь/хорды; Pango: ключи
`#99d3ff`, заголовки `#e5e9f0`, скроллбар `#4a5568`; CLI
`python3 -B -m wm_cheatsheet --wm|--format rofi|json` (PYTHONPATH
`~/.config/scripts`).

### 2.6 Автозапуск

`~/.config/scripts/autostart.sh <wm>`: `wm_supported`, `export WM_NAME`,
`wm_bar_start`; общие апплеты — polkit-gnome, `dunst`, `blueman-applet`.
X11: numlockx, `xset`, `xbindkeys.sh`, picom, `nm-applet`, `setbg.sh`, redshift,
restart `clipmenud`/`clip-mirror`. Wayland: `gammastep`, `wl-paste --watch cliphist
store`, restart `clip-mirror`, stop `clipmenud`, `nm-applet --indicator`.
В обеих ветвях — `vnc-session.sh` (**без аутентификации, слушает 0.0.0.0:5900**;
безопасность только за firewall/доверенной LAN, привязка к localhost
рекомендуется — §2.3). `pkill -x gammastep` — один раз до ветвления.

Импорт env в systemd --user (до рестартов буфера): X11 — `DISPLAY`,
`XAUTHORITY`, `XDG_CURRENT_DESKTOP`, `XDG_SESSION_TYPE`; Wayland —
`WAYLAND_DISPLAY`, `XDG_CURRENT_DESKTOP`, `XDG_SESSION_TYPE` (иначе stale
переменные прошлой сессии); sway дополнительно из
`/etc/sway/config.d/50-systemd-user.conf`. Проверять
`systemctl --user show-environment`. Пути/метки — `scripts/settings.sh`;
WM-обёртки — тонкие (`sway`, `hyprland` из `hl.on("hyprland.start")`, `niri` из
`spawn-sh-at-startup`). WM-исключения в общих скриптах: сброс порядка раскладки
при `wm=qtile`, `y-offset: 0px` в `menu.sh`/`calendar.sh` при
`wm=sway|hyprland|niri` (§2.3, §2.5). Новая WM — аргумент + `wm_bar_kind`/
`_wm_waybar_config` (§4.3); старые ветки не переписываются.

`wm.sh` передаёт `TASKBAR_BACKEND="$wm"`/`WSBAR_BACKEND="$wm"` только как
per-command env при запуске вотчеров (не экспортирует в шелл); выбор бэкенда и
запуск вотчеров — §2.5. `swayidle` не ставится; эффекты/анимации выключены
(§3.5, §3.6). Обои на старте: X11 — `setbg.sh`, qtile Wayland —
`common.startup_wallpaper()` в `config.py` (фолбэк `WALLPAPER_DEFAULT`),
sway и niri — `setbg.sh` (общий `swaybg` из `wm.sh`), hyprland —
`setbg.sh || swaybg -i WALLPAPER_DEFAULT -m fill` из `hyprland.lua` с логом
`/tmp/swaybg-hyprland.log` (§3.1, §3.4–§3.6); смена — `W-C-b` → `setbg.sh`.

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
`clip-mirror` — зеркало CLIPBOARD → PRIMARY для `Shift+Insert` после TUI: один
юнит на обе сессии, ветку выбирает скрипт по `session-type.sh`;
`autostart.sh` перезапускает его в каждой сессии и в Wayland останавливает
`clipmenud`. WM в systemd-юнитах не перечисляют: действия — через `wm.sh`
(§4.3); `yay_update`, `firefox-bookmarks-backup`, `gigaam-dictate` от WM не
зависят. Сессионные скрипты — `${XDG_SESSION_TYPE:-x11}`, `session-type.sh` —
для юнитов (`loginctl` → `show-session`, фолбэки `wayland-*`/`wm_x11_running`)
и вне сессии. Импорт env — §2.6 (`systemctl --user show-environment`).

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
| `ScrollPixelDistance 25` | задать нельзя; аналог `scroll_factor 0.4` (live; 0.6 быстро); в Qtile W 0.37.1 недоступно |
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
  floating), `bar.py` (виджеты и бар).
- Столы — группы `1: …`, ScratchPad вне нумерации; `W-1..0`/`W-S-1..0` —
  `lazy.group[name].toscreen()` / `lazy.window.togroup(name, switch_group=True)`
  в `keys.py`; `A-C-Left/Right` (h/l) —
  `lazy.screen.prev_group/next_group(skip_empty=True)`, `A-C-Down/Up` (j/k) —
  `move_prev_group`/`move_next_group` из `common.py`; IPC `qtile cmd-obj` —
  в `wm.sh` (меню/`workspaces.sh`, §2.3).
- `groups.py`: стек внутри Columns — жёлтые рамки `border_focus_stack=["#ffff00", "#ffff00"]`,
  `border_normal_stack=["#ffff0080", "#ffff0080"]` (исключение палитры, §2.4.1;
  как groupbar hyprland и tab-indicator niri).
- Wayland: правила ввода (раскладка, ускорение, кнопка скролла), обои в
  `Screen`.
- Плавающие окна: `toggle_floating_uniform` в `common.py` (75% полного
  монитора по центру с учётом внешней рамки, исключения — §2.1.2,
  клавиша `W-S-f`); клик `` (`toggle_floating_all_now`) раскладывает все
  обычные окна стола диагональной лесенкой 75% (§2.1.2); layout группы
  переживает float/unfloat без отдельного состояния раскладки, `W-w`
  (`lazy.next_layout()`) и MyLayout Button1/3 работают и пока все окна
  плавают, следующий `` раскладывает их в выбранный layout (Columns может
  перестроить внутреннее расположение; `W-e` при всех плавающих без
  визуального эффекта); правки кода Qtile для сохранения layout не требовалось.
  Хук `client_managed` `float_terminator_uniform` задаёт ту же геометрию новым
  окнам Terminator. Виджеты бара — §2.5.1.
- Громкость — `MyVolume` (`bar.py`) event-driven: один постоянный daemon-поток
  `pactl subscribe` выставляет флаг изменения, `update_interval=0.25` — только
  чтение кэша; `volume.sh` вызывается по событию или раз в 2 с (страховка),
  без 10 форков/с. Клики: Button1 — `volume.sh change`, Button3 —
  `pactl set-sink-mute 0 toggle`, Button4/5 — ±2 %. Состояние — на ядре qtile, переживает
  reload.
- Бар (`bar.py`): бейдж WM (`widget.Image`, жёлтый SVG `#ffb52a`) вторым после
  меню; вместо нативного белого PNG `widget.CurrentLayout` — `MyLayout`
  (`widget.GenPollText`, `update_interval=0.5`, `qtile.current_layout.name` →
  `` U+F2D0 для `max`, иначе `` U+F0DB, жёлтый `fmt`, Button1 —
  `next_layout`, Button3 — `prev_layout`); трей (`StatusNotifier`/`Systray`)
  последний справа перед `Spacer(5)`, подчёркиваний в Qtile нет.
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
  `W-S-f` → `toggle-floating.py i3`, клик `i3_float` → `toggle-floating-all.py i3`;
  `i3_layout` —
  динамический скрипт (§2.5.1); `W-S-/` и клик `wm_icon` → `wm-cheatsheet.sh`.
- `W-w` (`~/.config/i3/keys.conf`) и клик `i3_layout` в `polybar/base.ini`
  вызывают `floating-layout.py i3`: в тайле — `i3-msg layout toggle tabbed split`
  (i3 4.25.1: `split` первым меняет ориентацию, как `W-e`), при каскаде —
  переключение сохранённого layout (`tabbed`↔`split`); иконка динамическая
  (`~/.config/polybar/i3-layout.sh`, interval 1, опрос — у i3 нет IPC-события
  раскладки; во время каскада сначала берёт сохранённый layout через
  `floating-layout.py i3 state`), сигнал 10 не шлётся; `W-e` не оборачивается.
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
  `W-S-/` в `keyboard.xml` и клик `wm_icon` → `wm-cheatsheet.sh` (§2.5.1).
- `~/.config/openbox/menu-maker.sh` генерирует `~/.config/openbox/menu.xml`
  (`mmaker` + добавления через `sed`), вызывается вручную; ручные правки
  `menu.xml` перетираются при запуске скрипта.
- Автозапуск: `openbox-autostart` умеет `autostart.sh`; XDG-autostart
  (`/etc/xdg/autostart`) тоже срабатывает, дубли гасятся приложениями.
- Проверка: `xmllint --noout --xinclude rc.xml`; `openbox --reconfigure`.

### 3.4 sway (Wayland)

Sway принят пользователем после живой сессии. Ограничения панели — §2.5
(кастомный taskbar вместо `wlr/taskbar`).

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
  `W-w` и клик `custom/layout` — `layout.sh click sway` →
  `floating-layout.py sway toggle`: в тайле — `swaymsg layout toggle split tabbed`
  (sway 1.12), при каскаде — переключение сохранённого layout (`tabbed`↔`split`);
  сигнал 10 сразу, глиф от `waybar/layout.sh` (при каскаде — из
  `floating-layout.py sway state`, §2.5); `W-e` не оборачивается; stacking —
  только `layout stacking`;
  столы — кастомные `custom/ws-*`, а не нативные `sway/workspaces` (§2.5);
- `apps.conf` — пары assign/for_window `app_id` (native Wayland) + `class`
  (XWayland): pcmanfm, obsidian, firefox, vlc, transmission, VirtualBox,
  Gnome-boxes, Telegram, remmina, chrome, gvncviewer (`app_id="gvncviewer"` +
  `class="Gvncviewer"`) и xfreerdp (только `class`) — оба на стол 10 —
  `layout tabbed` сохранён (вариант B, как в i3), поэтому окна открываются в
  tabbed, но с одним окном без шапки.
  Плавающие: terminator (`app_id` + `class`, `resize set 1440 px 810 px,
  move absolute position 240 px 135 px`, §2.1.2), org.gnome.Calculator
  (`app_id` + `class`), Gnome-screenshot (только `class="Gnome-screenshot"`),
  pinentry (`^[Pp]inentry([-].*)?$`, `app_id` + `class`). `W-S-f` →
  `toggle-floating.py sway`, клик `custom/float` → `toggle-floating-all.py sway`.
  В конце `for_window [app_id=".*"] urgent enable`
  и `[class=".*"] urgent enable` — аналог Qtile W `make_urgent`: новое окно на
  неактивном столе получает urgent, Sway сбрасывает его при фокусе. Работает и
  для native Wayland Transmission, и для XWayland VLC. Sway не поддерживает
  native Wayland urgency (по man), но `for_window` помечает все новые окна;
- `keys.conf` — все `bindsym` с `--to-code`; канон, нативные `prev_on_output`,
  `workspaces.sh move-*`, явный `W-w`, `W-C-f`/`W-S-f` и X11-only-исключения —
  §2.1; панель/меню — §2.5; `W-Pause` → `utils.sh lock` → `swaylock`;
  `W-S-/` и клик `custom/wm` (из `base.jsonc`) → `wm-cheatsheet.sh` (§2.5.1);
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
создаём): `~/.config/hypr/hyprland.lua` с `require` модулей `appearance`,
`input`, `workspaces`, `apps`, `keys`; все 88 `hl.bind` в `keys.lua` несут
русские `description` в opts (128 runtime-биндов в `hyprctl binds -j`);
`hl.on("hyprland.start")` зовёт
`autostart.sh` и `setbg.sh || swaybg -i WALLPAPER_DEFAULT -m fill` (лог
`/tmp/swaybg-hyprland.log`, §2.6). `layout-cycle.sh cycle|toggle-pair` меняет
режим стола и пишет `.pair`/`.layout`; `waybar/layout.sh icon hyprland` читает
active из `$XDG_RUNTIME_DIR/waybar-wsbar/state.json` (фолбэк `hyprctl -j
activeworkspace` + jq), тип стола — из `ws-$id.layout`, а при его отсутствии —
фолбэк по номеру: 1–4 non-max по `.pair` (`\uf0c9` niri, `\uf0db` tiling),
5–10 monocle `\uf2d0`.

Карта файлов (значения — в самих файлах; здесь только неочевидное):

- `appearance.lua`: blur/glow выключены на iGPU HD 610; анимации/fade отключены;
  `dim_inactive=true`, `dim_strength=0.20`, `rounding=5`, `shadow range=8`,
  `render_power=2`, `border_size=1`; `general.layout`/gaps — только фолбэк
  (`scrolling`, 3/3), реальные значения — в `hl.workspace_rule` на каждый стол;
  `dwindle.preserve_split=true`, `scrolling.fullscreen_on_one_column=true`,
  `groupbar.disable_when_only=true`, режим `master` не используется;
- `input.lua`: `resolve_binds_by_sym=false` (аналог sway `--to-code`, иначе
  бинды ломаются в русской раскладке), `follow_mouse=1`,
  `cursor.no_warps=true`; трекбол — §2.9;
- `workspaces.lua`: 10 не-persistent столов (в waybar только существующие),
  метки из `settings.sh`; 1–4 `scrolling`, 5–10 `monocle`, пара niri-max.
  `hl.workspace_rule` задаёт layout+gaps и `default_name`; `W-w` — цикл пары,
  `W-S-w` — niri-max↔tiling-max (в monocle остаётся monocle), `W-e` —
  `group.toggle`; состояние `.pair`/`.layout`. Monocle — по
  `hl.get_active_workspace().tiled_layout == "monocle"`, не по `general.layout`;
- `apps.lua`: `initial_class` (RE2) назначает столы 5/6/7/8/9/10 через
  `workspace = ws .. " silent"`; на столе 4 правил нет. Плавающие правила
  используют `class` (RE2), а не `initial_class`: тот применяется слишком
  поздно на фокусном monocle-столе, и float растягивался на весь экран.
  `float()`: terminator, gnome-screenshot, calculator, pinentry
  (`^[Pp]inentry([-].*)?$`), §2.1.2; `W-S-f` →
  `toggle-floating.py hyprland` (через `hyprctl eval`), клик `` →
  `toggle-floating-all.py hyprland`. Urgent определяет
  `wsbar.py`, `special:*` — не обычный стол. Превью ranger —
  `ueberzugpp-preview` (class `^ueberzugpp_.*$`, float,
  `no_initial_focus/no_focus/no_follow_mouse/no_anim/no_dim`, `border_size=0`,
  `rounding=0`, `no_blur/no_shadow`), позиция — `hl.on("window.open")` →
  `hl.dsp.window.move({...})` относительно активного терминала: старые IPC-
  команды ueberzugpp в Hyprland 0.57 Lua не исполняются. Плагин
  `clear_preview.py` (хук `execute.before`) перед внешним приложением снимает
  превью на ~1.5 с, чтобы float не оставался поверх (фильтр слотов — §2.5);
- `keys.lua`: канон §2.1; `A-Tab` — `cycle_next({tiled=true})`, `W-Tab` — rofi
  chooser; `W-Up/Down` (`W-K/J`) — 3 ветви: в группе prev/next вкладок,
  в monocle цикл тайловых окон (`cycle_next({tiled=true})`), иначе направленный
  фокус (`hl.dsp.focus`); `movefocus_cycles_groupfirst=false`; `A-C-Left/Right` — `m±1` в пределах
  монитора, `A-C-Down/Up` — `workspaces.sh move-*`; перенос
  `hl.dsp.window.move` уводит фокус (`follow=true`). Сабмап resize — шаги 5 px,
  сабмап gaps читает `hl.get_config("general.gaps_in")` (CssGap);
  `W-S-/` и клик `custom/wm` → `wm-cheatsheet.sh` (§2.5.1); секции шпаргалки —
  маркеры `-- @section: <название>` (10 разделов, §2.5.1).

Панель/вотчеры — §2.5, скрипты — §2.3, приёмка — §7.2.

### 3.6 niri (Wayland)

Полноценный WM в матрице приёмки: сессия `Wayland • Niri • Waybar`. Конфиг
разбит по блокам, как в sway/hyprland. Версионные ограничения — Niri 26.12.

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
  реконнекте и toggle, только при изменении; gaps по режимам `modes.json`
  (дефолт 1–4 niri → `gaps 3`, 5–10 max → `gaps 1`; фактические значения — в
  живом `workspaces.kdl`). Файл — рантайм-состояние (как `overview-zoom.kdl`),
  с слепком не синхронизируется. По одному объявлению на имя: Niri не
  объединяет multipart-секции из разных include, дубли дают неверный layout.
  Безымянный #11 обязателен для overview и скрыт в wsbar.
- `apps.kdl` — `open-on-workspace` + `open-focused false` по карте §2.2:
  `false` перекрывает pre-map xdg-activation-токены Telegram/Chrome/Obsidian и
  не даёт Niri фокусировать новое окно; на активном столе его фокусирует вотчер
  (ниже), другой стол остаётся текущим с urgent от `wsbar.py`; `open-focused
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
не держим; исключения — модульные тесты `evdev-remap` в
`~/.config/evdev-remap/tests` и тесты floating-layout в
`~/.config/scripts/tests` (`test_floating_layout.py`, `fake_wmmsg.py`).

Клавиши и раскладка: вместо сабмапов — нативные действия. `W-w` =
`layout.sh click niri` (переключение режима niri↔max), `W-S-w` =
`layout.sh preset niri` (`switch-preset-column-width`), `W-e` =
`toggle-column-tabbed-display`, `W-[`/`W-]` = consume/expel (бывшие
`W-comma`/`W-period` убраны). `W-Space` — overview, `W-minus`/`W-equal` — зум
только при открытом обзоре с `repeat=false` (без автоповтора при удержании),
`W-C-arrows/hjkl` — `set-column-width`/
`set-window-height` ±5 логич. px (§2.1). `W-S-r` = `spawn-sh "niri msg action
load-config-file"` (прямое действие в keybind невалидно, авто-reload файлов
тоже работает), `W-C-r` = `layout_watch.py restart` (перезапуск вотчера,
`repeat=false`). `A-S-Tab` нет (конфликт XKB), `A-Tab` — `cycle-window.sh next`,
`W-S-/` → `wm-cheatsheet.sh` (§2.5.1).
Скретчпада, mousekeys и `W-C-space` (рантайм-gaps) нет.

Вотчер `layout_watch.py watch` (event-driven IPC, event+control сокеты,
`ctl.sock` принимает toggle от `layout.sh click niri`/`W-w`) держит контракт:

- режимы `niri`/`max` персистятся в `modes.json` по стабильному ключу
  имени/idx (дефолт 1–4 niri, 5–10 max); `state.json` публикует `ready`, `pid`,
  `active_ws`, `active_mode`, `modes`, `overview_open`, `columns`; таймауты
  `action`/`focus` 1 с, `outputs` 2 с, `config` 3 с, таймаут фикса 3 с
  (`VIEWPORT_FIX_TIMEOUT`: применить взведённый или снять неподтверждённый);
- раскладка: в niri первое окно колонки → 1.0 (auto-full), второе делит обе
  колонки по 0.5, дальше 0.5; в max все при toggle → 1.0; ручная правка
  (`W-S-w`, `W-C-*`, manual) не перезаписывается, закрытие возвращает 1.0 только
  если не manual; плавающие не участвуют; overview — из `OverviewOpenedOrClosed`;
- фокус/viewport: компенсация `open-focused false` — по правилу `apps.kdl`
  выше; nudge/fix после
  float/unfloat и `set_outputs` с сохранением фокуса, `ConfigLoaded` и 3 с
  таймаутом; `workspaces.kdl` — по правилам выше;
- координация с каскадом: маркер
  `$XDG_RUNTIME_DIR/niri-layout-watch/cascade.marker` (TTL 5 с от mtime и
  `expires`, живой pid, права 0600, `O_NOFOLLOW`, уникальный `id` фазы, снимается
  в `finally` только своей фазы) выставляется на оба клика и на rollback-фазу;
  пока он активен, вотчер буферизует сырые события EventStream (≤4096 строк, при
  переполнении — сброс), не кормит модель и не выполняет outbox/таймеры, а
  ctl-toggle ставит в очередь; на смене `id`/снятии/истечении буфер предыдущей
  фазы проигрывается отдельным батчем, таймер будит цикл ≤20 мс при каскаде
  (≤50 мс в простое), ack фазы
  публикуется в `cascade.ack`; отложенные toggle переживают EOF/реконнект;
- сигналы: 12 (`custom/zoom`) — **только при изменении `overview_open` после
  успешной записи `state.json`**; 10 (`custom/layout`) — `layout.sh click/preset`
  и `wsbar.py`.

Механика (токены `inflight`/`drop_ws`, `MOVE_*`, `_ws_settled`, `fail_action`/
`recover_ws`, `state_retry_at`, устойчивость `ctl.sock`, fullscreen, откат reload)
— `wm-niri-watch.md` и живой код
`layout_watch.py`/`layout_model.py`/`layout_runtime.py`. Запуск —
`_wm_waybar_launch` (`wm.sh`), `flock` против дублей, лог
`/tmp/niri-layout-watch.log`; `W-r` вотчер не перезапускает (§2.5), а `W-C-r`
вызывает `restart`: SIGTERM старому pid после проверки `/proc/<pid>/cmdline`,
ожидание выхода/снятия `watch.lock`, затем detached `watch` с ожиданием
`state.json`/`watch.pid` до 3 с (без Niri-сокета вотчер жив, но не ready).
Живые проверки правил раскладки, каскада клика `` и рестарта вотчера —
`wm-niri-watch.md` §7 (`W-S-f` остаётся только активное окно).

Waybar (`config-niri`, include `base.jsonc`): дельты к общему канону (§2.5,
§2.5.1) — `custom/zoom` перед столами; `W-S-f` → `toggle-floating.py niri`,
клик `` → `toggle-floating-all.py niri` (`TOP_RESERVE=26`, §2.1.2);
`custom/layout`:
`layout.sh icon niri` читает `state.json` (`ready` + живой `pid`, без
`niri msg`/jq) — `\uf0c9` niri, `\uf2d0` max; клик — `nc -U -N -w 1` в
`ctl.sock` с `{"cmd":"toggle"}`, сигнал 10 только при `{"Ok"...}`, фолбэк
`layout_watch.py toggle` лишь без `nc`; `W-S-w` — `layout.sh preset niri`.
`custom/zoom` (`zoom.sh`, bash, только отображение): при закрытом обзоре пусто
(модуль скрыт без зазора), при открытом красное `NN%` из `overview-zoom.kdl`
(25…75 % с шагом 5 %, мусор → 50 %), CSS `#custom-zoom` как у меню.
`overview-zoom.sh in|out|get` (±0.05, только в обзоре) читает сырой
`"OverviewState"`, перезаписывает `overview-zoom.kdl` и шлёт
`{"Action":{"LoadConfigFile":{}}}` (`nc` → `NIRI_SOCKET`, фолбэк `niri msg`;
гейт по `state.json` отвергнут из-за гонки; нативного zoom в Niri 26.12 нет);
механика блокировки/бэкапа/отката/таймаутов — §2.3. Сигнал 12 шлёт ещё
`overview-zoom.sh` при реальной записи.

Ограничения: waybar 0.16 — §2.5. Нет per-device input rules и `scroll-factor` в
trackball-блоке, сабмапов/скретчпада/мыши с клавиатуры; overview — вертикальный
стек полос, не 2D-сетка; blur/анимации выключены.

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
   `exec ~/.config/scripts/autostart.sh <wm>`. Session-файл — наш в
   `files/sessions/` слепка `~/tmp/archlinux`, копируется `packages` в
   `/usr/share/wayland-sessions/` или `/usr/share/xsessions/`; стандарт полей
   — §1. Пакетный файл перезаписывается нашим (обновление пакета вернёт
   родной — `packages` копирует снова); у niri наш `files/sessions/niri.desktop`
   намеренно отличается от пакетного (`Name`, `Comment`, `TryExec`, §1).
   Новую WM добавлять так же; sudo агент не запускает и системные файлы
   не пишет (§0.1).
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
4. Панель: формат вывода и обновление — `updates.sh` по `wm_bar_kind`; у
   `vpn-singbox.sh` вне быстрого пути — тоже по `wm_bar_kind`, а быстрый путь
   (waybar-формат) — по `WAYLAND_DISPLAY` + `WM_NAME` + сокету WM
   (`SWAYSOCK`/`HYPRLAND_INSTANCE_SIGNATURE`/`NIRI_SOCKET`, §2.3).
5. `workspaces.sh`, `setbg.sh`, `power.sh`, `utils.sh lock` не правятся;
   `autostart.sh` — общая Wayland-ветка плюс сброс порядка раскладки при
   `wm=qtile`; `session-type.sh` — только комментарий. Общие скрипты с WM-веткой/
   бэкендом, которые нужно расширить аддитивно: `keyboard.sh` (смена раскладки:
   sway/hyprland/niri/qtile W + X11-фолбэк), `toggle-floating.py` (`BACKENDS`:
   i3/sway/hyprland/niri, для Qtile — нативный `common.py`) и
   `toggle-floating-all.py` (клик ``, общий слой — `wm_floating.py`), `menu.sh` и
   `calendar.sh` (Wayland-toggle, y-offset `0px` при
   `wm=sway|hyprland|niri`) — §2.3, §2.5, §2.6.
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
WM, не постфактум-отметки. Единый статус: **все шесть WM проверены
пользователем вживую** («все проверил — все ок»); статус, доказательства и
ограничения — §7.1–§7.3.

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
      `W-S-f` — 75% полного монитора по центру, клик `` — центральная
      диагональная лесенка 75% с исключениями нативного размера (§2.1.2);
      жёлтый бейдж WM вторым после меню, клик и
      `W-S-/` — шпаргалка клавиш (§2.5.1);
- [ ] `Print`/`W-Print`/`W-S-Print`, громкость, яркость, VPN, обновления;
- [ ] reload (`W-S-r`), рестарт панели (`W-r`), выход, меню питания;
       в sway/hyprland нет `W-C-r` restart (в niri `W-C-r` — рестарт вотчера, §3.6);
- [ ] бар: модули, палитра, клики (столы/громкость/часы), трей;
- [ ] Wayland: трей через StatusNotifier/tray-модуль, X11-часть не сломана;
- [ ] автозапуск после логина: апплеты по одному, без дублей;
- [ ] session-файл стартует из LightDM; повторный вход работает;
- [ ] в логах нет ошибок include/конфига.

### 7.1 Статус и доказательства по WM

| WM | Статус | Живые доказательства | Статика / ограничения |
|---|---|---|---|
| qtile X11/Wayland | принят | кастомный `MyLayout`, бейдж/клики/шпаргалка | headless X11 153, Wayland 127; `qtile check`; §3.1, §2.9 |
| i3 | принят | polybar клики/громкость, бейдж/шпаргалка | headless 151; `i3 -C`; §3.2 |
| Openbox | принят | polybar клики/громкость, бейдж/шпаргалка | headless 108; XML; §3.3 |
| Sway | принят | `sway -C`, `swaymsg`, taskbar MRU/overflow `+2`, urgent, портал/lock/буфер/трекбол | headless 124; §3.4, §2.5 |
| Hyprland | принят | Help: человеческие подписи, секции добавлены и визуально сверены, 128 биндов | `luac -p`, `hyprctl binds -j`; §3.5 |
| Niri | принят | `W-S-/`, Help: клавиши/клик/toggle/тема, вотчер 18/18, viewport/zoom; правила раскладки, каскад ``, `W-C-r` restart — live | 96/96 тестов (88 Niri + 8 restart), fuzz/diff, headless 108; `niri validate`; §3.6, `wm-niri-watch.md` §7 |

Кросс-WM каскад и раскладка: живая проверка пользователя подтверждена для всех
пяти тайлинговых WM с каскадом — Niri, Hyprland, Sway (сохранение tabbed и
`W-w` во время каскада), Qtile (layout группы сохраняется, `W-w` и клик
MyLayout работают, пока все окна плавают) и i3 (после правки: tabbed
сохраняется, `W-w`/иконка переключают сохранённый layout, возврат в tabbed).
Офлайн: ранняя кросс-WM матрица 25/25 и новые тесты
`~/.config/scripts/tests/test_floating_layout.py` 14/14 (Sway/i3, включая
i3 leaf-фикстуры, очистку при ошибке, исключённый/fullscreen-сосед);
`check.sh`, `shellcheck`, `i3 -C` — чисто.

Общие живые проверки: жёлтый бейдж вторым после меню, единый toggle `W-S-f`
(75% по центру) и клик `` (диагональный каскад 75%), своп кликов громкости
(левый — меню, правый — mute)
во всех барах, включая polybar i3/Openbox и waybar Niri. Валидаторы конфигов
(`niri validate`, `qtile check`, `i3 -C`, `sway -C`, XML, JSONC, `luac -p`) и
`rofi -rasi-validate` — rc0. Шпаргалка: извлечение без пустых/сырых/PUA/
английских меток кроме имён приложений; адаптеры и проводка сверены
headless/конфигами.

### 7.2 Уникальные доказательства

- **Sway:** бар 25 px, разделители/подчёркивания, `%S`, SNI-трей, без
  CSS-ошибок; `taskbar.py` — скрытые вкладки tabbed/stacking, MRU, 11+ окон →
  `+2`, синглтон; `custom/ws-0..9` — urgent из `get_workspaces` со сбросом при
  фокусе, клик по активному — на предыдущий; LightDM
  (`XDG_CURRENT_DESKTOP=sway`, `xdg-desktop-portal-wlr`), один `swaybg`,
  `swaylock`, `clip-mirror`/cliphist, трекбол по `swaymsg -t get_inputs`,
  `W-r`, `/tmp/waybar*.log` без ошибок, `clipboard.sh` на `W-c`.
- **Hyprland:** Lua-only конфиг, 88 `hl.bind` с русскими `description`,
  128 runtime-биндов в `hyprctl binds -j` (все `has_description=true`);
  `--wm hyprland --format json` — 128 человеческих подписей, 10 глобальных
  секций (110 биндов: Основное 10, Меню 5, Управление 8, Система: XF86 5,
  Скриншоты и сервисы 7, Приложения 10, Фокус и движение 25, Раскладки и
  режимы 7, Столы 30, Мышь 3) + 2 сабмапа (11 «Режим изменения размера»,
  7 «Режим отступов»); фолбэк хелпера при расхождении/сбое проверен; без
  `HL.`/`function:`/hex/ref id/snake_case, латиница — только имена
  приложений/сервисов (`Alacritty`, `Terminator`, `Ranger`, `Htop`, `PcmanFm`,
  `Firefox`, `Chrome`, `Obsidian`, `Telegram`, `VPN`).
- **Sway/i3/Qtile (каскад ``):** живая проверка после сохранения tiling-layout:
  Sway — tabbed сохраняется, `W-w` во время каскада переключает сохранённый
  layout, иконка обновляется; i3 — tabbed сохраняется, `W-w`/клик `i3_layout`
  переключают сохранённый layout, возврат в tabbed; Qtile — layout группы
  переживает float/unfloat, `W-w` и MyLayout Button1/3 работают при всех
  плавающих, `W-e` без визуального эффекта. Офлайн — 14/14 в
  `test_floating_layout.py` (Sway/i3, i3 leaf, очистка при ошибке,
  excluded/fullscreen-сосед).
- **Niri:** режимы niri/max и правила 1/2/3 окна, ручные правки не
  перезаписываются, закрытие/плавающие/табы, overview с зумом между входами,
  сигналы 12/10, `wsbar.py`/`taskbar.py` на `NIRI_SOCKET`, скрытый #11,
  трекбол/русская раскладка, `xwayland-satellite`; повторный прогон вотчера
  (1/2/3 окна, закрытие, перенос с nudge, niri↔max, fullscreen,
  `cycle-window.sh`) — 18/18 PASS + синтетика реконнекта/таймаутов/ctl;
  tile→floating→tile (3→2, 4→3, фокус на плавающем), 8×/0.18 с `W-S-f`,
  max↔niri с плавающим фокусом. `pinentry-gtk`: live `is_floating=true`
  (~428×129) в Niri; в остальных WM — явные правила конфига. Финальная
  живая проверка: правила 1/2 окна и закрытия, каскад `` (3 окна, 1 окно,
  4 быстрых клика, `flameshot` не тронут), `W-C-r`/`layout_watch.py restart`,
  офлайн 96/96 и дифференциальный fuzz — точные цифры и замеры в
  `wm-niri-watch.md` §7.

### 7.3 Ограничения и откат

Панель и waybar 0.16 — §2.5; трекбол/скорость скролла в Qtile W — §2.9;
iGPU HD 610 (blur/glow, анимации/fade выключены) — §3.5; вотчер и overview —
§3.6, `wm-niri-watch.md`; откат `taskbar.py` (sway) — §2.5; непереносимые
X11-фичи — §5, §6.1. Канон конфигов — §1–§6.

## 8. Уроки: добавление WM

Главная ошибка первого захода со sway — «готово» по статике без живой сверки с
эталоном i3/qtile; готовность определяется живой сессией (§8.1).

### 8.1 Готовность

Новая WM не готова, пока живая сессия не сравнена с эталоном по скриншотам,
замерам и поведению: реальные приложения (GTK, Qt, XWayland, native Wayland),
русская/английская раскладки, клавиши, rofi, панели, urgent,
плавающие/tabbed/stacking, трекбол. Статический паритет и ревью — не приёмка;
docs обновлять по фактам после live-прогона.

### 8.2 Конкретные грабли

Правила, не дублирующиеся в разделах выше:

- Шрифты/масштаб X11 и Wayland: `font pango:Sans 7`, waybar 12 px, rofi 11,
  terminator 10; масштаб 1.0 в обеих сессиях, `WINIT_X11_SCALE_FACTOR` не
  задавать.
- Горячий путь панели (прямые IPC/сокеты, coalescing `recv`, per-slot запись и
  сигналы, debounce, `/proc`-скан, `slot-cat.sh` без `cat`/Python) — канон §2.5;
  мерить до/после, не меняя поведения.
- Сохранение tiling-layout при каскаде (i3/Sway): приватный файл
  `$XDG_RUNTIME_DIR/toggle-floating-layout-<wm>-<ws_id>.json` (фолбэк
  `/tmp/toggle-floating-<uid>/`; 0600,
  `O_NOFOLLOW`, проверка владельца, атомарная запись, очистка в `finally`),
  `layout`/`split` только из цепочки предков (у i3 лист несёт `splith`),
  excluded/fullscreen не влияют на выбор, `W-e` оставить нативным (§2.1.2).

### 8.3 Процесс

- Один адаптер `wm.sh`, аддитивные правки общих скриптов, независимое ревью и
  живая приёмка (§2.0, §2.3, §4.3, §7); X11-ветки и `70-trackball.conf` не
  переписывать (§2.9).
- Аудит/поиск ссылок — по явному списку файлов/каталогов, не рекурсивным
  `grep -R` по всему `~/.config` (симлинки — риск зависания); разовые тесты
  после приёмки удалять (модульные тесты — в `~/.config/evdev-remap/tests` и
  `~/.config/scripts/tests`, §3.6).
- Проверять `check.sh`, `-C`/валидаторы, скриншоты и замеры; слепок
  `~/tmp/archlinux` — только по явной команде (§1).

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
