# Каскад и новые окна: живая приёмка по всем WM

Единственный live-чек-лист для пяти тайлинговых WM (Niri, Hyprland, Sway, i3,
Qtile); Openbox не участвует. Шаги выполняет пользователь; агент не трогает живые
окна и `~/tmp/archlinux`. Контракт — `wm-parity.md` §2.1.3, §2.5.1; статус —
§7.1; механика Niri — `wm-niri-watch.md` §6–§8; клавиши — `wm-keys.md`;
изолированные рецепты и безопасность — `wm-isolated-test.md`.

## 0. Общие правила

- **Preflight (только чтение):** исходный стол/окна,
  `ls -l $XDG_RUNTIME_DIR/cascade-state-*.json` / `toggle-floating-layout-*.json`
  (фолбэк `/tmp/toggle-floating-<uid>/`); для Niri —
  `cat "$XDG_RUNTIME_DIR/niri-layout-watch/state.json"` и `pgrep -af 'layout_watch.py watch'`.
- **Сначала изоляция:** воспроизводимые рецепты — `wm-isolated-test.md` §2–§3;
  живой фолбэк — только если изоляция WM невозможна (`wm-isolated-test.md` §4).
- **Живая безопасность:** тестовый стол/группа временный; окна по одному,
  **точные PID**, закрывать `kill <pid>`, не `pkill`/`killall` (убийство по имени
  уже закрывало живые терминалы пользователя — `wm-isolated-test.md` §1);
  не запускать валидаторы в живом env; не писать в `~/tmp/archlinux` и
  `~/.config/opencode`.
- **Геометрия (1920×1080):** 75% = 1440×810 по центру (240,135); каскад 3 окон —
  1440×810 со сдвигом 60×34, активное последним/сверху; новое в каскаде — 75% по
  центру, top/фокус. `EXCLUDE_PATTERNS` (`pinentry*`, `gnome-calculator`,
  `gnome-screenshot`, `flameshot`, `ueberzugpp_*`) и fullscreen не затрагиваются
  (Niri 26.12: best-effort). `W-C-f` = клик ``, `W-C-o` = fullscreen,
  `W-S-f` = одно окно; состояние 0600 (схема, приватность, stale, направление
  клика) — `wm-parity.md` §2.1.3.
- **Индикатор ``** (`wm-parity.md` §2.5.1): каскад на **фокусном** столе →
  `#bd2c40`, иначе `#ffb52a`; Waybar/Polybar — глиф и всё подчёркивание одного
  цвета (Polybar всей шириной: `format-padding = 0`, без `format-underline`,
  теги `%{F<c>}%{u<c>}%{+u}      %{-u}%{F-}`); Qtile — только глиф без
  подчёркивания. Бюджет 0.55 с, ошибка → inactive; клик `` не менялся:
  CLI `wm-floating.sh toggle-all <wm>` (i3/Sway/Hyprland/Niri), в Qtile —
  in-process `toggle_floating_all_now` (как и `W-C-f`); проверка:
  `wm-cascade.sh bar-state waybar <niri|hyprland|sway>` (JSON
  `cascade-active|cascade-inactive`) или `bar-state polybar i3`.

| WM | Применить изменения | Перезапуск / синхронизация |
|---|---|---|
| Niri | `W-C-r` / `layout_watch.py restart` | `W-r` — только панель; осиротевший `watch.lock` — точный PID + SIGTERM (`wm-niri-watch.md` §5); бар по необходимости |
| Hyprland | `hyprctl reload` или релогин | `config.reloaded` → `wm-cascade.sh hypr-open --sync` (иначе Lua-глобал сброшен); бар по необходимости |
| Qtile | `W-S-r` (reload конфига) | reload меняет `_QTILE_SESSION` → старый state игнорируется; бар по необходимости |
| Sway / i3 | релогин для `setsid` `wm-cascade.sh listen <wm>` из `autostart.sh` (первый подхват) | ручной рестарт по точному PID из `cascade-listener-<wm>.pid` (на Sway проверено live без релогина); никогда не убивать слушатель другого WM; бар по необходимости |

## 1. Niri (live PASSED)

