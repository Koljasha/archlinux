# Направления развития окружения (идеи и согласованные планы)

Идеи и согласованные планы/решения. Текущее состояние и контракты —
`wm-parity.md` (сессии и версии — §1; sway — §3.4, hyprland — §3.5,
niri — §3.6; панель — §2.5), матрица клавиш — `wm-keys.md`. Ниже —
направления и идеи; факты текущих конфигов — только по месту и со ссылкой
на `wm-parity.md`.

## Кандидаты

### Wayland-композиторы

| Композитор | Что это | Стек / база | Кратко | Arch |
|---|---|---|---|---|
| Sway | i3-совместимый тайловый Wayland-композитор | C, wlroots | Waybar/dux-shell/Noctalia поддерживают | extra |
| Hyprland | Динамический тайловый, «с картинкой» | C++, независимый (без wlroots) | Blur, тени, анимации, градиентные рамки, плагины, IPC | extra |
| niri | Scrollable-tiling: колонки на бесконечной ленте | Rust, GPL-3 | Установлен и принят (26.04); 10 именованных столов, overview; анимации у нас выключены | extra |
| Mango (mangowc/mangowm) | Динамический тайлинг в духе dwm | C, на базе dwl | Теги вместо workspace, scroller/master-stack/dwindle, эффекты (scenefx), XWayland | extra (mangowm) |
| Labwc | Стекующий композитор в стиле Openbox | C, wlroots | Минимум «рюшей», без анимаций, Openbox-подобный конфиг | extra |
| Miracle WM | Тайловый композитор на Mir | C++, Mir (не wlroots) | i3/Sway-совместимый IPC (swaymsg, Waybar), анимации, hot-reload, WASM-плагины | AUR (miracle-wm) |
| Umbriel | Композитор от команды Noctalia | C++23, wlroots + umbrielfx (форк SceneFX) | Scroll/dwindle/master/stacking, табы, scratchpads, blur/тени/HDR/VRR; в паре с Noctalia | extra |
| Scroll | Форк Sway со скроллингом | C, форк Sway | Один layout в стиле PaperWM/niri; совместим с Sway-конфигом частично | AUR (sway-scroll) |
| River | Немонолитный композитор | Zig | Композитор отдельно, WM — отдельно через river-window-management-v1; старый тайлинг — river-classic | extra |
| DWL | Минималистичный dwm-для-Wayland | C, один файл, wlroots | config.h + патчи, без панели; Waybar работает через dwl IPC patch | AUR (dwl) |
| Wayfire | 3D-композитор в духе Compiz | C++, wlroots | Плагины, анимации, объёмные эффекты, настраиваемость | extra |

Arch — пакет в официальных репозиториях (`extra`) или AUR; имена и наличие
могут меняться.

### sway

Прямая замена i3 в Wayland (wlroots): конфиг разбит как в `~/.config/i3`, IPC —
`swaymsg`. Эффектов нет, моста буфера X11↔Wayland нет. Установлен и принят после
живой проверки; детали конфига — `wm-parity.md` §3.4, панель — §2.5.

### Hyprland

Композитор: blur, скругления, тени, анимации, богатый IPC, NumLock. Моста
буфера X11↔Wayland нет (как у sway; §6.1 `wm-parity.md`) — не цель текущего окружения.
Ближе всего к «полноценному Wayland» из требований.
Реализован и принят; blur и анимации на iGPU выключены — детали
`wm-parity.md` §3.5, §7.2.

### niri

Scrollable-tiling (колонки на бесконечной ленте). Установлен и принят после
живой проверки: niri 26.04, сессия `Wayland • Niri • Waybar` (пакетный
`niri.desktop`). Конфиг, вотчер раскладки, клавиши и панель —
`wm-parity.md` §3.6, §2.5; матрица биндов — `wm-keys.md`.
Blur и анимации выключены (iGPU, паритет с Hyprland), скругления заданы
через `geometry-corner-radius 5`. Модель колонок другая — раскладки
переработаны своим вотчером, а не нативными правилами WM.

### niri + Waybar: реализовано

