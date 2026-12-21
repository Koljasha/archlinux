# Единая таблица клавиш: X11 и Wayland

Назначение: одна таблица горячих клавиш для всех шести WM — Sway, i3,
Hyprland, Qtile, Niri и Openbox. Строки — действия, столбцы — WM. Прочерк
`—` означает, что в конфиге этой WM такого биндинга нет.

Источник — фактические конфиги (список ниже), а не память. Канонические
инварианты и происхождение биндингов — `~/.config/docs/wm-parity.md`, §2.1,
идеи — `~/.config/docs/wm-ideas.md`. Этот файл их не заменяет.

## Обозначения

- `W` = Super/Mod4, `A` = Alt/Mod1, `C` = Ctrl, `S` = Shift.
- `W-S-q` — W + Shift + q; `W-1…W-0` — столы 1…10 (клавиша `0` — десятый).
- `W-S-Space` = W + Shift + Space; `W-Space` = W + Space.
- `—` — биндинг отсутствует; `(X11)` — только в X11-сессии (Qtile: `x11_only()`).
- Раскладка переключается по `A-Shift` на уровне XKB (`grp:alt_shift_toggle`)
  во всех шести WM. `A-S-Tab` убран везде, чтобы не конфликтовать с XKB;
  `A-Tab` оставлен во всех WM.
- Клик по индикатору раскладки вызывает `~/.config/scripts/keyboard.sh change`;
  в Wayland `A-Shift` — основной путь, клик меняет порядок через IPC.

## Источники и обновление

- Sway: `~/.config/sway/{keys.conf,input.conf,config,apps.conf}`.
- i3 (`~/.config/i3` — симлинк): `{keys.conf,config,apps.conf}`.
- Hyprland: `~/.config/hypr/{keys.lua,input.lua,apps.lua,workspaces.lua,
  layout-cycle.sh}`.
- Qtile: `~/.config/qtile/{keys.py,groups.py,common.py,config.py}`.
- Niri: `~/.config/niri/keys.kdl` и `overview-zoom.sh` для масштаба обзора.
- Openbox: `~/.config/openbox/{keyboard.xml,mouse.xml,rc.xml}`.
- Метки столов 1…10: `~/.config/scripts/settings.sh`.

Порядок правки: сначала конфиг WM, затем эта таблица; семантику сверять с
`wm-parity.md` §2.1. Живые отличия бэкендов описаны в конце.

## 1. Основное

| Действие | Sway | i3 | Hyprland | Qtile | Niri | Openbox |
|---|---|---|---|---|---|---|
| Закрыть окно | `W-S-q` | `W-S-q` | `W-S-q` | `W-S-q` | `W-S-q` | `W-S-q`, `A-F4` |
| Перезагрузить конфиг | `W-S-r` | `W-S-r` | `W-S-r` | `W-S-r` | `W-S-r` (load-config-file) | `W-S-r` |
| Перезапустить WM | — | `W-C-r` | — | `W-C-r` (X11) | — | `W-C-r` |
| Перезапустить панель | `W-r` | `W-r` | `W-r` | `W-r` | `W-r` | `W-r` |
| Меню питания | `W-S-p` | `W-S-p` | `W-S-p` | `W-S-p` | `W-S-p` | `W-S-p` |
| Выход из WM | `W-C-p` | `W-C-p` | `W-C-p` | `W-C-p` | `W-C-p` | `W-C-p` |
| Перезапуск picom | — | `W-p` | — | `W-p` (X11) | — | `W-p` |
| Голосовой ввод | `W-Insert`, `W-F1` | `W-Insert`, `W-F1` | `W-Insert`, `W-F1` | `W-Insert`, `W-F1` | `W-Insert`, `W-F1` | `W-Insert` |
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
| Следующее окно | `A-Tab` | `A-Tab` | `A-Tab` | `A-Tab` | `A-Tab` | `A-Tab` |
| `A-S-Tab` (убрано) | — | — | — | — | — | — |

## 3. Раскладки, группы, вкладки

