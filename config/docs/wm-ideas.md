# Направления развития koljasha_de (идеи, не решения)

Идеи, не решения. Установлены sway, waybar, swaybg, xdg-desktop-portal-wlr,
xorg-xwayland (шаг 1). Текущие сессии — X11: i3, openbox, qtile; Wayland:
qtile, sway (sway принят после живой проверки) — `wm-parity.md`; ниже —
направления и порядок работ.

## Кандидаты

### Wayland-композиторы

| Композитор | Что это | Стек / база | Кратко | Arch |
|---|---|---|---|---|
| Sway | i3-совместимый тайловый Wayland-композитор | C, wlroots | Waybar/DMS/Noctalia поддерживают | extra |
| Hyprland | Динамический тайловый, «с картинкой» | C++, независимый (без wlroots) | Blur, тени, анимации, градиентные рамки, плагины, IPC | extra |
| niri | Scrollable-tiling: колонки на бесконечной ленте | Rust, GPL-3 | Динамические столы, overview, плавные анимации; выбор команды DMS | extra |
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

Прямая замена i3 в Wayland (wlroots): конфиг разбит как в `~/.config/i3`
(`bindsym`, `exec`, `for_window`), IPC — `swaymsg`. Пакеты в `extra`
установлены: `sway` 1.12, `waybar` 0.16, `swaybg`, `xdg-desktop-portal-wlr`,
`xorg-xwayland`. Эффектов нет, моста буфера X11↔Wayland нет. Панель — waybar
(`custom/menu`, `custom/layout`, `custom/workspaces`, `sway/mode`,
`sway/workspaces`, `custom/taskbar-0..9`, `custom/keyboard`, `tray`);
подробности — `wm-parity.md` §2.5, §3.4.

### Hyprland

Композитор: blur, скругления, тени, анимации, богатый IPC, мост буфера
X11↔Wayland, NumLock. Ближе всего к «полноценному Wayland» из требований.

### niri

Scrollable-tiling (колонки на бесконечной ленте). Внешний факт, требующий
проверки по документации niri (не установлен): blur с 26.04
(`ext-background-effect` + `blur true`) и скругления (`geometry-corner-radius`).
Модель окна другая — переработка раскладок.

### dux-shell (Dux Modular Shell; ранее DMS)

<https://github.com/duxlabs-dev/dux-shell> — оболочка на Quickshell (Go,
dux-qt-base) для Wayland-композиторов, не WM. Заменяет waybar, swaylock,
swayidle, mako, fuzzel, polkit и обвязку: панель, лаунчер, уведомления,
MPRIS, календарь, буфер, lock/idle, темизацию от обоев, плагины.
Поддерживает niri/Hyprland/Sway и др. Лицензия MIT, пакет в Arch `extra`.

### Noctalia

<https://github.com/noctalia-dev/noctalia> (ранее `noctalia-shell`) — другая
Wayland-оболочка, не Dux/DMS: свой рендер на Wayland/OpenGL ES без Qt и GTK,
конфиг TOML с hot reload и GUI-overrides. Даёт бары/виджеты, dock, лаунчер,
control center, уведомления, обои, lock, session, буфер, OSD, трей, desktop
widgets; композиторы — niri, Hyprland, Sway, Scroll, Mango, Labwc, dwl и др.
Занимает те же слои, что Dux/DMS, — вместе их не ставить; сравнить и выбрать
на шаге 3 (возможны и другие альтернативы). Лицензия MIT.

### waybar

Статус-бар для Wayland (C++, layer-shell), замена polybar. Модули — CSS/JSON,
клики — через IPC композитора или скрипты. Под qtile запускается, но нет
нативных столов: qtile не реализует ext-workspace-v1. waybar — панель для
sway и Hyprland (`sway/*`, `hyprland/*`); в текущей конфигурации под qtile
не используется (см. `wm-parity.md` §2.5).

Композиторы, под которых waybar поддерживается нативно:

| Композитор | Что это | Модуль |
|---|---|---|
| Sway | i3-совместимый тайлер на wlroots | `sway/*` |
| Hyprland | динамический тайлер, эффекты, `hyprctl` | `hyprland/*` |
| niri | scrollable-tiling, колонки на бесконечной ленте | `niri/*` |
| River | динамический тайлер на Zig/wlroots | `river/*` |
| Dwl | минимализм в духе dwm, теги | `dwl/*` |
| Mango (MangoWC) | dwl-подобный: теги, keymode, overview | `mango/*` |
| Wayfire | композитор с плагинами | `wayfire/*` |
| Umbriel | раскладки scrolling/dwindle/master/stacking | `umbriel/*` |
| ext-workspace-v1 | общий протокол для композиторов с его поддержкой | `ext/*` |

