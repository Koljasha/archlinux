# Niri layout watcher: внутренняя механика (по требованию)

Дополнение к `wm-parity.md` §3.6. Контракт и инварианты вотчера (режимы,
сигналы 10/12, поля `state.json`, фокус/viewport, таймауты, перегенерация
`workspaces.kdl`) — в `wm-parity.md` §3.6, каскадное состояние и новые окна —
§2.1.3; здесь — токены, батчи, viewport, fullscreen, recover/retry и перехват
новых окон. Живой код: `~/.config/niri/layout_watch.py`, `layout_model.py`,
`layout_runtime.py`, `layout_cascade.py` (+ `layout_proto.py`), импортирующие
`wm_cascade.*`/`wm_floating.*`; состояние — `~/.config/scripts/wm_cascade/state.py`
(общий слой `wm_floating/common.py`, `wm_floating/niri_ipc.py`), адаптер —
`~/.config/waybar/layout.sh`. `layout_cascade.py` остаётся в
`~/.config/niri/`; имена пакетов — `snake_case`, shell-обёртки — `kebab-case`
(§2.3 `wm-parity.md`).
Пошаговая живая проверка каскада и новых окон — `wm-cascade-check.md` §1 (Niri).

## 1. Сокеты, токены и ответы

Вотчер `layout_watch.py watch`: event-driven IPC через два Unix-сокета
(event+control), без polling и subprocess на событие; `ctl.sock` принимает
toggle от `layout.sh click niri`/`W-w`. Действия и `LoadConfigFile` сопоставляются
с ответами по токенам (`inflight`/`drop_ws` в `layout_runtime.py`), ответ reload
связывается с `ConfigLoaded`; чужой/устаревший ответ игнорируется, неуспешный
reload или `ConfigLoaded { failed: true }` отменяет отложенный viewport-фикс.
Таймауты control-заявок: `action`/`focus` 1 с, `outputs` 2 с, `config` 3 с; без
Niri IPC `ctl.sock` отвечает `watcher not connected`. Реконнект control
сбрасывает `retry_at`/`attempt`; неожиданный `OSError` в `CtlServer.accept`
ставит слушатель на паузу с backoff (`_pause`), `ctl.expire` пересоздаёт его
(`_reopen`) и закрывает клиентов по deadline, работая и без Niri IPC.

## 2. Режимы, состояние и запись файлов

Рабочий каталог вотчера `Store.dir` — `$XDG_RUNTIME_DIR/niri-layout-watch`
(фолбэк `$XDG_CACHE_HOME/niri-layout-watch` или `~/.cache/niri-layout-watch`,
0700, только владелец); `state.json` лежит именно там, не в `~/.config/niri/`.
Явные режимы `niri`/`max` персистятся в `modes.json` по стабильному ключу
имени/idx (дефолт 1–4 niri, 5–10 max); `state.json` публикует `ready`, `pid`,
`active_ws`, `active_mode`, `modes`, `overview_open`, `columns`.
`workspaces.kdl` перегенерируется атомарно только на первой публикации/
реконнекте и toggle, при изменении содержимого (контракт — `wm-parity.md` §3.6).
Ошибки записи любых файлов (`state.json`/`modes.json`/`workspaces.kdl` и др.)
логируются без падения; фиксированный повтор через 1 с (`state_retry_at`) —
только для `state.json`/`watch.pid`, записи `modes.json`/`workspaces.kdl` не
повторяются.

## 3. Правила раскладки и восстановление