| Действие | Sway | i3 | Hyprland | Qtile | Niri | Openbox |
|---|---|---|---|---|---|---|
| `W-w` | split↔tabbed (`layout.sh`) | tabbed↔split | cycle: max↔non-max | `next_layout`: Columns↔Max | `layout.sh click niri` | — |
| `W-S-w` | `split v` | `split v` | `toggle-pair`: niri-max↔tiling-max | — | `layout.sh preset niri` | — |
| `W-C-w` | `split h` | `split h` | — | — | — | — |
| `W-e` | toggle split | toggle split | `group.toggle()` | `toggle_split()` | tabbed-колонка | — |
| `W-[` / `W-]` | — | — | — | — | consume/expel | — |
| `W-S-f` | float toggle | float toggle | float toggle | toggle floating | float toggle | — |
| `W-C-f` | fullscreen | fullscreen | fullscreen | toggle fullscreen | fullscreen | — |
| `W-Space` | — | — | — | `normalize()` | обзор | показать рабочий стол |
| `W-S-Space` | режим resize | режим resize | сабмап resize | аккорд resize | — | max на 100% |
| `W-C-Space` | режим gaps | режим gaps | сабмап gaps | аккорд gaps | — | — |
| `W-m` (свернуть) | — | — | — | `toggle_minimize()` | — | — |
| `W-minus`/`W-equal` | — | — | — | — | zoom обзора | — |

## 4. Фокус, перемещение, размер

| Действие | Sway | i3 | Hyprland | Qtile | Niri | Openbox |
|---|---|---|---|---|---|---|
| Фокус `W-↑↓←→` / `W-HJKL` | focus | focus | focus / группа / monocle | `layout.*` | column / window focus | — |
| Перенос `W-S-↑↓←→` / `W-S-HJKL` | move | move | `window.move` | shuffle | move column / window | — |
| Размер `W-C-↑↓←→` / `W-C-HJKL` | 5 px | 5 px | ±5 relative | 5 логич. px | ±5 единиц | — |
| Snap половин `W-S-↑↓←→` | — | — | — | — | — | ←/→ 50%, ↑/↓ 50% |

Стрелки и `HJKL` в строке — эквивалентные клавиши; у Niri `←/→` — колонки,
`↑/↓` — окна внутри колонки. У Hyprland `↑/↓` в группе листают вкладки,
в monocle — цикл по тайловым окнам, иначе — направленный фокус.

## 5. Столы 1–10 и скретчпад

| Действие | Sway | i3 | Hyprland | Qtile | Niri | Openbox |
|---|---|---|---|---|---|---|
| `W-1…W-0` — стол 1…10 | да | да | да | да | да | только `W-1…4`, `W-F1…4` |
| `W-S-1…0` — перенести | да | да | да | да | да | только `W-S-1…4` |
| `A-C-←/→` (`h/l`) — соседний стол | prev/next_on_output | prev/next_on_output | `m-1`/`m+1` | prev/next_group | focus-workspace.sh | `C-A-←/→` |
| `A-C-↓/↑` (`j/k`) — перенести | workspaces.sh | move-window.sh | workspaces.sh | move prev/next group | workspaces.sh | `C-A-↓/↑` |
| `W-x` — меню столов | да | да | да | да | да | — |
| `W-S-x` — меню переноса | да | да | да | да | да | — |
| `W-BackSpace` — показать | scratchpad show | scratchpad show | special workspace | dropdown | — | — |
| `W-S-BackSpace` — в скретчпад | да | да | special:scratchpad | — | — | — |

## 6. Управление и система

| Действие | Sway | i3 | Hyprland | Qtile | Niri | Openbox |
|---|---|---|---|---|---|---|
| Яркость `W-S-z` | да | да | да | да | да | да |
| Температура `W-C-t` | да | да | да | да | да | да |
| Громкость `W-z` | да | да | да | да | да | да |
| Буфер `W-c` | clipboard.sh | clipmenu | clipboard.sh | clipmenu / clipboard.sh | clipboard.sh | clipmenu |
| Пароли `W-s` / `W-S-s` | да | да | да | да | да | да |
| Уведомления `W-S-n` / `W-C-n` | да | да | да | да | да | да |
| VPN `W-S-v`, обновления `W-S-u` | да | да | да | да | да | да |
| XF86 громкость ±5% / mute | pactl, locked | pactl | pactl, locked | pactl | pactl, locked | pactl |
| XF86 яркость ±5% | — | — | brightnessctl | — | brightnessctl | — |
| `Print` / `W-Print` / `W-S-Print` | full/region/edit | full/region/edit | full/region/edit | full/region/edit | full/region/edit | full/region/edit |

## 7. Приложения и Fn-клавиши