### Возможные другие варианты

Не зафиксированы; рассматривать только вместе с критериями ниже.

### Оболочки и панели (активные, ранжирование)

Все проекты ниже активны (коммиты и релизы 2026); заброшенные и уходящие
исключены: Yambar («NOT DEVELOPED ANYMORE»), HyprPanel (maintenance, готовится
к архивации; преемник Wayle), Ax-Shell (архивирован; преемник Ambxst).
Dux/DMS — бывший DankMaterialShell (`AvengeMedia/DankMaterialShell` ведёт на
`duxlabs-dev/dux-shell`), не отдельная альтернатива.

Оболочки целиком (замена waybar + lock/уведомлений/лаунчера), предпочтение
для нас (порядок — очередь проверки, не окончательный вердикт):

| # | Проект | Стек / база | Композиторы | Arch | Мнение |
|---|---|---|---|---|---|
| 1–2 | Dux / DMS (`dux-shell`) | Quickshell + Go, QML | niri, Hyprland, Sway, Mango, labwc, Scroll, Miracle | extra | Основной кандидат шага 3, паритет с Noctalia; широкая поддержка, активен; бывший DankMaterialShell |
| 1–2 | Noctalia | Wayland/OpenGL ES, без Qt/GTK | niri, Hyprland, Sway, Scroll, Mango, labwc, dwl, Umbriel | extra | Второй кандидат, паритет с Dux; легче по зависимостям, нативная пара с Umbriel |
| 3 | Caelestia (`caelestia-shell`) | Quickshell | Hyprland | AUR | Очень активный, красивый; минус — Hyprland-only и AUR |
| 4 | Wayle (`wayle` / `wayle-bin`) | Rust, GTK4, Relm4 | Hyprland, Niri, Mango (Sway планируется) | AUR | Новый преемник HyprPanel; перспективный, но молодой |
| 5 | Ambxst | Python/Fabric | Hyprland | нет (скрипт установки) | Преемник Ax-Shell, активен; вне Arch/AUR, Hyprland-only — низкий приоритет |

Фреймворки: Quickshell (`extra`) — база для Dux/Caelestia, не готовая
оболочка; AGS + Astal (`AUR`, `ags`) — конструктор своего GTK-shell.

Панели (замена только waybar), ранжирование для нас:

| # | Проект | Стек / база | Композиторы | Arch | Мнение |
|---|---|---|---|---|---|
| 1 | Waybar | C++, GTK3, layer-shell | Sway, Hyprland, niri, River, DWL, Mango, Wayfire, Umbriel | extra | Уже настроен и активен; для шага 2 — лучший выбор |
| 2 | Ironbar | Rust, GTK4 | Sway, Hyprland (first-class), Niri (частично) | extra | Лучшая замена Waybar при его ограничениях; попапы, богатые модули, CSS |
| 3 | nwg-panel | Python, GTK3 | Sway, Hyprland | extra | Есть GUI-настройка; тяжелее, GTK3, niri не заявлен |
| 4 | SFWBar | C | stacking-композиторы (labwc и др.) | AUR | Активен, но под наш тайлинг/10 столов не подходит |
| 5 | Eww | Rust, GTK3 | любые | AUR | Конструктор виджетов, не готовая панель; для экспериментов |
| 6 | Zebar (`zebar-bin`) | Rust, WebView | любые (layer-shell) | AUR | Кроссплатформенный виджет-бар, нишевый |

### Интересные комбинации

- Основной трек — как в плане: `Hyprland + waybar` (шаг 2) →
  `Hyprland + Dux/DMS или Noctalia` (шаг 3) → `niri + выбранная оболочка`
  (шаг 4). Обе оболочки есть в `extra`, поддерживают Hyprland и niri; Dux —
  шире по композиторам, Noctalia — легче по стеку (без Qt/GTK) и в паре с
  Umbriel. Dux/DMS и Noctalia — паритет 1–2: это очередь проверки, а не
  окончательный вердикт; сравниваем их в первую очередь.
