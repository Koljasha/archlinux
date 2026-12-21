# Направления развития окружения (идеи и согласованные планы)

Идеи и планы/решения. Текущее состояние и контракты — `wm-parity.md`:
сессии/версии §1, sway/hyprland/niri §3.4–3.6, панель §2.5, клавиши §2.1;
матрица клавиш — `wm-keys.md`. Внешние факты каталога — снимок без живой
проверки: перед установкой сверить сайт/README, `pacman -Si`/AUR (имена и
наличие могут меняться) и команду запуска. План ниже согласован; каталог — идеи.

## Сессии для оболочек (согласованный план: dux-shell, Noctalia)

Waybar — рабочая панель, не заменяется (канон — `wm-parity.md` §2.5); оболочки
добавляются параллельно. Текущая `Wayland • Hyprland • Waybar` в
`/usr/share/wayland-sessions/` остаётся эталонной. Параллельные shell-сессии —
очередь проверки, не вердикт: `Hyprland + dux-shell` и `Hyprland + Noctalia`
отдельно. Шелам — свои `.desktop` там же (`Wayland • Hyprland • dux-shell`,
`Wayland • Hyprland • Noctalia`) с
`Exec=env HYPR_SHELL=dux|noctalia start-hyprland` (или wrapper): LightDM
исполняет `Exec` как argv, не через shell — без `env`/обёртки переменная не
передаётся. Стандарт полей — `wm-parity.md` §1; смена композитора не нужна.

Общий Hyprland-конфиг, клавиши и обои не раздваиваются; ветвление по
`HYPR_SHELL` в `scripts/autostart.sh` и `hyprland.lua` (`wm-parity.md` §2.6,
§3.5): не запускать waybar, `taskbar.py`/`wsbar.py`, `dunst`; запускать
`dms run` / `noctalia` (команда dux-shell по снимку). Владение слоями —
инвариант в разделе «dux-shell». Бинды старого стека (`W-Pause` → `lock`,
`dunstctl`) адаптировать или отключить; `WM_NAME=hyprland`; env при нужде
импортировать в systemd --user (`wm-parity.md` §2.6, §2.10). Сессионные файлы
при упаковке дублируются в `files/sessions/` слепка и копируются `packages` —
слепок не трогать без явной команды (`wm-parity.md` §1, §4.3). Обе кандидатки
пока не установлены.

Smoke перед приёмкой shell-сессии: нет дублей баров/уведомлений, `W-C-b`,
`W-c`, календарь, громкость/яркость, lock, столы, taskbar, переключение сессии
LightDM; waybar-сессия — эталон. TODO: производительность оболочек на iGPU
(dux-shell/QML Quickshell, Noctalia) не мерилась — замерить до приёмки;
blur на iGPU выключен (`wm-parity.md` §3.5/§7.2).

## Каталог идей (снимок, не согласованный план)

Принятые Sway/Hyprland/Niri — не кандидаты, а текущие WM (`wm-parity.md`
§3.4–3.6, §7). Исключены: Yambar (не развивается), HyprPanel (maintenance,
архивация; преемник Wayle), Ax-Shell (архивирован; преемник Ambxst). Проекты
ниже активны по снимку.

Оболочки целиком (замена waybar + lock/уведомлений/лаунчера), очередь проверки:

1–2. **dux-shell** и **Noctalia** — паритет, одного класса, вместе не ставить;
   детали и ссылки — в разделах «dux-shell» и «Noctalia» ниже.
3. **Caelestia** (`caelestia-shell`) — активный, красивый; только Hyprland + AUR,
   для niri не подходит; эксперимент.
4. **Wayle** (`wayle`/`wayle-bin`) — Rust/GTK4, преемник HyprPanel; Hyprland/
   Niri/Mango, Sway «скоро»; AUR, молодой — наблюдаем.
5. **Ambxst** — Python/Fabric, преемник Ax-Shell, Hyprland-only, нет в Arch/AUR.