В niri первое окно колонки → 1.0 (auto-full), второе делит обе колонки по 0.5,
дальше — 0.5; в max все новые/существующие при toggle → 1.0. Ручная правка
(`W-S-w`, `W-C-*`, manual) не перезаписывается, включая одиночное и плавающее
окно; закрытие возвращает 1.0 только если не manual. Плавающие не участвуют в
раскладке; возврат из floating: `_correct_unfloated` в niri при ≥2 пригодных
колонках восстанавливает `SetProportion 50`/припаркованную manual-ширину, а в
max нацеливает возвращённые колонки на FULL; `reconcile` после `_finish_unfloat`
доводит остальные колонки и правило одной колонки. Toggle через `W-w`/клик
пишет state/modes, шлёт действия и сбрасывает manual; overview — из
`OverviewOpenedOrClosed`. Protocol `Err`
`action` → `fail_action` (pending → manual), транспортная ошибка/таймаут →
`recover_ws` (сброс pending, manual/exempt_full сохраняются); `reconcile`
после реконнекта дренируется сразу.

## 4. Viewport: nudge и fix

Nudge взводится после float/unfloat на активном niri-столе с ≥2 пригодными
колонками (не `exempt_full`, не fullscreen); флаги
`float_viewport_ws`/`unfloat_viewport_ws` снимает `_arm_viewport_reset` (для
float принудительно; для unfloat без width-действия выравнивает
`wm-floating.sh toggle-active`, `wm-parity.md` §2.1.2); `_floated` разбирается после
`_finish_unfloat` при `Outputs`. Nudge ждёт `_ws_settled`
(`MOVE_SETTLE`/cap) и сохраняет фокус: при floating-фокусе —
`FocusWindow(first tiled)` (или `FocusColumnFirst`, если тайловых нет), затем
`FocusWindow(focused floating)`; при tiling-фокусе — `FocusColumnFirst` →
`FocusWindow(focused)` (или `FocusColumnLast`, если фокуса нет). Закрытие тайла +
unfloat в одном батче дают один nudge; `set_outputs` тоже взводит его.
`viewport_fix_needed` (Max→niri/`ConfigLoaded`/закрытие тайла/возврат окна):
режим niri, ≥2 пригодных колонок без `exempt_full` и `_fs_keys`, обзор закрыт;
true при floating-фокусе или тайловом не в левой колонке. `_fs_keys`
(fullscreen-колонки) пересчитывается в `_rebuild` и `set_outputs`; при dirty
`outputs` пересекается с текущими колонками. Фикс взводится при toggle,
подтверждается `Ok` reload, ждёт `ConfigLoaded`; таймаут 3 с
(`VIEWPORT_FIX_TIMEOUT`) применяет взведённый фикс или снимает
неподтверждённый, ошибка reload/`ConfigLoaded { failed: true }` отменяет его.
Возврат окна с другого стола: 50 мс тишины
(`MOVE_SETTLE`) со сбросом на значимых событиях, `_ws_settled` и жёсткий предел
0.5 с (`MOVE_MAX_DELAY`) с фолбэк-логом и nudge, кандидаты 1 с
(`MOVE_CANDIDATE_TTL`).
`TouchpadToggled` игнорируется, floating-записи в `WindowLayoutsChanged`
пропускаются; одна колонка с табами — одна колонка; запасной exempt для
`open-maximized` нетронут. Состояние фикса живёт только в памяти (сброс новым
toggle/ошибкой reload/реконнектом).

## 5. Fullscreen и запуск

Fullscreen: вход/выход сохраняют `manual`/`exempt_full`, закрытие соседней
колонки оставляет оставшуюся управляемой full (не manual); `_fullscreen`
проверяет все окна колонки (stacked).
Запуск — `_wm_waybar_launch` (`wm.sh`), `flock` против дублей, лог
`/tmp/niri-layout-watch.log`; `W-r` вотчер не перезапускает
(`wm-parity.md` §2.5). Подкоманды CLI: `watch`, `status`, `toggle`,
`restart` (`W-C-r`, `repeat=false`). `restart` берёт `restart.lock` против
параллельных вызовов, читает `watch.pid`, проверяет по
`/proc/<pid>/cmdline`, что это `layout_watch.py watch`, шлёт SIGTERM только
этому pid и ждёт ≤2 с выхода и снятия `watch.lock` (нет/чужой/stale pid —
просто продолжает). Затем запускает новый detached `sys.executable -B
layout_watch.py watch` (env сохранён, stdin `/dev/null`, stdout/stderr в
`/tmp/niri-layout-watch.log`) и ждёт ≤3 с `state.json` ready + `watch.pid`
нового pid; без сокета Niri процесс жив, но `ready: false`. Печатает
компактный JSON (`ok`, `pid`, `ready` либо `Err`) и возвращает rc 0/1.

