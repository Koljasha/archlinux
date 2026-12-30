# Niri layout watcher: внутренняя механика (по требованию)

Дополнение к `wm-parity.md` §3.6. Контракт и инварианты вотчера (режимы,
сигналы 10/12, поля `state.json`, фокус/viewport, таймауты, перегенерация
`workspaces.kdl`) — в `wm-parity.md` §3.6; здесь — токены, батчи, viewport,
fullscreen, recover/retry. Живой код: `~/.config/niri/layout_watch.py`,
`layout_model.py`, `layout_runtime.py` (+ `layout_proto.py`); адаптер —
`~/.config/waybar/layout.sh`.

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
раскладке; возврат из floating: `_correct_unfloated` делает только niri при ≥2
пригодных колонках (`SetProportion 50` или восстановление припаркованной
manual-ширины), а нормализацию max/одной колонки выполняет `reconcile` после
`_finish_unfloat`. Toggle через `W-w`/клик пишет state/modes, шлёт действия и
сбрасывает manual; overview — из `OverviewOpenedOrClosed`. Protocol `Err`
`action` → `fail_action` (pending → manual), транспортная ошибка/таймаут →
`recover_ws` (сброс pending, manual/exempt_full сохраняются); `reconcile`
после реконнекта дренируется сразу.

## 4. Viewport: nudge и fix

Nudge взводится после float/unfloat на активном niri-столе с ≥2 пригодными
колонками (не `exempt_full`, не fullscreen); флаги
`float_viewport_ws`/`unfloat_viewport_ws` снимает `_arm_viewport_reset` (для
float принудительно; для unfloat без width-действия выравнивает
`toggle-floating.py`, `wm-parity.md` §2.1.2); `_floated` разбирается после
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
(`wm-parity.md` §2.5).