- **Caelestia** — красиво и очень активно, но только Hyprland + AUR; интересно
  как эксперимент на Hyprland, для niri не подходит.
- **Wayle** — перспективный Rust/GTK4-шелл, преемник HyprPanel; AUR,
  поддерживает Hyprland/Niri/Mango, Sway заявлен «скоро». Молодой —
  наблюдаем.
- **Umbriel + Noctalia** — нативная пара от одной команды, очень живая; можно
  попробовать как отдельную связку после основного плана, но композитор
  молодой (v1.1) и со своей моделью раскладок.
- **Scroll + waybar** — способ получить ленту, оставаясь в Sway-конфиге; AUR,
  форк Sway. Альтернатива niri, если niri не зайдёт из-за фиксированных
  10 столов.
- **Mango + Dux/Noctalia/Waybar** — очень активен, но модель тегов вместо
  10 именованных workspace; интересно, если готовы менять инвариант.
- **Waybar остаётся основной панелью**; **Ironbar** — запасной вариант, если
  ограничений кастомного taskbar (10 слотов, глифы вместо иконок приложений)
  станет недостаточно.
- Малый интерес для нас: **labwc** (Openbox-стиль, у нас уже есть Openbox
  X11), **River** (модульный, сложнее), **DWL** (минимализм+патчи),
  **Miracle WM** (Mir, AUR), **Wayfire** (3D-эффекты, не наш стиль).

### dux-shell против waybar (к вопросу «что интереснее»)

Это разные классы: dux-shell — оболочка целиком, waybar — только панель.
waybar требует отдельных lock/idle/уведомлений/лаунчера; dux-shell даёт всё
одним стеком, но привязывает к своим компонентам и требует смены композитора
(niri/Hyprland/Sway). Noctalia — альтернатива Dux/DMS того же класса, но на
другом стеке (см. выше); сравнивать их на шаге 3.

## Порядок работ

Каждое окружение — постоянное: предыдущие сессии не удаляются (выбор
в LightDM), снимок/бэкап — `~/tmp/archlinux` по §1 `wm-parity.md`, перед
правкой общего файла — §2.0 п.6; откат через git.

1. **sway + waybar** — полноценное окружение `koljasha_de`, не эксперимент:
   привычная модель i3, панель waybar, нативные столы, портал `-wlr`.
2. **Hyprland + waybar** — добавляет эффекты (blur, скругления, тени,
   анимации), мост буфера X11↔Wayland, богатый IPC. waybar-конфиг
   переносится с заменой `sway/*` на `hyprland/*`.
3. **Hyprland + оболочка (Dux/DMS, Noctalia, …)** — заменить waybar на
   полноценную оболочку: попробовать Dux/DMS и Noctalia (и другие
   альтернативы, если найдутся), сравнить и выбрать; оболочка сама владеет
   lock/idle/уведомлениями/буфером, не держать рядом `mako`/`dunst`.
4. **niri + выбранная оболочка** — только если нужна лента: у niri нет
   фиксированных 10 столов, инвариант §2.2 и `workspaces.sh` один-в-один
   не переносятся.

Практика: перед следующим шагом посидеть на текущем окружении, поправить
найденное живой проверкой, обновить docs и слепок. DMS = dux-shell (ранее
DMS); на шаге 3 заменить waybar на оболочку на том же Hyprland (чтобы
проверять только оболочку), попробовать Dux/DMS и Noctalia, сравнить и
выбрать (возможны другие альтернативы); niri — последним.

### Шаг 1: sway + waybar (реализовано и принято после live-проверки)

Статус: реализовано и принято пользователем после живой сессии. Первый вариант
был нерабочим, сессия заняла день; чек-лист §8 `wm-parity.md` существует,
чтобы шаг 2 не повторил это.

Уникальные решения sway (канон — §2.1/§2.5/§2.9/§3.4 `wm-parity.md`):

- `sway/appearance.conf`: `gaps inner 3`, `hide_edge_borders --i3 none`;
  в `sway/config` — include'ы, `xwayland enable`, `font pango:Sans 7`;
- waybar: `fixed-center: false`, CSS-градиенты вместо border, `custom/keyboard`
  вместо пустого `sway/language`, `custom/workspaces` для `change|move`,
  нативные клики `sway/workspaces`;
- `workspaces.sh` поддерживает `move-prev|move-next` вместо отдельного скрипта;
  `for_window ... urgent enable` вместо native urgency; rofi `y-offset: 0px`
  в sway (layer-shell), 25px в остальных сессиях.