Панели (замена только waybar), ранжирование:

1. **Waybar** — текущая панель sway/Hyprland/niri (`wm-parity.md` §2.5), эталон.
2. **Ironbar** (`extra`) — запасная при ограничениях кастомного taskbar
   (10 слотов, глифы вместо иконок); попапы, богатые модули, CSS.
3. **nwg-panel** (`extra`) — GUI-настройка, тяжелее, GTK3, niri не заявлен.
4. **SFWBar** (`AUR`) — stacking-композиторы, под наш тайлинг/10 столов не годится.
5. **Eww** (`AUR`) — конструктор виджетов, не панель; для экспериментов.
6. **Zebar** (`zebar-bin`, `AUR`) — кроссплатформенный нишевый бар.

Фреймворки: Quickshell (`extra`) — база dux-shell/Caelestia, не оболочка;
AGS + Astal (`AUR`, `ags`) — конструктор своего GTK-shell.

Композиторы-идеи (не приняты): **Mango** — очень активен, но модель тегов вместо
10 именованных столов (менять инвариант); **Scroll** (`sway-scroll`, AUR) —
лента в Sway-конфиге, альтернатива уже реализованному niri (§7.3); **Umbriel** —
нативная пара с Noctalia, но молодой, свой umbrielfx и своя модель раскладок.
Малый интерес: **labwc** (у нас уже Openbox X11), **River** (модульный,
сложнее), **DWL** (минимализм+патчи), **Miracle WM** (Mir, AUR), **Wayfire**
(3D-эффекты, не наш стиль).

### dux-shell (ранее DankMaterialShell/DMS)

<https://github.com/duxlabs-dev/dux-shell> — оболочка на Quickshell (Go,
dux-qt-base) для Wayland-композиторов, не WM: заменяет waybar, swaylock,
swayidle, mako, fuzzel, polkit и обвязку (панель, лаунчер, уведомления, MPRIS,
календарь, буфер, lock/idle, темы от обоев, плагины); niri/Hyprland/Sway и др.,
MIT. Конфиг — `settings.json` + `config.d`; виджеты — QML-плагины в
`~/.config/dms/plugins/`; раскладка — widget editor / опции виджета / bar layout
(точной схемы JSON на монитор нет — не выдумывать); Hyprland 0.55+ включая
Lua-конфиг. Пути и схема — по снимку.

Инвариант (единственная формулировка): оболочка сама владеет bar/lock/idle/
уведомлениями/буфером/OSD — `mako`/`dunst` вместе с ней не держать (иначе дубли
уведомлений и блокировок). Waybar — только панель, dux-shell/Noctalia —
оболочка целиком; оболочки одного класса взаимно исключаются; привязка к своим
компонентам — плата за один стек.

### Noctalia

<https://github.com/noctalia-dev/noctalia> (ранее `noctalia-shell`) — другая
Wayland-оболочка, не dux-shell: свой рендер на Wayland/OpenGL ES без Qt/GTK,
TOML с hot reload и GUI-overrides, MIT. Бары top/bottom/left/right с упорядоченными
lanes start/center/end, несколько баров, пер-мониторные оверрайды/группы; dock,
лаунчер, control center, уведомления, обои, lock, session, буфер, OSD, трей,
desktop widgets; niri, Hyprland, Sway, Scroll, Mango, labwc, dwl, Umbriel. Свои
виджеты — Luau-плагины или встроенные `text`/`custom_button`. Не композитор;
занимает те же слои, что dux-shell, — см. инвариант выше; нативная пара с Umbriel.

## Что будет стоить переход

Новый конфиг WM, панель/оболочка, ветки скриптов и новая приёмка — план по
`wm-parity.md` §4, проверка §7; отдельное согласование обязательно, AUR — по
§4.1 (минимум и отдельное согласование). Niri уже прошёл этот путь (§3.6, §7.3).
Канон клавиш и мыши с клавиатуры — `wm-parity.md` §2.1, §6.1.
