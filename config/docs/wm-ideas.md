# Направления развития koljasha_de (идеи, не решения)

Идеи, не решения. Установлены sway, waybar, swaybg, xdg-desktop-portal-wlr,
xorg-xwayland (шаг 1). Текущие сессии — X11: i3, openbox, qtile; Wayland:
qtile, sway (sway принят после живой проверки) — `wm-parity.md`; ниже —
направления и порядок работ.

## Кандидаты

### sway

Прямая замена i3 в Wayland (wlroots): конфиг разбит как в `~/.config/i3`
(`bindsym`, `exec`, `for_window`), IPC — `swaymsg`. Пакеты в `extra`
установлены: `sway` 1.12, `waybar` 0.16, `swaybg`, `xdg-desktop-portal-wlr`,
`xorg-xwayland`. Эффектов нет, моста буфера X11↔Wayland нет. Панель — waybar
(`custom/menu`, `custom/layout`, `custom/workspaces`, `sway/mode`,
`sway/workspaces`, `wlr/taskbar`, `custom/keyboard`, `tray`); подробности —
`wm-parity.md` §2.5, §3.4.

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

Ограничения: taskbar в tabbed/stacking показывает только активную вкладку
текущего стола; клики «предыдущий» не сделаны (факультатив); скорость скролла
Qtile W 0.37.1 недоступна. Приёмка — §7.1, уроки — §8 `wm-parity.md`.
Слепок `~/tmp/archlinux` — только по отдельному подтверждению.

### Шаг 2: Hyprland + waybar (чек-лист перед стартом)

Hyprland-специфика: модули `hyprland/*` вместо `sway/*` в waybar, портал
`-hyprland`, эффекты (blur/скругления/тени/анимации), мост буфера X11↔Wayland;
аналог `--to-code`, layer-shell/`y-offset`, скорость скролла трекбола и дубли
конфигов/скриптов проверять живой сессией. Общие правила — §7, §8.3, §4.3
`wm-parity.md`; чекбоксы §7 — на каждое окружение.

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