**Восстановление осиротевшего `watch.lock` (EOF/отключение Niri).**
`_disconnect` (§6) удаляет `watch.pid` и `state.json`, но вотчер продолжает
жить и держать `watch.lock`: `restart` не находит pid для SIGTERM и отвечает
`{"ok":false,"Err":"watcher lock busy"}` (rc 1), а прямой `watch` при занятом
lock молча возвращает rc 0 (`W-r` вотчер не перезапускает). Лечение — только
по точному PID, затем `restart` / новая сессия / `W-r`:

```sh
pgrep -af 'niri/layout_watch.py watch'
tr '\0' ' ' < /proc/<pid>/cmdline; echo   # подтвердить: layout_watch.py watch
kill -TERM <pid>
while kill -0 <pid> 2>/dev/null; do sleep 0.1; done
python3 -B ~/.config/niri/layout_watch.py restart
```

Никогда не удалять `watch.lock` при живом держателе; после выхода процесса
flock снимается ядром, сам файл может остаться (это нормально).

## 6. Маркер каскада: фазы, буферизация и ack

`wm-floating.sh toggle-all` выставляет `cascade.marker` (TTL 5 с, cap по mtime,
живой pid, 0600, `O_NOFOLLOW`, уникальный `id` фазы, снятие в `finally` только
своей фазы) на оба направления каскада. Фаза меняется на каждом клике и на
откате (до undo-действий открывается новая фаза после drain предыдущей).
`layout_runtime.cascade_marker_phase` отдаёт `(активен, id)`; `_timeout` ≤
`IDLE_POLL` = 50 мс в простое и ≤`MARKER_POLL` = 20 мс при активном маркере,
поэтому снятие/смена/появление маркера замечается без новых событий. Пока
маркер активен, `_wait_marker` обслуживает signal/ctl
(и реконнект IPC при EOF, не дожидаясь истечения маркера) и буферизует сырые
строки EventStream в `event_buffer` (≤`EVENT_BUFFER_LIMIT` = 4096, при
переполнении — fallback-сброс в модель); `_drain`/таймеры/`_publish` не
выполняются, а ctl-toggle ставится в очередь (≤`MAX_PENDING_TOGGLES` = 4) с
ответом `{"Ok":{"queued":true}}`.

При смене `id` без видимого зазора между кликами (или исчезновении маркера)
вотчер **сначала** проигрывает буфер предыдущей фазы отдельным батчем, затем
буферизует события новой фазы под новым `id`: модель не схлопывает
float-all→tile-all в один батч, parked-ширины и `50%`/parked manual (niri) или
`FULL` (max) восстанавливаются. После каждого проигрывания вотчер атомарно
публикует `cascade.ack` (`active_id`/`done_id`, `pid`, `buffered`). Обычный
успешный клик снимает маркер без ожидания (не блокируется на вотчере);
ограниченное file-polling ожидание ack (≤0.15 с, интервал 5 мс, только при
живом вотчере) применяется исключительно на пути отката, чтобы перед undo
гарантированно проиграть буфер каскада. Каскад использует одно прямое
Unix-соединение `$NIRI_SOCKET` с конвейером Action-запросов (единицы
niri-ipc 26.12: `SetProportion` — проценты `50`/`100`, `SetFixed` и
`MoveFloatingWindow` — логические пиксели); CLI-фолбэк —
только если сокет недоступен или `niri` в PATH подменён не системным
бинарником (обход `NIRI_DIRECT_IPC=1`). При EOF EventStream
`_disconnect` снимает `watch.pid`/`state.json` и очищает буфер, но
**сохраняет** `pending_toggles`: они выполняются после реконнекта в обычном
цикле, когда модель готова и маркер неактивен (с лимитом
`MAX_PENDING_TOGGLES`); `_toggle_now` никогда не вызывается при `ipc is None`.
Ограничение отката каскада (Niri 26.12): IPC не отдаёт исходные координаты/
размеры плавающих окон, поэтому при ошибке восстанавливаются `is_floating` и
фокус, а уже применённая геометрия каскада остаётся (`wm-parity.md` §2.1.2).
События после снятия маркера обрабатываются обычным порядком.