План выполнен; ниже — факты, а не «проверить после установки».
Модель: 10 именованных persistent-столов из `settings.sh`, как у остальных
WM; безымянный #11 существует для overview и скрыт в wsbar (§2.2
`wm-parity.md`). Нативных `niri/workspaces`/`niri/window`/`niri/layout`
в waybar 0.16 нет — поэтому используются кастомные `wsbar.py`/`taskbar.py`
с бэкендом `niri` (`NIRI_SOCKET`, `niri msg --json`), как у sway/hyprland.

Индикатор раскладки — `custom/layout` через `waybar/layout.sh icon niri`:
обычная колонка `\uf0c9`, Max `\uf2d0`; состояние берётся из `state.json`
вотчера (быстрый путь, без `niri msg`/jq); клик — `W-w` (ctl toggle вотчера)
+ сигнал 10, `W-S-w` — `layout.sh preset niri` (`switch-preset-column-width`).
Масштаб обзора — `custom/zoom` (`zoom.sh`): красное `NN%` только при открытом
`W-Space`, диапазон 0.25..0.75 с шагом 0.05, значение сохраняется в
`overview-zoom.kdl`
между входами (§2.5 `wm-parity.md`).

Раскладка: горизонтальные колонки, стек/табы внутри колонки через
`consume-or-expel-window-left/right` (`W-[`/`W-]`) и
`toggle-column-tabbed-display` (`W-e`); ширина — пресеты 1/3, 1/2, 2/3
(`W-S-w`) и `set-column-width`/`set-window-height` ±5 (`W-C-arrows/hjkl`).
Плавающий слой есть. Overview — вертикальный стек горизонтальных полос,
не 2D-сетка. Готового плагина под авто-раскладку 1/2/3 окна нет — её
заменяет свой вотчер `layout_watch.py` (§3.6 `wm-parity.md`).

Клавиши — явные бинды, дефолты Niri не наследуются; полная матрица —
`wm-keys.md`:

- `W-w`/`W-S-w`/`W-e` — см. выше; `W-Space` — обзор,
  `W+minus`/`W+equal` — зум только при открытом обзоре;
- `A-Tab` — `cycle-window.sh next` по окнам активного стола; `A-S-Tab`
  убран везде (конфликт с XKB `grp:alt_shift_toggle`);
- `A-C-Left/Right` (h/l) — `focus-workspace.sh prev|next` по активным/непустым
  именованным столам (пропуск #11); `A-C-Up/Down` (j/k) — `workspaces.sh`;
- `W-S-r` — `spawn-sh "niri msg action load-config-file"` (прямое действие
  в keybind невалидно; авто-reload файлов тоже работает); сабмапов,
  скретчпада, mousekeys и рантайм-gaps нет; `W-comma`/`W-period` заменены
  на `W-[`/`W-]`.

Трекбол: `input.kdl` — `trackball` с `accel-speed 0.10`,
`scroll-method on-button-down`, `scroll-button 273`; per-device match
в 26.04 нет; скорость — только глобальный `window-rule scroll-factor 0.4`
(§2.9 `wm-parity.md`). Приёмка и замеры — §7.3 `wm-parity.md`; общий
smoke-чеклист и TODO по iGPU — в разделе «Сессии для оболочек».

### dux-shell (ранее DankMaterialShell/DMS)

<https://github.com/duxlabs-dev/dux-shell> — оболочка на Quickshell (Go,
dux-qt-base) для Wayland-композиторов, не WM. Заменяет waybar, swaylock,
swayidle, mako, fuzzel, polkit и обвязку: панель, лаунчер, уведомления,
MPRIS, календарь, буфер, lock/idle, темизацию от обоев, плагины.
Поддерживает niri/Hyprland/Sway и др. Лицензия MIT, пакет в Arch `extra`
(по снимку; сверить live при установке). По документации/снимку (сверить
live): Quickshell/QML-оболочка, не композитор; поддерживает Hyprland 0.55+
(включая Lua-конфиг). Свои виджеты — QML-плагины в `~/.config/dms/plugins/`
(по снимку, сверить live); раскладка — в widget editor / опциях виджета /
добавлением в bar layout (точная схема JSON на монитор не найдена — не
выдумывать). Конфиг — `settings.json` + `config.d` (пути по снимку, сверить
live).
Инвариант: оболочка сама владеет lock/idle/уведомлениями/буфером —
`mako`/`dunst` вместе с ней не держать (иначе дубли уведомлений и
блокировок). Waybar — только панель, dux-shell/Noctalia — оболочка целиком;
привязка к своим компонентам — плата за один стек.