Кастомный taskbar (`~/.config/waybar/taskbar.py`): показывает все окна
текущего стола, включая скрытые вкладки tabbed/stacking; клик по активному —
previous MRU. Ограничения (полный список — §2.5 `wm-parity.md`): 10 слотов
(+N overflow), монохромные FontAwesome-глифы вместо иконок приложений, нет
middle-close/правого меню, MRU не сохраняется между рестартами watcher,
Hyprland-бэкенд пока только комментарий, есть откат из git-истории слепка (§2.5);
скорость скролла Qtile W 0.37.1 недоступна (§2.9). Приёмка — §7.1, уроки — §8
`wm-parity.md`.
Слепок `~/tmp/archlinux` — только по отдельному подтверждению.

### Шаг 2: Hyprland + waybar (чек-лист перед стартом)

Hyprland-специфика: модули `hyprland/*` вместо `sway/*` в waybar, портал
`-hyprland`, эффекты (blur/скругления/тени/анимации), мост буфера X11↔Wayland;
аналог `--to-code`, layer-shell/`y-offset`, скорость скролла трекбола и дубли
конфигов/скриптов проверять живой сессией. Общие правила — §7, §8.3, §4.3
`wm-parity.md`; чекбоксы §7 — на каждое окружение.

Ориентиры по раскладкам (Hyprland 0.57.2, live не проверено):

- нативные engines: `dwindle`, `master`, `scrolling`, `monocle`; `floating` —
  отдельное состояние окна, не режим раскладки;
- tabbed/stacking — нативные группы (`group.toggle`, `groupbar.stacked`), без
  плагинов; `hyprland-plugins` для этого не нужен;
- **W-w:** на первый заход — переключение всех режимов кроме floating (набор
  и порядок уточнить live), своей Lua-функцией/биндом: готового i3-цикла
  splith↔tabbed↔stacking нет; floating остаётся отдельно;
- **W-e:** отдельно спроектировать split (`dwindle.preserve_split`,
  `force_split`, `preselect`, `splitratio`; в master `addmaster`); ориентир —
  Qtile (`qtile/groups.py`/layout-виджет; привычный набор tiling + max);
- 10 столов — бинды `MOD+1..0`/`+SHIFT`, `workspace_rule` persistent;
  Lua-конфиг 0.57.2 (`hyprland.lua`, `hl.*`) проверить в live.

Эффекты (ориентир — qtile X11 + picom: `shadow=true`, `corner-radius=5`,
`frame-opacity=0.9`, `backend=egl`; рамки — qtile; полный набор сверить live):

- кандидаты Hyprland `decoration.*`: blur, скругления, тени, рамки/градиенты,
  прозрачность/dim, анимации; составить соответствие «picom/qtile → Hyprland»;
- на iGPU начинать с `new_optimizations=true`, `xray=false`, `kawase`,
  целочисленного scale, без `*angle loop` и тяжёлых blur-вариантов, мерить FPS;
  конкретные значения и включение — только после live-замеров;
- окончательные список/порядок W-w, Lua-функции, W-e и параметры эффектов не
  фиксируем до живой сессии; в `wm-parity.md` канон — после приёмки.

Сквозные правила:

- один чек-лист приёмки (§7 `wm-parity.md`) на каждом окружении;
- порталы подбирать под композитор (`xdg-desktop-portal-wlr` для sway,
  `-hyprland` для Hyprland), не держать конкурирующие бэкенды;
- на встроенной графике замерить blur и QML-оболочку (шаги 2–4).

## Критерии выбора (что болит в qtile-Wayland)

- эффекты: blur, скругления, тени, анимации;
- мост буфера X11↔Wayland;
- настройка NumLock и чтение раскладки через IPC;
- блокировка экрана по клавише (idle и автоблок не нужны);
- шаринг экрана через портал;
- сохранение привычных клавиш и структуры `~/.config` (см. `wm-parity.md` §2).

## Что будет стоить переход

Новый конфиг WM, панель/оболочка, ветки скриптов и новая приёмка — план по
§4 `wm-parity.md`, проверка по §7. Отдельное согласование обязательно;
AUR — по общему правилу: минимум и отдельное согласие.

Мышь с клавиатуры (`W-Home`, `xdotool`) в новых WM не делаем — остаётся
только в qtile X11 и i3.