## 7. Перехват новых окон при активном каскаде

`layout_cascade.py` (`CascadeInterceptor`) подключён к вотчеру через
`WatcherHost` (модель, `ipc`, `selector`), без новых блокировок и без правки
тайловых правил/режимов. Источник истины — durable
`$XDG_RUNTIME_DIR/cascade-state-niri-<ws>.json` (`wm_cascade/state.py`),
который переживает рестарт вотчера; сессия = путь `NIRI_SOCKET` +
`st_dev:st_ino`, `_state_ok` требует активную запись текущей сессии с живыми
id. Схема, приватность, направление клика, `EXCLUDE_PATTERNS` и общий
контракт — `wm-parity.md` §2.1.3.

- **Pre-feed.** `_process_events` вызывает `cascade.process(events)` до
  `model.feed`: `_prune` сверяет state/hold/очередь с закрытиями и снимками,
  `_new_windows` выбирает ещё неизвестные модели/id из
  `WindowOpenedOrChanged`/`WindowsChanged`, `_effective_focus` учитывает
  активации/обзор внутри батча. Для подходящего окна `_apply` делает
  `cs.append_id`, кладёт `hold[wid] = ws` и ставит прямые действия в очередь
  IPC, а `_float_event` подменяет сырой event для held-окон на копию с
  `is_floating=True` (`parse_window`: `layout={}`) — именно подмена события
  делает окно floating для модели, без ре-тайла и nudge. `process` возвращает
  `(events, intercepted)`: `_process_events` использует `intercepted` только
  чтобы исключить удержанные id из кандидатов автофокуса компенсации
  `open-focused false` (`wm-parity.md` §3.6).
- **Действия.** `NiriIPC.enqueue(-wid, {"Action": ...}, "cascade", ws,
  selector)` с отрицательным токеном не трогает `fail_action`/`recover_ws`:
  `MoveWindowToFloating` → `SetFixed` 75% (`float_geometry`; 1440×810 на
  1920×1080) → `MoveFloatingWindow` по центру с `y - TOP_RESERVE` (26) →
  `FocusWindow` только при `ws == active_ws` и не overview. Активный стол и
  `overview` берутся с учётом событий батча; фонокно на другом столе
  плавает без кражи фокуса. `ueberzugpp_*`, `EXCLUDE_PATTERNS` и
  best-effort `is_fullscreen is True` пропускаются; Niri 26.12 флага
  fullscreen в IPC не отдаёт.
- **Ошибки и purge.** `ipc.on_cascade_error = cascade.action_failed`: на
  `Err` или транспортной ошибке `drop_cascade` убирает очередные действия
  этого токена, `action_failed` снимает `hold[wid]` и удаляет только этот id
  из `state` (при последнем id — `cs.clear` + `_release_ws`).
  `_release_ws`/`_prune` purge-ят cascade-очередь по ws, когда состояние
  снято/невалидно; обычные `action`/`focus` не затрагиваются.
- **Снимки, закрытия, рестарт.** `WindowClosed` и `WorkspacesChanged` →
  `cs.prune`/`cs.clear` и снятие hold/очереди; `WindowsChanged` после
  реконнекта prune-ит исчезнувшие id. Если окно из снимка уже есть в
  `state`, оно только попадает в `hold` без повтора действий (геометрия и
  фокус не сбиваются). При рестарте вотчера (`W-C-r`) состояние читается из
  файла; маркер буферизует события до проигрывания, так что перехват
  применяется в момент состояния, а не в момент появления каскада.