### Noctalia

<https://github.com/noctalia-dev/noctalia> (ранее `noctalia-shell`) — другая
Wayland-оболочка, не dux-shell: свой рендер на Wayland/OpenGL ES без Qt и GTK,
конфиг TOML с hot reload и GUI-overrides. Даёт бары/виджеты, dock, лаунчер,
control center, уведомления, обои, lock, session, буфер, OSD, трей, desktop
widgets; композиторы — niri, Hyprland, Sway, Scroll, Mango, Labwc, dwl и др.
По документации/снимку (сверить live): не композитор. Полный TOML-конфиг
бара: позиция top/bottom/left/right, упорядоченные lanes start/center/end,
несколько баров, пер-мониторные оверрайды/группы; свои виджеты —
Luau-плагины или встроенные `text`/`custom_button`.
Занимает те же слои, что dux-shell, — вместе их не ставить (канон владения
слоями — в разделе «dux-shell»). С dux-shell — альтернативы одного класса;
сравнить при выборе shell-сессии (возможны и другие альтернативы).
Лицензия MIT.

### waybar

Статус-бар для Wayland (C++, layer-shell), замена polybar. Модули — CSS/JSON,
клики — через IPC композитора или скрипты. Уникальное ограничение: под qtile
запускается, но нет нативных столов — qtile не реализует `ext-workspace-v1`
(заметка после таблицы), поэтому в текущей конфигурации под qtile не
используется. Панель sway/Hyprland/niri и замена нативных столов на
`custom/ws-0..9` — `wm-parity.md` §2.5.

Композиторы, под которых waybar поддерживается нативно:

| Композитор | Модуль |
|---|---|
| Sway | `sway/*` |
| Hyprland | `hyprland/*` |
| niri | `niri/*` |
| River | `river/*` |
| Dwl | `dwl/*` |
| Mango (MangoWC) | `mango/*` |
| Wayfire | `wayfire/*` |
| Umbriel | `umbriel/*` |

`ext/*` — модули общего протокола `ext-workspace-v1` для композиторов с его
поддержкой, не отдельный композитор; qtile её не реализует. Покрытие и
ограничения действующей панели — `wm-parity.md` §2.5.

### Оболочки и панели (активные, ранжирование)

По снимку проекты ниже активны (коммиты/релизы — проверить live); заброшенные
и уходящие исключены: Yambar («NOT DEVELOPED ANYMORE»), HyprPanel
(maintenance, готовится к архивации; преемник Wayle), Ax-Shell (архивирован;
преемник Ambxst).
Факты о внешних проектах — снимок без живой проверки: перед установкой сверить
версии и наличие пакета в Arch `extra`/AUR (как и §1 `wm-parity.md`).
Строка `dux-shell` в таблице — тот же проект, что в одноимённом разделе,
не отдельная альтернатива; история переименования — там же.

Оболочки целиком (замена waybar + lock/уведомлений/лаунчера), предпочтение
для нас (порядок — очередь проверки, не окончательный вердикт):