Механика маркера/батчей, viewport, перехват новых окон, actions/purge и рестарт —
`wm-niri-watch.md` §6–§7; контракт — `wm-parity.md` §2.1.3. Пути:
`$XDG_RUNTIME_DIR/cascade-state-niri-<ws>.json` (`version`, `wm`, `ws_id`,
`session` = `$NIRI_SOCKET` + `st_dev:st_ino`, `ids`, `ts`; 0600),
`$XDG_RUNTIME_DIR/niri-layout-watch/state.json` (`ready`, `pid`, `active_mode`;
фолбэк `$XDG_CACHE_HOME/niri-layout-watch` / `~/.cache/niri-layout-watch`) и
`cascade.marker` там же; `W-w` — режим niri/max.

**Подготовка (только чтение):** записать `niri msg --json windows`,
`niri msg --json workspaces`, `cat "$XDG_RUNTIME_DIR/niri-layout-watch/state.json"`,
`ls -l $XDG_RUNTIME_DIR/cascade-state-niri-*.json`,
`pgrep -af 'layout_watch.py watch'`; запомнить исходный стол (например, 3),
пользовательские окна и pid вотчера. Открыть временный скрытый стол (его
`workspace_id` из `niri msg --json workspaces`, `is_focused: true`), не трогая
стол 3 и столы с пользовательскими окнами; тестовые окна — только здесь, с
точными PID, через `alacritty & echo $!` в среде с `NIRI_SOCKET`, не приложения
из `apps.kdl` с `open-on-workspace` (firefox, obsidian, vlc, telegram, chrome).

**Прогон 1: базовый каскад и перехват**

| Шаг | Действие | Ожидаемый результат |
|---|---|---|
| 1 | Открыть 3 окна alacritty на временном столе; `W-C-f` (или клик ``) | state 0600 с 3 `ids` и сессией; 3 floating 1440×810 по диагонали, активное последнее/сверху; `$?=0` |
| 2 | Открыть 4-е окно (внутри каскада) | 4-е → floating 1440×810 по центру (240,135), фокус/верх; `ids` +1; 3 прежних окна не ре-тайлятся; `state.json` вотчера без ошибок |
| 3 | `W-C-r` (`layout_watch.py restart`) посреди каскада, затем открыть 6-е по счёту окно (промежуточные закрыты точными PID) | `{"ok":true,"ready":true}`, новый pid; уцелевшие окна сохраняют геометрию/фокус; новое → floating 1440×810 по центру, фокус, `ids` +1 |
| 4 | Закрыть одно каскадное окно точным `kill <pid>` | id исчез из `state`, остальные окна/геометрия не затронуты |
| 5 | `W-w` (режим `max`) → `W-w` (`niri`) | все каскадные окна floating → колонок нет: toggle меняет только `active_mode` в `state.json`, без `SetProportion`; геометрия 1440×810 сохраняется (`W-C-o` — fullscreen, не режим). Ширины 50% проявятся при unfloat на шаге 7 |
| 6 | Открыть excluded `flameshot` (или другое из `EXCLUDE_PATTERNS`) | остаётся тайловым/естественного размера, его id нет в `state` |
| 7 | Повторно `W-C-f` (или клик ``), когда на столе 4 каскадных окна | все 4 живых неисключённых окна (включая перехваченные) → tiled ~955 px (50%), активное сохранено; файл state удалён |
| 8 | Проверить логи и cleanup | `/tmp/niri-layout-watch.log` без ошибок каскада; все PID тестовых окон закрыты, state/marker не осталось, исходный стол 3 снова фокусный |

**Прогон 2: parked manual, смена режима, гонка**

