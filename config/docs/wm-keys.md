# Единая таблица клавиш: X11 и Wayland

Назначение: каноническая матрица клавиш для шести WM — Sway, i3, Hyprland,
Qtile, Niri, Openbox (строки — действия, столбцы — WM). Источник — конфиги
(ниже), не память; канон — `wm-parity.md` §2.1, идеи — `wm-ideas.md`; файл их не заменяет.

## Обозначения

- `W` = Super/Mod4, `A` = Alt/Mod1, `C` = Ctrl, `S` = Shift; `W-S-q` = W+Shift+q.
- `W-1…W-0` — столы 1…10 (`0` — десятый); `W-S-Space` = W+Shift+Space.
- `W-S-/` — физический ключ слеша US-раскладки (мнемоника `W-?`), работает в
  русской раскладке: бинды во всех шести WM резолвятся по первой/US-раскладке
  (`wm-parity.md` §2.1).
- `—` — биндинга нет; `(X11)` — только X11 (у Qtile `x11_only()`); `да` —
  та же команда из описания/первого WM (исключения Openbox — в таблице и
  примечаниях); `locked` — работает при заблокированном экране. Полностью
  одинаковые строки вынесены сюда: `W-S-z` яркость, `W-C-t` температура,
  `W-z` громкость, `W-s`/`W-S-s` пароли, `W-S-n`/`W-C-n` уведомления,
  `W-S-v`/`W-S-u` VPN/обновления, `W-C-Return` ranger, `W-b` firefox, `W-t` htop.
- Раскладка — `A-Shift` (XKB `grp:alt_shift_toggle`) во всех шести WM;
  `A-S-Tab` убран везде (конфликт с XKB), `A-Tab` оставлен. Клик по индикатору
  (`~/.config/scripts/keyboard.sh change`) есть в waybar (sway/hypr/niri) и
  QtileBar; `polybar [module/xkeyboard]` (i3/Openbox) без обработчика клика.
  В Wayland `A-Shift` — основной путь, клик меняет порядок через IPC.
- XF86 во всех WM: `Explorer` → pcmanfm, `HomePage` → chrome, `Mail` → obsidian,
  `Tools` → Telegram, `Calculator` → gnome-calculator.

## Источники и обновление

- Sway: `~/.config/sway/{keys.conf,input.conf,config,apps.conf}`.
- i3 (`~/.config/i3`): `{keys.conf,config,apps.conf}`.
- Hyprland: `~/.config/hypr/{keys.lua,input.lua,apps.lua,workspaces.lua,layout-cycle.sh}`.
- Qtile: `~/.config/qtile/{keys.py,groups.py,common.py,config.py}`.
- Niri: `~/.config/niri/keys.kdl`, `cycle-window.sh`, `focus-workspace.sh`,
  `overview-zoom.sh` (масштаб обзора).
- Openbox: `~/.config/openbox/{keyboard.xml,mouse.xml,rc.xml}`.
- Метки столов 1…10: `~/.config/scripts/settings.sh`.
- Общий слой: `~/.config/scripts/wm-floating.sh` (пакет `wm_floating/`),
  `~/.config/scripts/wm-cascade.sh` (пакет `wm_cascade/`); имена — канон
  `global-engineering`: Python `snake_case`, shell `kebab-case` (§2.3 `wm-parity.md`).

Порядок правки: конфиг WM → эта таблица; семантику сверять с `wm-parity.md` §2.1.

## 1. Основное