| # | Проект | Стек / база | Композиторы | Arch | Мнение |
|---|---|---|---|---|---|
| 1–2 | dux-shell | Quickshell + Go, QML | niri, Hyprland, Sway, Mango, labwc, Scroll, Miracle | extra | Кандидат в shell-сессию, паритет с Noctalia; широкая поддержка, активен |
| 1–2 | Noctalia | Wayland/OpenGL ES, без Qt/GTK | niri, Hyprland, Sway, Scroll, Mango, labwc, dwl, Umbriel | extra | Кандидат в shell-сессию, паритет с dux-shell; легче по зависимостям, нативная пара с Umbriel |
| 3 | Caelestia (`caelestia-shell`) | Quickshell | Hyprland | AUR | Очень активный, красивый; минус — Hyprland-only и AUR |
| 4 | Wayle (`wayle` / `wayle-bin`) | Rust, GTK4, Relm4 | Hyprland, Niri, Mango (Sway планируется) | AUR | Новый преемник HyprPanel; перспективный, но молодой |
| 5 | Ambxst | Python/Fabric | Hyprland | нет (скрипт установки) | Преемник Ax-Shell, активен; вне Arch/AUR, Hyprland-only — низкий приоритет |

Фреймворки: Quickshell (`extra`) — база для dux-shell/Caelestia, не готовая
оболочка; AGS + Astal (`AUR`, `ags`) — конструктор своего GTK-shell.

Панели (замена только waybar), ранжирование для нас:

| # | Проект | Стек / база | Композиторы | Arch | Мнение |
|---|---|---|---|---|---|
| 1 | Waybar | C++, GTK3, layer-shell | Sway, Hyprland, niri, River, DWL, Mango, Wayfire, Umbriel | extra | Текущая панель sway/Hyprland/niri (эталон; см. «Сессии для оболочек») |
| 2 | Ironbar | Rust, GTK4 | Sway, Hyprland (first-class), Niri (частично) | extra | Лучшая замена Waybar при его ограничениях; попапы, богатые модули, CSS |
| 3 | nwg-panel | Python, GTK3 | Sway, Hyprland | extra | Есть GUI-настройка; тяжелее, GTK3, niri не заявлен |
| 4 | SFWBar | C | stacking-композиторы (labwc и др.) | AUR | Активен, но под наш тайлинг/10 столов не подходит |
| 5 | Eww | Rust, GTK3 | любые | AUR | Конструктор виджетов, не готовая панель; для экспериментов |
| 6 | Zebar (`zebar-bin`) | Rust, WebView | любые (layer-shell) | AUR | Кроссплатформенный виджет-бар, нишевый |

### Интересные комбинации

- Параллельные сессии (очередь проверки, не вердикт): `Hyprland + waybar`
  и `niri + waybar` — обе реализованы и приняты (§7.2/§7.3 `wm-parity.md`);
  shell-сессии `Hyprland + dux-shell` / `Hyprland + Noctalia` проверяются
  отдельно. dux-shell и Noctalia — паритет 1–2, вместе не ставить
  (сравнение — в разделах «dux-shell» и «Noctalia»).
- **Caelestia** — красиво и очень активно, но только Hyprland + AUR; интересно
  как эксперимент на Hyprland, для niri не подходит.
- **Wayle** — перспективный Rust/GTK4-шелл, преемник HyprPanel; AUR,
  поддерживает Hyprland/Niri/Mango, Sway заявлен «скоро». Молодой —
  наблюдаем.
- **Umbriel + Noctalia** — нативная пара от одной команды, очень живая; можно
  попробовать в отдельной shell-сессии, но композитор молодой (версию сверить
  live) и со своей моделью раскладок.
- **Scroll + waybar** — способ получить ленту, оставаясь в Sway-конфиге; AUR,
  форк Sway. Альтернатива niri как идея; сам niri уже реализован с 10
  именованными столами (§7.3 `wm-parity.md`).
- **Mango + dux-shell/Noctalia/Waybar** — очень активен, но модель тегов вместо
  10 именованных workspace; интересно, если готовы менять инвариант.
- **Ironbar** — запасной вариант, если ограничений кастомного taskbar
  (10 слотов, глифы вместо иконок приложений) станет недостаточно; waybar
  остаётся эталоном (см. «Сессии для оболочек»).
- Малый интерес для нас: **labwc** (Openbox-стиль, у нас уже есть Openbox
  X11), **River** (модульный, сложнее), **DWL** (минимализм+патчи),
  **Miracle WM** (Mir, AUR), **Wayfire** (3D-эффекты, не наш стиль).

### Сессии для оболочек (dux-shell, Noctalia)