| Шаг | Действие | Ожидаемый результат |
|---|---|---|
| 1 | 2 окна на временном столе; ручные ширины 30%/40% (`W-C-←/→` или `niri msg action set-column-width`) | `state.json` вотчера/manual-доли ~0.30 и ~0.40; режим niri |
| 2 | `W-C-f` → открыть 3-е окно | 2 каскадных floating + 3-е floating 1440×810 по центру (240,135), фокус, `ids` +1 |
| 3 | Повторно `W-C-f` | 2 исходных окна возвращают parked manual-ширины (0.3974/0.2979), 3-е → 0.5; state удалён |
| 4 | Закрыть 3-е окно точным `kill <pid>`, `W-C-f`, затем `python3 -B ~/.config/niri/layout_watch.py toggle` (режим `max`) и открыть новое (3-е) окно | режим `max` активен, но 3-е окно всё равно floating по центру 1440×810, фокус, `ids` = 3 |
| 5 | Повторно `W-C-f` | все 3 окна → tiled FULL 100%; режим `max` сохраняется; state удалён |
| 6 | `layout_watch.py toggle` → `niri`; закрыть 3-е окно точным `kill <pid>`, `W-C-f` на 2 окнах + фоновый toggle (`layout_watch.py toggle` → `max`) и сразу новое (3-е) окно (2 прогона); после повторного `W-C-f` вернуть `layout_watch.py toggle` → `niri` | оба прогона rc0, без ошибок вотчера в логе; фоновый toggle ставит `max` (сразу или через `pending_toggles`), 3-е окно floating по центру, фокус, в `ids`; повторный `W-C-f` → все 3 tiled FULL 100% (`_correct_unfloated` в `max`), state очищен; toggle-back восстанавливает `niri` |
| 7 | Закрыть 2 из 3 окон точными PID (остаётся 1), `W-C-f` (1 id), затем `kill <pid>` единственного окна | вотчер авто-prune state ≤0.2 с; следующее новое окно открывается обычным тайлом 1914×1048 (не floating) |

**Cleanup и возврат:** `kill <pid>` только тестовых (не `pkill alacritty`);
`niri msg --json windows` — тестовых нет, пользовательские (2/16) на месте;
`$XDG_RUNTIME_DIR/cascade-state-niri-*.json` и
`$XDG_RUNTIME_DIR/niri-layout-watch/cascade.marker` — нет тестовых файлов
(`cascade.ack` может остаться); фокус на исходный стол (например, 3),
`state.json` `ready: true`, режим `niri`, pid исходный/новый после `W-C-r`;
не трогать `~/tmp/archlinux` и `~/.config/opencode`.

**Ограничения и откат:** Niri 26.12 не отдаёт `is_fullscreen` (best-effort);
при отказе геометрия плавающих не восстанавливается, floating/tiling и фокус
откатываются (`wm-parity.md` §2.1.2, `wm-niri-watch.md` §6); `W-C-o`/`W-C-f`
заменили старый `W-C-f` = fullscreen; при ошибке `toggle-all` снимает state в
`finally`, вотчер purge-ит очередь; чужой state перезапишется первым кликом.

## 2. Hyprland

`$XDG_RUNTIME_DIR/cascade-state-hyprland-<ws_id>.json`, `session` =
`HYPRLAND_INSTANCE_SIGNATURE`. Коротко (`wm-parity.md` §2.1.3, §3.5):
`hl.on("window.open")` = `window.openLate` (v0.57.2, после `CWindow::mapWindow()`);
`open_early` удалён (SEGV в `Layout::CSpace::resizeTarget`); inline `hl.dispatch`
(float → 75% → `alter_zorder top` → focus), без Python; Lua без I/O,
`_G.hypr_cascade` синк `hyprctl eval` через
`wm-cascade.sh hypr-open --append-only <address> <ws>` и `--sync` на
`config.reloaded`; хука закрытия нет → stale id лениво.

| Шаг | Действие | Ожидаемый результат |
|---|---|---|
| 1 | Открыть 2–3 обычных окна на временном столе, `W-C-f` | диагональный каскад 75%, файл state 0600 с id и сигнатурой, активное сверху |
| 2 | Открыть новое обычное окно (`alacritty & echo $!`) | floating 75% по центру (1440×810 при 240,135), top+фокус; адрес добавлен в `ids`; прежние окна не двигались; короткая вспышка tiling после map возможна |
| 3 | Открыть исключённое окно (`flameshot`, калькулятор) и окно из статических правил размещения/плавания | нативное/естественное плавание или тайл, адреса нет в `ids` |
| 4 | Включить каскад `W-C-f` ещё на одном (неактивном) столе и открыть там окно | Lua проверяет состояние **стола нового окна**: плавает 75% по центру, но не забирает фокус и не меняет активный стол; без каскада окно остаётся тайловым |
| 5 | Повторно `W-C-f` на активном столе | все живые неисключённые (включая новые) → tiling, state удалён; режим раскладки стола (scrolling/monocle) сохранён |
| 6 | `W-C-o`, затем клик `` в waybar | fullscreen toggle работает; клик `` равен `W-C-f`; цвет индикатора — по §0 |
| 7 | `kill <pid>` одного каскадного окна; затем закрыть всех участников и открыть новое окно | хука закрытия нет → адрес не исчезает из `ids` сразу (stale id); когда живых участников не осталось, `is_active` ложно и новое окно открывается обычным тайлом; клик `W-C-f` при нуле пригодных окон возвращается до чтения state и файл **не** удаляет |
| 8 | `W-S-r` (reload конфига) посреди каскада + новое окно | `config.reloaded` вызывает `wm-cascade.sh hypr-open --sync`, восстанавливая `_G.hypr_cascade`; сигнатура сессии та же; без `--sync` Lua-глобал сброшен и перехват пропадёт до append/sync |
| 9 | Cleanup | все тестовые PID закрыты; если живых участников нет, stale state удалить `rm "$XDG_RUNTIME_DIR/cascade-state-hyprland-"*.json` (фолбэк `/tmp/toggle-floating-<uid>/`), иначе вторым кликом `W-C-f` с живыми окнами; исходный стол/окна восстановлены |

