# Направления развития koljasha_de (идеи, не решения)

Идеи, не решения; ничего не установлено. Текущая конфигурация — Qtile в X11
и Wayland (`wm-parity.md`); ниже — направления и порядок работ.

## Кандидаты

### sway

Прямая замена i3 в Wayland (wlroots): конфиг переносится из `~/.config/i3`
почти дословно (`bindsym`, `exec`, `for_window`), IPC — `swaymsg`.
Пакеты в `extra`: `sway`, `waybar`, `swaybg`. Эффектов нет, моста буфера
X11↔Wayland нет. Панель — waybar (`sway/workspaces`, `sway/mode`, `tray`).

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

### waybar

Статус-бар для Wayland (C++, layer-shell), замена polybar. Модули — CSS/JSON,
клики — через IPC композитора или скрипты. Под qtile запускается, но нет
нативных столов: qtile не реализует ext-workspace-v1. waybar — панель для
sway и Hyprland (`sway/*`, `hyprland/*`); под qtile — компромисс.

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
(niri/Hyprland/Sway).

## Порядок работ

Каждое окружение — постоянное: предыдущие сессии не удаляются (выбор
в LightDM), снимок конфигов — по §0/§2.0 `wm-parity.md`, откат через git.

1. **sway + waybar** — полноценное окружение `koljasha_de`, не эксперимент:
   привычная модель i3, панель waybar, нативные столы, портал `-wlr`.
2. **Hyprland + waybar** — добавляет эффекты (blur, скругления, тени,
   анимации), мост буфера X11↔Wayland, богатый IPC. waybar-конфиг
   переносится с заменой `sway/*` на `hyprland/*`.
3. **Hyprland + dux-shell** — меняем только оболочку: dux-shell сам владеет
   lock/idle/уведомлениями/буфером, не держать рядом `mako`/`dunst`.
4. **niri + dux-shell** — только если нужна лента: у niri нет фиксированных
   10 столов, инвариант §2.2 и `workspaces.sh` один-в-один не переносятся.

### Шаг 1: sway + waybar (план)

Пакеты: `sway`, `waybar`, `swaybg`. Уже стоят: `swaylock`, `rofi`,
`wl-clipboard`, `cliphist`, `grim`, `slurp`, `swappy`, `gammastep`.

Конфиги: `~/.config/sway/config` — из `~/.config/i3/config`;
`~/.config/waybar/` — `config` и `style.css` в палитре §2.4.

Скрипты: `sway` в реестр и ветки `wm.sh` (выход, столы `swaymsg -t
get_workspaces`, обои через `swaybg`, `wm_bar_kind` → `waybar`, `wm_bar_start`);
формат обновлений — ветка `waybar` в `updates.sh`/`vpn_singbox.sh`.
Wrapper `~/.config/sway/autostart.sh` → `scripts/autostart.sh sway`;
`session-type.sh` не правится (`WM_BACKENDS`). `menu.sh`, `calendar.sh`,
`utils.sh lock` не трогать.

Трекбол — обязательный пункт (§2.9 `wm-parity.md`) для любого Wayland-
окружения, не только sway: блок `input <identifier> { … }` на каждое
устройство, идентификатор — `swaymsg -t get_inputs`; X11-эталон
`70-trackball.conf` не трогать.

Не делаем: авто-блокировку и idle (`swayidle` не ставим), «мышь
с клавиатуры», эффекты и анимации.

Приёмка: §7 `wm-parity.md` целиком; отдельно — трекбол через
`swaymsg -t get_inputs`, трей waybar (SNI), 10 столов, session-файл
в LightDM, панель в палитре, `sway -C -c ~/.config/sway/config` без ошибок.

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