| Действие | Sway | i3 | Hyprland | Qtile | Niri | Openbox |
|---|---|---|---|---|---|---|
| Закрыть окно | `W-S-q` | `W-S-q` | `W-S-q` | `W-S-q` | `W-S-q` | `W-S-q`, `A-F4` |
| Перезагрузить конфиг | `W-S-r` | `W-S-r` | `W-S-r` | `W-S-r` | `W-S-r` (load-config-file) | `W-S-r` |
| Перезапустить WM | — | `W-C-r` | — | `W-C-r` (X11) | — | `W-C-r` |
| Перезапустить панель | `W-r` | `W-r` | `W-r` | — | `W-r` | `W-r` |
| Перезапустить вотчер раскладки | — | — | — | — | `W-C-r` (`layout_watch.py restart`) | — |
| Меню питания | `W-S-p` | `W-S-p` | `W-S-p` | `W-S-p` | `W-S-p` | `W-S-p` |
| Выход из WM | `W-C-p` | `W-C-p` | `W-C-p` | `W-C-p` | `W-C-p` | `W-C-p` |
| Перезапуск picom | — | `W-p` | — | `W-p` (X11) | — | `W-p` |
| Голосовой ввод | `W-Insert`, `W-F1` | да | да | да | да | `W-Insert` |
| Блокировка экрана | `W-Pause` | `W-Pause` | `W-Pause` | `W-Pause` | `W-Pause` | `W-Pause` |
| Блокировка клавиатуры | — | `W-S-Pause` | — | `W-S-Pause` (X11) | — | `W-S-Pause` |
| Смена обоев | `W-C-b` | `W-C-b` | `W-C-b` | `W-C-b` | `W-C-b` | `W-C-b` |
| Перезагрузка системы | `W-A-C-Delete` | `W-A-C-Delete` | `W-A-C-Delete` | `W-A-C-Delete` | `W-A-C-Delete` | `W-C-A-Delete` |
| `xkill` | — | `C-A-Delete` | — | `C-A-Delete` (X11) | — | `C-A-Delete` |
| Рука мыши | — | `W-C-m` | — | `W-C-m` (X11) | — | `W-C-m` |
| Кнопка прокрутки мыши | — | `W-S-m` | — | `W-S-m` (X11) | — | — |

## 2. Меню и запуск

| Действие | Sway | i3 | Hyprland | Qtile | Niri | Openbox |
|---|---|---|---|---|---|---|
| dmenu (`dmenu_run`) | — | `W-d` | — | `W-d` | — | `W-d` |
| Меню (`menu.sh`) | `W-grave` | `W-grave` | `W-grave` | `W-grave` | `W-grave` | `W-grave` |
| rofi drun | `W-a` | `W-a` | `W-a` | `W-a` | `W-a` | `W-a` |
| rofi run | `W-S-a` | `W-S-a` | `W-S-a` | `W-S-a` | `W-S-a` | `W-S-a` |
| rofi window | `W-Tab` | `W-Tab` | `W-Tab` | `W-Tab` | `W-Tab` | `W-Tab` |
| Шпаргалка клавиш (`wm-cheatsheet.sh`) | `W-S-/` | `W-S-/` | `W-S-/` | `W-S-/` | `W-S-/` | `W-S-/` |
| Следующее окно (`A-Tab`) | `wm-cascade.sh focus-next sway` (каскад: floating + raise; иначе `focus next`) | `A-Tab` (каскад: focus + raise, нативно) | A-Tab: каскад `cycle_next()` + `alter_zorder top`, иначе `cycle_next({tiled=true})` | `alt_tab_next` (каскад: focus + `bring_to_front`, иначе `layout.next()`) | `cycle-window.sh next` (каскад: focus + raise) | `NextWindow` |

## 3. Раскладки, группы, вкладки