Ограничения: при ошибке `hyprctl eval` адрес уже в state, Lua-глобал устаревает
до append/sync; auto-grouped вне гарантии; `Hyprland --verify-config` = config ok.

## 3. Sway и i3

`$XDG_RUNTIME_DIR/toggle-floating-layout-<wm>-<ws_id>.json` (+ `layout`,
`split`), `session` = путь сокета + `st_dev:st_ino`. Коротко (`wm-parity.md`
§2.1.3, §3.2, §3.4): `wm-cascade.sh listen <wm>` → `wm_cascade/listener.py`,
`SUBSCRIBE ["window"]` (`WINDOW_EVENT = 0x80000003`), синглтон
`cascade-listener-<wm>.lock`/`.pid` (0600), discovery сокета и handover по
точному stale-PID; `setsid` из `autostart.sh` требует релогина только для
первого подхвата, клики `` работают и без слушателя. Sway (только) скрывает
новое окно `opacity 0` в той же атомарной команде `floating enable, opacity 0,
resize..., move...` до применения геометрии (zero-flash; `wm-parity.md`
§2.1.3); i3-путь не использует `opacity` и не запускает extra-поллинг.

| Шаг | Действие | Ожидаемый результат |
|---|---|---|
| 1 | Проверить слушатель: `cat $XDG_RUNTIME_DIR/cascade-listener-<wm>.pid`, `ps -p <pid> -o args=` | один процесс `wm-cascade.sh listen <wm>` (`python3 -B -m wm_cascade listen <wm>`), без дублей после `W-S-r` (reload) |
| 2 | 3 окна на временном столе, `W-C-f` (или клик `` в waybar/polybar) | каскад 75%, state 0600 с `layout`/`split`/`version`/`session`/`ids` |
| 3 | Открыть новое обычное окно | 75% по центру (1440×810 при 240,135), top+фокус на активном столе, con_id добавлен в `ids`; в Sway окно скрыто `opacity 0` ~первый commit + reapply (live ~87–166 мс от map), без видимой большой рамки, затем появляется уже 75% по центру; i3 — без скрытия/поллинга |
| 4 | Открыть исключённое (`flameshot`, калькулятор) и fullscreen-окно | не затрагиваются каскадом, их id нет в state |
| 5 | Во время каскада `W-w` / клик иконки раскладки | переключает сохранённый layout (`tabbed`↔`split`), иконка обновляется; окна остаются плавающими |
| 6 | Пока каскад активен: `kill $(cat $XDG_RUNTIME_DIR/cascade-listener-<wm>.pid)` → открыть новое окно → перезапустить `setsid ~/.config/scripts/wm-cascade.sh listen <wm> </dev/null >/dev/null 2>&1 &` → открыть ещё одно окно | без слушателя новое окно тайлится (перехвата нет), но state остаётся активным; после рестарта следующее новое окно floating 75% по центру, top+фокус, `ids` +1 без дублей |
| 7 | Повторно `W-C-f` | все живые неисключённые (включая новые) → tiling в выбранном layout (включая `tabbed`/`stacked`/`splitv`), state удалён |
| 8 | `W-C-o`, затем клик `` (и повторно для снятия) | fullscreen toggle; клик `` = `W-C-f`: первый клик создаёт новый каскад из тайловых окон (цвет по §0), второй раскладывает и удаляет state |
| 9 | Cleanup | тестовые PID и слушатель-дубли убраны (при необходимости оставить один штатный), state удалён, исходный стол восстановлен |
| 10 | Sway 1.12, zero-flash: в активном каскаде открыть новое обычное окно, снять скриншоты/пиксели во время проявления и после (~0.2 с) | в `window::new` после guards атомарно `floating enable, opacity 0, resize set W px H px, move absolute position X px Y px` (+ `focus` на фокусном столе); hidden-чек каждые `SWAY_HIDE_POLL = 0.005` с отслеживает `reset_seen` и восстанавливает `opacity 1` при совпадении геометрии и (`reset_seen` или ≥ `SWAY_HIDE_MIN = 0.08` с), дедлайн `SWAY_HIDE_DEADLINE = 0.6` с всегда unhide; вне целевого/естественного большого прямоугольника красного нет, центр красный; settled ~87–166 мс от map, затем 1440×810@240,135 без вспышки; повторный `W-C-f` возвращает tiling без залипшего скрытого окна; i3-путь не менялся (`wm-parity.md` §2.1.3) |