| Действие | Sway | i3 | Hyprland | Qtile | Niri | Openbox |
|---|---|---|---|---|---|---|
| `W-Return` — терминал | shell.sh alacritty | shell.sh alacritty | shell.sh alacritty | shell.sh alacritty | shell.sh alacritty | alacritty |
| `W-S-Return` — терминал 2 | terminator | terminator | terminator | terminator | terminator | terminator -m |
| `W-C-Return` — ranger | да | да | да | да | да | да |
| `W-b` — firefox | да | да | да | да | да | да |
| `W-t` — htop | да | да | да | да | да | да |
| `XF86Explorer/HomePage/Mail/Tools/Calculator` | pcmanfm / chrome / obsidian / Telegram / calc | те же | те же | те же | те же | те же |

## 8. Мышь и специальные режимы

| Действие | Sway | i3 | Hyprland | Qtile | Niri | Openbox |
|---|---|---|---|---|---|---|
| `W` + перетаскивание: move/resize | floating_modifier | floating_modifier | mouse:272/273 | Drag Button1/3 | — | `A-Left`/`A-Right` |
| Мышь с клавиатуры | — | `W-Home` | — | `W-Home` (X11) | — | — |
| `A-Up`/`A-Down` — столы (мышь) | — | — | — | — | — | prev/next |
| `A-S-Up`/`A-S-Down` (мышь) | — | — | — | — | — | закомментировано |

## Различия и примечания

- `W-w`: Sway переключает split↔tabbed через `layout.sh`, i3 — tabbed↔split,
  Hyprland крутит пару текущего стола (scrolling/dwindle↔monocle), Qtile —
  `next_layout()` (Columns↔Max), Niri — пресет через `layout.sh`; Openbox — нет.
- `W-S-w`: у Sway/i3 это `split v`; у Hyprland — смена пары niri-max↔tiling-max
  (если сейчас monocle, раскладка не меняется); у Niri — пресет; у Qtile и
  Openbox биндинга нет.
- `W-e`: у Sway/i3 — ориентация сплита, у Hyprland — нативная группа (вкладки),
  у Qtile — стек внутри Columns, у Niri — tabbed-отображение колонки под фокусом.
- `A-Tab`: Sway/i3 — `focus next`, Hyprland — цикл только по tiled-окнам,
  Qtile — `layout.next()`, Niri — полный цикл через `cycle-window.sh`, Openbox —
  `NextWindow`. `A-S-Tab` не привязан нигде: `A-Shift` занят XKB.
- Размер: Sway/i3 меняют физические 5 px; Hyprland — relative ±5; Qtile —
  5 логических px, пересчитанных в единицы Columns (одинаково в X11 и Wayland);
  Niri — ±5 нативных единиц. У Openbox нет `W-C`-ресайза: `W-S-стрелки`
  раскладывают окно по половине экрана, `W-S-Space` — на весь экран.
- Сабмапы: Sway/i3 — `mode`, Hyprland — `submap`, Qtile — `KeyChord`; у Niri
  сабмапов, скретчпада и мыши с клавиатуры нет. `W-Space` в Niri — обзор,
  а `W-minus`/`W-equal` меняют только масштаб обзора (0.25…0.75, шаг 0.05,
  11 значений).
- `W-BackSpace`: Sway/i3 — scratchpad show, Hyprland — special workspace,
  Qtile — dropdown-терминал; Niri и Openbox — нет.
- X11/Wayland: i3 и Openbox — только X11; Sway, Hyprland, Niri — только Wayland;
  Qtile — оба бэкенда. `(X11)` у Qtile означает `x11_only()`: `W-C-r`, `W-p`,
  `W-S-Pause`, `C-A-Delete`, `W-C-m`/`W-S-m`, `W-Home`. `W-d` у Qtile не помечен
  `x11_only()`, хотя dmenu — X11-приложение.
- `W-S-r` у Niri — `niri msg action load-config-file` (плюс авто-reload файлов);
  Qtile в Wayland не может `restart()`, поэтому `W-C-r` остаётся только в X11,
  а у i3 и Openbox `W-C-r` — нативный Restart.
- Отличия Openbox: `W-F1…F4` — столы, а не голосовой ввод; переключение столов
  мышью — `A-Up`/`A-Down`, `C-A-Up`/`C-A-Down`; `A-S-Up`/`A-S-Down` в `mouse.xml`
  закомментированы из-за конфликта с переключением раскладки `A-Shift`.
- В Qtile Wayland буфер обмена — `clipboard.sh`, в X11 — `clipmenu`; в Sway,
  Hyprland и Niri — `clipboard.sh`; в i3 и Openbox — `clipmenu`.