| Действие | Sway | i3 | Hyprland | Qtile | Niri | Openbox |
|---|---|---|---|---|---|---|
| `W-w` | split↔tabbed (`waybar/layout.sh click sway` → `wm-floating.sh layout sway toggle` + сигнал 10 Waybar; при каскаде — сохранённый layout) | tabbed↔split (`wm-floating.sh layout i3`; при каскаде — сохранённый layout) | cycle: max↔non-max | `next_layout`: Columns↔Max (в т.ч. при всех плавающих; MyLayout Button1/3) | `layout.sh click niri` | — |
| `W-S-w` | `split v` | `split v` | `toggle-pair`: niri-max↔tiling-max | — | `layout.sh preset niri` | — |
| `W-C-w` | `split h` | `split h` | — | — | — | — |
| `W-e` | toggle split | toggle split | `group.toggle()` | `toggle_split()` | tabbed-колонка | — |
| `W-[` / `W-]` | — | — | — | — | consume/expel | — |
| `W-S-f` | `wm-floating.sh toggle-active sway` | `wm-floating.sh toggle-active i3` | `wm-floating.sh toggle-active hyprland` | `toggle_floating_uniform` | `wm-floating.sh toggle-active niri` | — |
| `W-C-o` | fullscreen toggle | `fullscreen toggle` | `window.fullscreen toggle` | toggle fullscreen | `fullscreen-window` | — |
| `W-C-f` | `wm-floating.sh toggle-all sway` | `wm-floating.sh toggle-all i3` | `wm-floating.sh toggle-all hyprland` | `toggle_floating_all_now` | `wm-floating.sh toggle-all niri` | — |
| `W-Space` | — | — | — | `normalize()` | обзор | показать рабочий стол |
| `W-S-Space` | режим resize | режим resize | сабмап resize | аккорд resize | — | UnmaximizeFull + MoveResizeTo 100% (не max) |
| `W-C-Space` | режим gaps | режим gaps | сабмап gaps | аккорд gaps | — | — |
| `W-m` (свернуть) | — | — | — | `toggle_minimize()` | — | — |
| `W-minus`/`W-equal` | — | — | — | — | zoom обзора (0.25…0.75, шаг 0.05, 11 значений, `repeat=false`, только в обзоре) | — |

## 4. Фокус, перемещение, размер

| Действие | Sway | i3 | Hyprland | Qtile | Niri | Openbox |
|---|---|---|---|---|---|---|
| Фокус `W-↑↓←→` / `W-HJKL` | focus | focus | focus / группа / monocle | `layout.*` | column / window focus | — |
| Перенос `W-S-↑↓←→` / `W-S-HJKL` | move | move | `window.move` | shuffle | move column / window | — |
| Размер `W-C-↑↓←→` / `W-C-HJKL` | 5 px | 5 px | ±5 relative | 5 логич. px | ±5 логич. px | — |
| Snap половин `W-S-↑↓←→` | — | — | — | — | — | ←/→ 50%, ↑/↓ 50% |

Стрелки и `HJKL` в строке — эквиваленты; у Niri `←/→` — колонки, `↑/↓` — окна
внутри колонки. У Hyprland `↑/↓` в группе листают вкладки, в monocle — цикл по
тайловым окнам, иначе — направленный фокус.

## 5. Столы 1–10 и скретчпад

| Действие | Sway | i3 | Hyprland | Qtile | Niri | Openbox |
|---|---|---|---|---|---|---|
| `W-1…W-0` — стол 1…10 | да | да | да | да | да | только `W-1…4`, `W-F1…4` |
| `W-S-1…0` — перенести | да | да | да | да | да | только `W-S-1…4` |
| `A-C-←/→` (`h/l`) — соседний стол | prev/next_on_output | prev/next_on_output | `m-1`/`m+1` | prev/next_group | focus-workspace.sh | `C-A-←/→` |
| `A-C-↓/↑` (`j/k`) — перенести | workspaces.sh | move-window.sh | workspaces.sh | move prev/next group | workspaces.sh | `C-A-↓/↑` |
| `W-x` — меню столов | да | да | да | да | да | да |
| `W-S-x` — меню переноса | да | да | да | да | да | да |
| `W-BackSpace` — показать | scratchpad show | scratchpad show | special workspace | dropdown | — | — |
| `W-S-BackSpace` — в скретчпад | да | да | special:scratchpad | — | — | — |