**Живая проверка Sway (PASSED, пользователь):** вывод 1920×1080 → новое окно
1440×810 при (240,135); пиксельные проверки — вне целевого и естественного
большого прямоугольника красного нет, центр красный (большой рамки на map не
видно, проявление ~87–166 мс от map); повторный `W-C-f` восстановил tiling,
скрытых окон не осталось; слушатель перезапущен без релогина; пользователь
подтвердил устранение вспышки («отлично»). Патч zero-flash — Sway-only
(i3 guarded): коды i3, Hyprland, Qtile и Niri не менялись.

Изолированный Xvfb i3: live PASS на финальных пакетах (0.15 с старт, дубль
rc0 0.47 с, 3-й `alacritty` 0.296 с → 960×768 при 160,128, polybar 30 px);
доказательства — `wm-parity.md` §7.1, это **не** пользовательская приёмка
`X11 • I3 • Polybar`.

## 4. Qtile (X11 и Wayland)

`$XDG_RUNTIME_DIR/cascade-state-qtile-<group>.json`, `session` =
`_QTILE_SESSION` (`qtile-<pid>-<time_ns>`). Коротко (`wm-parity.md` §2.1.3,
§3.1): `client_managed`/`client_killed` в `common.py`, на Wayland
`call_later(0.2, ...)` с проверкой identity state, `float_terminator_uniform`
для Terminator, reload меняет `_QTILE_SESSION`; индикатор — только глиф (§0).

| Шаг | Действие | Ожидаемый результат |
|---|---|---|
| 1 | 3 окна на временной группе, `W-C-f` (или клик `` в QtileBar) | каскад 75% (внешняя рамка 75%), state 0600 с wid и `_QTILE_SESSION`; красный глиф `` по §0, без подчёркивания (у виджетов Qtile их нет) |
| 2 | Открыть новое обычное окно; на Wayland подождать ~0.2 с | 75% по центру, top+фокус, wid добавлен в `ids`; прежние окна не двигались |
| 3 | Открыть Terminator (`W-S-Return`), затем закрыть его | 75% по центру, top+фокус, wid добавлен в `ids` отдельным хуком; после закрытия `client_killed` prune-ит wid (при последнем участнике state удалён и перехват прекращается) |
| 4 | Открыть исключённое/fullscreen-окно, а также окно на другой группе | исключения не тронуты; окно на другой группе не крадёт фокус/стол |
| 5 | Во время каскада `W-w` (`next_layout`) и Button1/3 `MyLayout` | layout группы меняется (Columns↔Max), окна остаются плавающими |
| 6 | Повторно `W-C-f` | все живые неисключённые (включая новые/Terminator) → tiling в выбранном layout, state удалён; `W-e` при всех плавающих без визуального эффекта |
| 7 | `W-C-o` (fullscreen toggle) | работает в X11 и Wayland |
| 8 | `W-S-r` (reload конфига) посреди каскада, затем клик `W-C-f` | `_QTILE_SESSION` меняется → старый state игнорируется; все окна ещё плавают → первый клик идёт по all-floating-ветке: unfloat всех и удаление stale state, новой записи нет; повторный клик (есть тайловое окно) пишет свежий каскад (перехват новых окон до него не работает) |
| 9 | Cleanup | тестовые PID закрыты, state удалён, исходная группа/окна восстановлены |

