# Направления развития koljasha_de (идеи и согласованные планы)

Идеи и согласованные планы/решения. Текущее состояние и контракты —
`wm-parity.md` (сессии и версии — §1; sway — §3.4, hyprland — §3.5;
панель — §2.5). Ниже — направления и идеи; факты текущих конфигов — только
по месту и со ссылкой на `wm-parity.md`.

## Кандидаты

### Wayland-композиторы

| Композитор | Что это | Стек / база | Кратко | Arch |
|---|---|---|---|---|
| Sway | i3-совместимый тайловый Wayland-композитор | C, wlroots | Waybar/dux-shell/Noctalia поддерживают | extra |
| Hyprland | Динамический тайловый, «с картинкой» | C++, независимый (без wlroots) | Blur, тени, анимации, градиентные рамки, плагины, IPC | extra |
| niri | Scrollable-tiling: колонки на бесконечной ленте | Rust, GPL-3 | Динамические столы, overview, плавные анимации; поддерживается dux-shell | extra |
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

Scrollable-tiling (колонки на бесконечной ленте). Внешний факт, требующий
проверки по документации niri (не установлен): blur (`ext-background-effect` +
`blur true`) и скругления (`geometry-corner-radius`) — по снимку, проверить live.
Модель окна другая — переработка раскладок.

### niri + Waybar: план

Niri не установлен; ниже — согласованный план, факты сверить live после
установки (как §1 `wm-parity.md`). Модель: только скроллимые колонки по
горизонтали; столы динамические и вертикальные (вверх/вниз), не 10
фиксированных именованных — метки из `settings.sh` не эмулировать
(отличие от §2.2 `wm-parity.md`). Waybar: нативные `niri/workspaces`
(включая workspace-taskbar), `niri/window`, `niri/language` (есть в waybar
0.16.0 локально); кастомные `wsbar.py`/`taskbar.py` в первом заходе не
используем, порт на Niri IPC (`$NIRI_SOCKET`, `niri msg --json`) — только
если стандартных модулей недостаточно.

Индикатор раскладки окон (тайлинга): в Waybar для Niri `custom/layout` — одна
статичная иконка (без смены по раскладке/режимам). Разные иконки по
раскладке/режимам — только позже, если появится практическая необходимость
(не делать заранее).

Раскладка: два окна рядом — горизонтальные колонки; вертикальный стек внутри
колонки — `consume-window-into-column`, табы —
`toggle-column-tabbed-display`; ширина — `default-column-width`/пресеты;
плавающий слой есть. Overview — вертикальный стек горизонтальных полос
столов (мониторы рядом), не свободная 2D-сетка. `maximize-column`/
`maximize-window-to-edges`/`fullscreen-window` остаются в скролл-ленте
(другие колонки рядом — горизонтальный скролл). Готовых плагинов/скриптов
под вертикальный скролл колонок и авто-раскладку 1/2/3 окна не найдено
(обсуждение niri #325, Setup Showcase; прямой ссылки нет). Упоминания
vertical — столы/overview/вертикальный waybar, разная ширина/число —
нативным конфигом. Если пользователь видел конкретный комментарий —
проверить отдельно.

Клавиши — только нативные действия, без выдумывания; сверить live:

- `W-w` — `maximize-column` (полноширинная колонка ↔ обычная); `W-S-w` —
  `switch-preset-column-width` (1/3→1/2→2/3, настраивается); `W-e` —
  `toggle-column-tabbed-display`;
- фокус/перенос: `W-h/l` — `focus-column-left/right`, `W-j/k` —
  `focus-window-down/up`, `W-S-h/l` — перенос колонки/окна по горизонтали
  (уточнить точное действие live), `W-S-j/k` — `move-window-down/up`;
  `W-S-f` — `toggle-window-floating`, `W-C-f` — `fullscreen-window`;
- прочие клавиши — те же скрипты/rofi-спавны, где у Niri есть нативное
  действие; дефолты Niri (Mod+T alacritty, Mod+D fuzzel, Mod+W табы,
  Mod+C center, Mod+Shift+F fullscreen, Mod+Shift+E quit и др.) поверх
  канона §2.1 `wm-parity.md` не импортируем;
- динамические столы: `W-1..0` только если нативная `focus-workspace N`
  работает в установленной версии (включая 10), иначе — нативная
  навигация, не выдумывать; `W-x`/`W-S-x` (rofi-меню столов) — позже,
  если появится простой Niri-бэкенд в `workspaces.sh`, не приоритет;
  `focus-workspace N` — live-проверка;
- сабмапы не портируем: `W-S-space` (resize) и `W-C-space` (gaps) — нет,
  рантайм-gaps нет; нативные действия ширины колонки/окна — позже;
- `W-S-r` не биндим: Niri перезагружает конфиг сам (проверить live);
  `toggle-windowed-fullscreen`, `move-window-*`, overview и др. — сверить
  с установленной версией (в документации есть пометки next-release).

Блокеры приёмки: русская раскладка и трекбол — прогнать все бинды из
русской раскладки и кнопки/скролл/ускорение/чувствительность трекбола
live (§2.1, §2.9 `wm-parity.md`); не работает — сессию не принимать до
исправления. Общий чек-лист — §7, замер iGPU — §7.2/§8.2 `wm-parity.md`; smoke-чеклист
shell-сессии и TODO по iGPU — в разделе «Сессии для оболочек».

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
используется. Панель sway/Hyprland и замена нативных столов на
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
| 1 | Waybar | C++, GTK3, layer-shell | Sway, Hyprland, niri, River, DWL, Mango, Wayfire, Umbriel | extra | Текущая панель sway/Hyprland (эталон; см. «Сессии для оболочек») |
| 2 | Ironbar | Rust, GTK4 | Sway, Hyprland (first-class), Niri (частично) | extra | Лучшая замена Waybar при его ограничениях; попапы, богатые модули, CSS |
| 3 | nwg-panel | Python, GTK3 | Sway, Hyprland | extra | Есть GUI-настройка; тяжелее, GTK3, niri не заявлен |
| 4 | SFWBar | C | stacking-композиторы (labwc и др.) | AUR | Активен, но под наш тайлинг/10 столов не подходит |
| 5 | Eww | Rust, GTK3 | любые | AUR | Конструктор виджетов, не готовая панель; для экспериментов |
| 6 | Zebar (`zebar-bin`) | Rust, WebView | любые (layer-shell) | AUR | Кроссплатформенный виджет-бар, нишевый |

### Интересные комбинации

- Параллельные сессии (очередь проверки, не вердикт): `Hyprland + waybar`
  — эталон (см. «Сессии для оболочек»); shell-сессии `Hyprland + dux-shell` /
  `Hyprland + Noctalia` проверяются отдельно, плюс `niri + waybar` первым
  заходом. dux-shell и Noctalia — паритет 1–2, вместе не ставить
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
  форк Sway. Альтернатива niri, если niri не зайдёт из-за фиксированных
  10 столов.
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

Мышь с клавиатуры (`W-Home`, `xdotool`) — только в qtile X11 и i3, в новых WM
не делаем (канон §2.1/§6.1 `wm-parity.md`).