Согласованный план. Waybar — хорошая рабочая панель и не заменяется;
оболочки добавляются параллельно, а не вместо неё; это канон владения
слоями панели (§2.5 `wm-parity.md`). Текущая
`Wayland • Hyprland • Waybar` в `/usr/share/wayland-sessions/` остаётся
рабочей эталонной сессией. Для шеллов — отдельные `.desktop` там же,
например `Wayland • Hyprland • dux-shell`, `Wayland • Hyprland • Noctalia`, с
`Exec=env HYPR_SHELL=dux|noctalia start-hyprland` (или wrapper): LightDM
Xsession исполняет `Exec` как argv, не через shell — без `env`/обёртки
переменная не передаётся. Стандарт полей сессии — §1 `wm-parity.md`.
На уже настроенном Hyprland смена композитора в shell-сессии не нужна.

Общий Hyprland-конфиг, клавиши и обои не раздваиваются; ветвление по
`HYPR_SHELL` в `scripts/autostart.sh` и `hyprland.lua` (как §2.6, §3.5
`wm-parity.md`): не запускать waybar, `taskbar.py`/`wsbar.py` и `dunst`,
запускать `dms run` / `noctalia` (команда dux-shell по снимку — сверить live
при установке). Оболочка сама владеет bar/lock/idle/уведомлениями/буфером/
OSD — `dunst` вместе с ней не держать (канон — в разделе «dux-shell»).
Зависимые от старого стека бинды/действия (`W-Pause` → `lock`, `dunstctl`)
адаптировать под команды оболочки или отключить; `WM_NAME` остаётся
`hyprland`; env при необходимости импортировать в systemd --user
(§2.6, §2.10 `wm-parity.md`). При упаковке сессионные файлы дублируются
в `files/sessions/` слепка и копируются `packages` — отдельно, слепок не
трогать без явной команды (§1, §4.3 `wm-parity.md`). Обе кандидатки пока
не установлены; приёмка — по smoke-чеклисту и замеру iGPU (TODO в этом
разделе).

Отдельный smoke-чеклист перед приёмкой shell-сессии (dux-shell/Noctalia и
т.п., под конкретный WM): без дублей баров/уведомлений, `W-C-b`, `W-c`,
календарь, громкость/яркость, lock, столы, taskbar, переключение сессии
LightDM; waybar-сессия остаётся эталоном.

TODO: производительность оболочек на iGPU (dux-shell/QML Quickshell,
Noctalia) ещё не мерилась — замерить до приёмки shell-сессии
(dux-shell/Noctalia); blur на iGPU проверен и выключен
(§3.5/§7.2 `wm-parity.md`).

## Критерии выбора (что болит в qtile-Wayland)

Часть пунктов закрыта уже реализованными сессиями: niri даёт скругления
и overview, Hyprland — эффекты (на iGPU выключены), панель — waybar
(§3.6/§7.3/§3.5 `wm-parity.md`). Ниже — исходный список критериев.

- эффекты: blur, скругления, тени, анимации;
- мост буфера X11↔Wayland;
- настройка NumLock и чтение раскладки через IPC: в qtile Wayland клик по
  индикатору меняет порядок через `set_keymap` (§2.3 `wm-parity.md`), в waybar —
  нативные `sway/language`/`hyprland/language` (§2.5);
- блокировка экрана по клавише (idle и автоблок не нужны);
- шаринг экрана через портал;
- сохранение привычных клавиш и структуры `~/.config` (см. `wm-parity.md` §2).

## Что будет стоить переход

Новый конфиг WM, панель/оболочка, ветки скриптов и новая приёмка — план по
§4 `wm-parity.md`, проверка по §7. Отдельное согласование обязательно;
AUR — по правилу §4.1 `wm-parity.md` (минимум и отдельное согласование).
Niri уже прошёл этот путь (§3.6, §7.3 `wm-parity.md`) — стоимость
перехода к нему не гипотетическая.

Мышь с клавиатуры (`W-Home`, `xdotool`) — только в qtile X11 и i3, в новых WM
не делаем (канон §2.1/§6.1 `wm-parity.md`).