## 5. Итог приёмки

- [ ] `W-C-f` = клик ``, `W-C-o` = fullscreen, `W-S-f` = одно окно; excluded
      не попадают в `ids`; state 0600 удаляется после второго клика (при
      последнем участнике — сразу в Niri, Sway/i3, Qtile, лениво в Hyprland).
- [ ] Цвет `` проверен; клик: CLI `wm-floating.sh toggle-all <wm>` (4 WM),
      в Qtile — in-process `toggle_floating_all_now` (§0).
- [ ] Cleanup: точные PID закрыты, state/дубли слушателей убраны, исходный
      стол/окна восстановлены, `~/tmp/archlinux` и `~/.config/opencode`
      не затронуты.

Отчёт по WM: PASSED/FAIL; размеры/позиция нового окна; state до/после;
слушатель/хук; цвет ``; cleanup. Канонический статус, офлайн-база и
доказательства — `wm-parity.md` §7.1; живые результаты Niri — §1 и
`wm-niri-watch.md` §8.

## 6. Alt-Tab в каскаде (пять WM)

Контракт — `wm-parity.md` §2.1.3, матрица — `wm-keys.md`. Сначала изолированный
прогон (`wm-isolated-test.md` §2–§3); живой фолбэк — только по
`wm-isolated-test.md` §4. Безопасность — §0 и `wm-isolated-test.md` §1.

**Общая проверка:** 3 перекрывающихся окна 75% в активном каскаде одного
стола/группы; `A-Tab` ≥3 раз → фокус проходит всех участников с wrap,
новоактивное окно **поднимается наверх** (скриншот/стек), геометрия не меняется.
Затем снять каскад (второй `W-C-f`) и повторить `A-Tab` → обычный focus-only
цикл раскладки без подъёма (в Hyprland/Qtile/Sway базовый путь не менялся).
**Статус (live):** пользователь live-проверил `A-Tab` в каскаде на всех пяти
WM (ранее реализованный путь); в таблице — реализация и офлайн/изолированные
доказательства.

| WM | Ожидаемое поведение в каскаде / вне каскада | Статус проверки |
|---|---|---|
| Niri | нативный `cycle-window.sh next`: цикл + raise + wrap; вне — без изменений | эмпирически PASSED (вложенный headless Sway, 3 цветных окна, скриншот/стек; тайловый baseline focus-only) |
| i3 | нативный `A-Tab`: цикл + raise + wrap; вне — без изменений | эмпирически PASSED (реальный Alt+Tab в Xvfb, 3 окна; тайловый baseline focus-only); пользователь live-проверил |
| Sway | `wm-cascade.sh focus-next sway` (`sway/keys.conf:156`): пригодные floating активного стола в порядке `floating_nodes` снизу вверх с wrap через `[con_id=<id>] focus` (Sway focus поднимает floating); вне — `focus next` | офлайн-тесты (`test_sway_focus_next.py` 4); пользователь live-проверил (все 5 WM) |
| Hyprland | `hypr/keys.lua`: строгая проверка `_G.hypr_cascade` (сессия/стол/живые id) → `cycle_next()` (floating+tiled) + `alter_zorder({mode="top"})`; иначе ровно прежний `cycle_next({tiled=true})` без подъёма | офлайн (`test_hypr_alt_tab.py` 3); изоляция на этой машине невозможна (`wm-isolated-test.md` §3.5), только живой фолбэк (`wm-isolated-test.md` §4); пользователь live-проверил (все 5 WM) |
| Qtile | `alt_tab_next` (`qtile/keys.py:244`): живые окна каскада в порядке `state["ids"]` с wrap через `group.focus(target, warp=False)` + `target.bring_to_front()`; иначе `current_layout.next()` | офлайн (`test_qtile_cascade.py` расширен); пользователь live-проверил (все 5 WM) |

Офлайн-база для всех пяти WM: **185/185** (`wm-parity.md` §7.1); `luac -p`,
`Hyprland --verify-config` (только в изолированном env, §0), `sway -C`,
`qtile check` — rc0.