## 6. Управление и система

| Действие | Sway | i3 | Hyprland | Qtile | Niri | Openbox |
|---|---|---|---|---|---|---|
| Буфер `W-c` | clipboard.sh | clipmenu | clipboard.sh | clipmenu (X11) / clipboard.sh (Wayland) | clipboard.sh | clipmenu |
| XF86 громкость ±5% / mute | pactl, locked | pactl | pactl, locked | pactl | pactl, locked | pactl |
| XF86 яркость ±5% | — | — | brightnessctl, locked | — | brightnessctl, locked | — |
| `Print` / `W-Print` / `W-S-Print` | full/region/edit | да | да | да | да | да |

## 7. Приложения и Fn-клавиши

| Действие | Sway | i3 | Hyprland | Qtile | Niri | Openbox |
|---|---|---|---|---|---|---|
| `W-Return` — терминал | shell.sh alacritty | да | да | да | да | alacritty |
| `W-S-Return` — терминал 2 | shell.sh terminator | да | да | да | да | terminator -m |

## 8. Мышь и специальные режимы

| Действие | Sway | i3 | Hyprland | Qtile | Niri | Openbox |
|---|---|---|---|---|---|---|
| `W` + перетаскивание: move/resize | floating_modifier | floating_modifier | mouse:272/273 | Drag Button1/3 | нативные `W-LMB` move / `W-RMB` resize (Niri `Mod=Super`; с `Ctrl`, §2.9) | `A-Left`/`A-Right` |
| Мышь с клавиатуры | — | `W-Home` | — | `W-Home` (X11) | — | — |
| `A-Up`/`A-Down` — столы (мышь) | — | — | — | — | — | prev/next |

## Различия и примечания

Канон биндингов, шага ресайза, X11/Wayland-ветвлений и `x11_only()` —
`wm-parity.md` §2.1, §3.1, §5; ниже — только то, что в таблице не вмещается.

- `W-S-f` = Super+Shift+f (не `Ctrl`: `Super+Ctrl+ЛКМ` — хорда `evdev-remap`, §2.9),
  активное окно; `W-C-f` / `` — каскад (`wm-parity.md` §2.1.2/§2.1.3); `W-C-o` —
  fullscreen в пяти WM (перемещено с `W-C-f`; Openbox — §3.3).
- `W-w` (Sway: `waybar/layout.sh click sway` → `wm-floating.sh layout sway toggle` + сигнал 10;
  i3: `wm-floating.sh layout i3`) и клик иконки при каскаде переключают сохранённый
  layout (иконка — `wm-floating.sh layout <wm> state`); `W-e` не оборачивается.
- Qtile: без отдельного состояния layout; `W-w` (`next_layout()`) и MyLayout Button1/3
  работают при всех плавающих, `W-e` без визуального эффекта (§3.1).
- У Niri `W-C-r` (`layout_watch.py restart`, `repeat=false`) перезапускает вотчер
  раскладки, а `W-r` — только панель (§1); `W-S-/` во всех шести WM открывает
  шпаргалку `wm-cheatsheet.sh` (§2).
- `A-Tab` в активном каскаде (§2.1.3 `wm-parity.md`, `wm-cascade-check.md` §6):
  обход участников с wrap + подъём окна наверх; вне каскада — прежний focus-only
  цикл раскладки. Sway — `wm-cascade.sh focus-next sway`, Hyprland — условная
  функция по `_G.hypr_cascade`, Qtile — `alt_tab_next`; i3/Niri нативно,
  Openbox не участвует.
- Сабмапы: Sway/i3 — `mode`, Hyprland — `submap`, Qtile — `KeyChord`, у Niri нет.
- Openbox: `W-F1…F4` — столы, не голос; `A-S-Up`/`A-S-Down` мышью не биндятся
  (конфликт с `A-Shift`, в `mouse.xml` закомментированы).