Офлайн: 29 тестов `test_niri_cascade_open.py` (включая маркер/реплей,
реконнект/снимки, purge очереди, per-id ошибку, session mismatch,
background ws, рестарт вотчера). Живые результаты — §8.

## 8. Итоговая проверка (живая и офлайн)

Живые проверки проведены пользователем в сессии `Wayland • Niri • Waybar`
(1920×1080; pid/временные значения не фиксируются, ниже `─`).

**Правила раскладки (live):** 1-е окно на niri-столе → auto_full 100%
(1914×1048, сразу); 2-е → обе колонки по 50% (955×1048, ~185 мс); закрытие
2-го → оставшееся сразу auto_full. Подтверждены правила: первое окно 1.0,
второе делит 0.5, ручная правка сохраняется, закрытие → 1.0 если не manual,
в max новые окна → FULL. Источник регресса устранён: `_rebuild` безусловно
вызывал `_finish_unfloat` → `reconcile`; unfloat в max нацеливается на FULL
через `_correct_unfloated`.

**Каскад `` (live, временный скрытый стол):**
- 3 тайловых окна: клик1 126 мс → floating 1440×810 в (180,101), (240,135),
  (300,169), активно последнее/сверху; клик2 108 мс → tiled 955 px (~50%),
  `state normal`, observed/managed .4974/.5, manual 0.75 отсутствует;
- 1 окно: клик1 91 мс → floating 1440×810 при (240,135) [Niri work y=109];
  клик2 88 мс → tiled;
- 4 быстрых чередующихся клика: 99–118 мс каждый, суммарно 443.6 мс,
  финальное состояние tiled; исключённый `flameshot` не затронут;
- rollback/прямой IPC (`Err`/EOF/timeout) и маркер/фаза/буфер/ctl/переполнение/
  безопасность — офлайн-кейсы.

**Рестарт вотчера (live):** `layout_watch.py restart` / `W-C-r` →
`{"ok":true,"pid":─,"ready":true}`; stale/чужой pid, `restart.lock`,
таймаут ready — офлайн-кейсы.

**Каскад + новые окна (live, 2 прогона на временном скрытом столе):**
шаги, ожидаемые результаты и подтверждённые исходы — `wm-cascade-check.md` §1
(Niri): перехват 4-го/3-го окна, рестарт вотчера посреди каскада, parked
manual, смена режима, гонка toggle, excluded `flameshot`, cleanup точными PID.

**Офлайн-верификация и замеры:** 159/159 тестов (`cascade_state` 15,
`floating_layout` 14, `cascade_direction` 13, `cascade_listener` 27 =
`test_cascade_listener.py` 14 + `test_cascade_listener_ipc.py` 13 с
`listener_support.py`, hypr 24, qtile 22, niri 29, `bar_state` 13,
`cli_wrappers` 2), `check.sh`/`ruff`/`ty`/`py_compile`/`lintlang`;
дифференциальный fuzz старого snapshot-вотчера против нового:
120 сидов×30 шагов suite + внешние 300 сидов/8 149 шагов → 0 расхождений
вне каскада, намеренные расхождения только каскадные (max FULL vs parked
manual; niri deferred parked-manual). Прямой IPC: ~70–111 мс/клик при
1–5 окнах, 8 быстрых кликов 0.59–0.84 с (4 раунда <1 с); CLI-фолбэк при
мёртвом вотчере <1 с (C-заглушка); `check.sh`, `shellcheck`, `lintlang` —
чисто. Валидаторы `niri validate`, `luac -p`, `sway -C`, `i3 -C`,
`qtile check` — rc0. Python-проверки (`ruff`, `ty`, `check.sh`) запускать из
cwd `~/.config/niri`: из другого cwd возможны ложные ошибки (ложный fail, не
ложный clean); `check.sh` для `*.lua` — только `luac -p` (синтаксис).
