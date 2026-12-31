#!/usr/bin/env -S python3 -B
"""Демон раскладки Niri: event-driven IPC и ctl toggle режимов стола."""

from __future__ import annotations

import fcntl
import json
import os
import selectors
import signal
import socket
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

import layout_model as lm
import layout_proto as proto
import layout_runtime as rt

# Обратная совместимость CLI/тестов: публичные точки входа из runtime.
NiriIPC = rt.NiriIPC
CtlServer = rt.CtlServer
Store = rt.Store
GapsFile = rt.GapsFile
log = rt.log

WAYBAR_ZOOM_SIGNAL = int(signal.SIGRTMIN) + 12
MOVE_SETTLE = 0.05  # тихая пауза после последнего значимого события
MOVE_MAX_DELAY = 0.5  # жёсткий предел ожидания после перемещения окна
MOVE_CANDIDATE_TTL = 1.0  # срок памяти о переехавшем окне между батчами
VIEWPORT_FIX_TIMEOUT = 3.0  # страховка, если ConfigLoaded после Ok reload не пришёл
MARKER_POLL = 0.02  # частота проверки активного маркера каскада без событий
IDLE_POLL = 0.05  # частота опроса появления нового маркера в простое
EVENT_BUFFER_LIMIT = 4096  # предел буфера сырых событий при активном маркере
MAX_PENDING_TOGGLES = 4  # предел очереди ctl-toggle на время каскада
MOVE_RELEVANT_EVENTS = frozenset(
    {
        "WindowOpenedOrChanged",
        "WindowClosed",
        "WindowLayoutsChanged",
        "WindowFocusChanged",
        "WorkspaceActivated",
        "WorkspaceActiveWindowChanged",
        "WindowsChanged",
        "WorkspacesChanged",
    }
)
RESTART_STOP_TIMEOUT = 2.0  # ожидание выхода старого вотчера и снятия watch.lock
RESTART_READY_TIMEOUT = 3.0  # ожидание state.json/watch.pid нового вотчера
WATCH_LOG = "/tmp/niri-layout-watch.log"  # как в wm.sh: _wm_waybar_launch


def signal_waybar_zoom() -> int:
    """Послать SIGRTMIN+12 (custom/zoom) своим waybar; вернуть число получивших процесс."""
    sent = 0
    uid = os.getuid()
    try:
        entries = os.listdir("/proc")
    except OSError:
        return 0
    for entry in entries:
        if not entry.isdigit():
            continue
        try:
            if os.stat(f"/proc/{entry}").st_uid != uid:
                continue
            with open(f"/proc/{entry}/comm", "rb") as handle:
                if handle.read().strip() != b"waybar":
                    continue
            os.kill(int(entry), WAYBAR_ZOOM_SIGNAL)
        except (OSError, ValueError):
            continue
        sent += 1
    return sent


def default_gaps_path() -> Path:
    """Путь единственного сгенерированного объявления столов в конфиге Niri."""
    home = os.environ.get("HOME") or os.path.expanduser("~")
    return Path(home) / ".config" / "niri" / "workspaces.kdl"


def is_helper_window(*parts: Any) -> bool:
    """Вспомогательное окно ueberzugpp_* (превью ranger): не забирать фокус."""
    return any(str(part or "").lower().startswith("ueberzugpp_") for part in parts)


def helper_window_ids(events: list[Any]) -> set[int]:
    """ID окон ueberzugpp_* из сырых событий (app_id/title не попадают в модель)."""
    ids: set[int] = set()
    for ev in events:
        if not isinstance(ev, dict) or len(ev) != 1:
            continue
        name, payload = next(iter(ev.items()))
        body = proto.as_dict(payload)
        raw_windows = (
            [body.get("window")]
            if name == "WindowOpenedOrChanged"
            else proto.as_list(body.get("windows"))
            if name == "WindowsChanged"
            else []
        )
        for raw in raw_windows:
            win = proto.as_dict(raw)
            wid = proto.as_int(win.get("id"))
            if wid is not None and is_helper_window(win.get("app_id"), win.get("title")):
                ids.add(wid)
    return ids


class Watcher:
    """Вотчер: event loop, IPC, ctl и публикация состояния."""

    def __init__(self, store: rt.Store, gaps_path: str | Path | None = None) -> None:
        """Подготовить модель, IPC, ctl, pipes и флаги состояния."""
        self.store = store
        self.gaps = rt.GapsFile(gaps_path or default_gaps_path())
        self.selector = selectors.DefaultSelector()
        self.persisted = store.load_modes()
        self.model = lm.LayoutModel(persisted_modes=self.persisted)
        self.ipc: rt.NiriIPC | None = None
        self.ctl: rt.CtlServer | None = None
        self.stop = False
        self.retry_at = 0.0
        self.attempt = 0
        self.pid_written = False
        self.published_ready = False
        self.state_dirty = False
        self.state_retry_at = 0.0
        self.overview_published: bool = False
        self.bad = 0
        self.cleaned = False
        self.viewport_fix_ws: int | None = None
        self.viewport_fix_armed = False
        self.viewport_fix_at = 0.0
        self.config_loaded_pending = False
        self.move_viewport_ws: int | None = None
        self.move_viewport_at = 0.0
        self.move_viewport_cap = 0.0
        self.move_viewport_force: bool = False
        self.moved_candidates: dict[int, tuple[int, float]] = {}
        self.event_buffer: list[bytes] = []
        self.pending_toggles = 0
        self.marker_active = False
        self.marker_id: str | None = None
        self.phase_seq = 0
        self.reload_seq = 0
        self.reload_token = 0
        self.rpipe, self.wpipe = os.pipe()
        os.set_blocking(self.rpipe, False)
        os.set_blocking(self.wpipe, False)

    def _signal(self, _signum: int, _frame: Any) -> None:
        """Отметить остановку по сигналу."""
        self.stop = True

    def setup(self) -> None:
        """Установить обработчики сигналов и wakeup pipe."""
        for sig in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP):
            signal.signal(sig, self._signal)
        signal.set_wakeup_fd(self.wpipe)
        self.selector.register(self.rpipe, selectors.EVENT_READ, "signal")

    def _backoff(self, now: float) -> None:
        """Запланировать реконнект с задержкой из BACKOFF."""
        delay = rt.BACKOFF[min(self.attempt, len(rt.BACKOFF) - 1)]
        self.attempt += 1
        self.retry_at = now + delay

    def connect(self, now: float) -> None:
        """Найти Niri, подключиться и сбросить модель."""
        try:
            path = rt.NiriIPC.resolve()
        except OSError as exc:
            rt.log(f"resolve failed: {exc}")
            self._backoff(now)
            return
        if path is None:
            self._backoff(now)
            return
        ipc = rt.NiriIPC(path, self.model)
        try:
            outputs = ipc.connect()
        except OSError as exc:
            rt.log(f"connect failed: {exc}")
            self._backoff(now)
            return
        if self.ipc is not None:
            self.ipc.close(self.selector)
        assert ipc.event is not None and ipc.control is not None
        self.ipc = ipc
        self.selector.register(ipc.event, selectors.EVENT_READ, "event")
        self.selector.register(ipc.control, selectors.EVENT_READ, "control")
        self.model = lm.LayoutModel(persisted_modes=self.persisted)
        ipc.model = self.model
        self.model.set_outputs(outputs, now)
        self.pid_written = False
        self.published_ready = False
        self.overview_published = self.model.overview_open
        self.bad = 0
        self.attempt = 0
        self.retry_at = 0.0
        self._clear_viewport_fix()
        rt.log(f"connected {path}")

    def toggle(self) -> tuple[dict[str, Any], str | None]:
        """Во время каскада ставить toggle в очередь, иначе выполнять сразу."""
        if self.ipc is None:
            return {}, "watcher not connected"
        if self._marker_active():
            if self.pending_toggles >= MAX_PENDING_TOGGLES:
                return {}, "cascade in progress"
            self.pending_toggles += 1
            return {"queued": True}, None
        return self._toggle_now()

    def _toggle_now(self) -> tuple[dict[str, Any], str | None]:
        """Синхронно: состояние на диске до ответа Ok; сигнал 10 шлёт layout.sh click."""
        assert self.ipc is not None
        error = self.model.toggle_error()
        if error:
            return {}, error
        # Новый toggle сбрасывает неиспользованный viewport-фикс прошлого переключения.
        self._clear_viewport_fix()
        ws = self.model.active_ws
        queued = self.ipc.drop_ws(ws, self.selector) if ws is not None else set()
        inflight = self.ipc.inflight_tokens(ws)
        result, error = self.model.toggle(time.monotonic(), inflight, queued)
        if error:
            return {}, error
        if (
            result["mode"] == proto.MODE_NIRI
            and ws is not None
            and self.model.viewport_fix_needed(ws)
        ):
            self.viewport_fix_ws = ws
            self.viewport_fix_at = time.monotonic()
        self.persisted = self.model.persistent_modes()
        self.store.save_modes(self.persisted)
        self._gaps_sync()  # до ответа ctl: конфиг и иконка меняются вместе
        now = time.monotonic()
        self.published_ready = self.model.ready
        self.state_dirty = not self.store.write_state(self.model, os.getpid())
        self.state_retry_at = 0.0 if not self.state_dirty else now + 1.0
        self._drain()
        # Сначала SetWindowWidth, затем LoadConfigFile: порядок в IPC детерминирован.
        self._request_reload()
        return result, None

    def _request_reload(self) -> None:
        """Best-effort: перечитать конфиг через IPC, не блокируя event loop."""
        if self.ipc is None:
            return
        self.reload_seq += 1
        self.reload_token = self.reload_seq
        self.ipc.enqueue(self.reload_token, proto.load_config_action(), "config", 0, self.selector)

    def _gaps_sync(self) -> bool:
        """Опубликовать 10 объявлений столов с gaps по режиму; True при изменении."""
        modes = proto.gaps_modes(
            self.model.modes, self.model.workspaces, self.model.persisted_modes
        )
        return self.gaps.write(proto.gaps_content(modes))

    def _drain(self) -> None:
        """Отправить все действия из outbox в IPC."""
        assert self.ipc is not None
        items = self.model.outbox
        self.model.outbox = []
        for token, action, ws in items:
            self.ipc.enqueue(token, action, "action", ws, self.selector)
            rt.log(f"action ws={ws} {json.dumps(action, separators=(',', ':'))}")

    def _focused_window_id(self, ws: int) -> int | None:
        """ID единственного фокусного окна стола (включая floating); иначе None."""
        ids = [
            win["id"]
            for win in self.model.windows.values()
            if win.get("workspace_id") == ws and win.get("is_focused")
        ]
        return ids[0] if len(ids) == 1 else None

    def _first_tiled_window_id(self, ws: int) -> int | None:
        """ID самого левого тайлового окна стола по индексу колонки."""
        best: tuple[int, int] | None = None
        for win in self.model.windows.values():
            if win.get("workspace_id") != ws or win.get("is_floating"):
                continue
            pos = proto.as_list(win["layout"].get("pos_in_scrolling_layout"))
            col = proto.as_int(pos[0]) if pos else None
            if col is None:
                continue
            candidate = (col, win["id"])
            if best is None or candidate < best:
                best = candidate
        return best[1] if best is not None else None

    def _marker_active(self) -> bool:
        """Активен ли маркер каскада (любого направления)."""
        return rt.cascade_marker_active(self.store.dir)

    def _nudge_viewport(self, ws: int) -> bool:
        """Показать левую колонку и вернуть фокус."""
        if self.ipc is None or self.model.active_ws != ws or self.model.overview_open:
            return False
        focus_id = self._focused_window_id(ws)
        focused_floating = (
            focus_id is not None
            and (self.model.windows.get(focus_id) or {}).get("is_floating") is True
        )
        if focused_floating:
            # FocusColumnFirst не прокручивает viewport при фокусе на floating:
            # сначала фокусируем левое тайловое окно, затем возвращаем фокус.
            first = self._first_tiled_window_id(ws)
            lead = (
                proto.focus_window_action(first)
                if first is not None
                else proto.focus_column_first_action()
            )
            self.ipc.enqueue(0, lead, "focus", ws, self.selector)
        else:
            self.ipc.enqueue(0, proto.focus_column_first_action(), "focus", ws, self.selector)
        if focus_id is None:
            self.ipc.enqueue(0, proto.focus_column_last_action(), "focus", ws, self.selector)
        else:
            self.ipc.enqueue(0, proto.focus_window_action(focus_id), "focus", ws, self.selector)
        rt.log(f"viewport fix ws={ws}")
        return True

    def _ws_settled(self, ws: int) -> bool:
        """Все действия стола доставлены, а наблюдаемые доли совпадают с управляемыми."""
        if any(item[2] == ws for item in self.model.outbox):
            return False
        if self.ipc is not None:
            if any(kind == "action" and q_ws == ws for _, _, kind, q_ws in self.ipc.queue):
                return False
            if self.ipc.inflight is not None:
                _, kind, _, inf_ws = self.ipc.inflight
                if kind == "action" and inf_ws == ws:
                    return False
        return all(
            col.pending is None
            and col.observed is not None
            and proto.near(col.observed, col.managed)
            for key, col in self.model.columns.items()
            if key[0] == ws and col.state != "exempt_full"
        )

    def _arm_move_viewport(self, ws: int, now: float, force: bool = False) -> None:
        """Взвести таймер затишья после перемещения окна, не продлевая cap."""
        if self.move_viewport_ws != ws:
            self.move_viewport_ws = ws
            self.move_viewport_cap = now + MOVE_MAX_DELAY
            self.move_viewport_force = force
        else:
            self.move_viewport_force = self.move_viewport_force or force
        self.move_viewport_at = min(now + MOVE_SETTLE, self.move_viewport_cap)
        self.moved_candidates = {
            wid: entry for wid, entry in self.moved_candidates.items() if entry[0] != ws
        }

    def _reschedule_move_viewport(self, now: float) -> None:
        """Отложить нudge до затишья, но никогда не позже жёсткого предела."""
        if self.move_viewport_ws is not None:
            self.move_viewport_at = min(now + MOVE_SETTLE, self.move_viewport_cap)

    def _arm_viewport_reset(self, now: float) -> None:
        """Запланировать нudge после перехода окна в/из floating."""
        unfloat_ws = self.model.unfloat_viewport_ws
        float_ws = self.model.float_viewport_ws
        self.model.unfloat_viewport_ws = None
        self.model.float_viewport_ws = None
        ws = float_ws or unfloat_ws
        if (
            ws is not None
            and ws == self.model.active_ws
            and self.model.active_mode() == proto.MODE_NIRI
            and not self.model.overview_open
            and self.viewport_fix_ws is None
        ):
            self._arm_move_viewport(ws, now, force=float_ws == ws)

    def _clear_viewport_fix(self) -> None:
        """Сбросить отложенный viewport-фикс, таймеры и кандидатов перемещения."""
        self.viewport_fix_ws = None
        self.viewport_fix_armed = False
        self.viewport_fix_at = 0.0
        self.config_loaded_pending = False
        self.move_viewport_ws = None
        self.move_viewport_at = 0.0
        self.move_viewport_cap = 0.0
        self.move_viewport_force = False
        self.moved_candidates.clear()

    def _apply_viewport_fix(self) -> bool:
        """Вернуть viewport после LoadConfigFile."""
        ws = self.viewport_fix_ws
        self._clear_viewport_fix()
        return ws is None or self._nudge_viewport(ws)

    def _expire_viewport_fix(self, now: float) -> None:
        """Применить или снять viewport-фикс при отсутствии ConfigLoaded."""
        if self.viewport_fix_ws is None or now < self.viewport_fix_at + VIEWPORT_FIX_TIMEOUT:
            return
        rt.log(f"viewport fix timeout ws={self.viewport_fix_ws} armed={self.viewport_fix_armed}")
        if self.viewport_fix_armed:
            self._apply_viewport_fix()
        else:
            self._clear_viewport_fix()

    def _run_pending_toggles(self, now: float) -> None:
        """Выполнить отложенные ctl-toggle только при живом IPC и неактивном маркере."""
        if self.ipc is None or self.pending_toggles <= 0 or not self.model.ready:
            return
        if self._marker_active():
            return
        executed = 0
        while self.pending_toggles > 0 and executed < MAX_PENDING_TOGGLES:
            if self.ipc is None or self._marker_active() or not self.model.ready:
                return  # сохранить очередь до реконнекта/снятия маркера
            result, error = self._toggle_now()
            if error:
                rt.log(f"queued toggle failed: {error}")
                self.pending_toggles = 0
                return
            # Очередь уменьшаем только после сохранения состояния в _toggle_now():
            # pending_toggles==0 не должен опережать появление state.json на диске.
            self.pending_toggles -= 1
            executed += 1
            rt.log(f"queued toggle ws={result.get('ws')} mode={result.get('mode')}")

    def _publish_phase(self, *, active_id: str | None = None, done_id: str | None = None) -> None:
        """Опубликовать ack фазы каскада для event-driven координации с CLI."""
        self.phase_seq += 1
        self.store.write(
            rt.CASCADE_ACK,
            json.dumps(
                {
                    "pid": os.getpid(),
                    "seq": self.phase_seq,
                    "active_id": active_id,
                    "done_id": done_id,
                    "buffered": len(self.event_buffer),
                },
                separators=(",", ":"),
            ),
        )

    def _replay_buffered(self, lines: list[bytes]) -> None:
        """Проиграть буфер завершённой фазы (и свежие строки) одним отдельным батчем."""
        buffered = self.event_buffer
        self.event_buffer = []
        events: list[Any] = []
        for raw in buffered + lines:
            try:
                events.append(json.loads(raw))
            except ValueError:
                self._bad(f"bad event skipped: {raw[:60]!r}")
        self._process_events(events)

    def _flush_phase(self, now: float, *, include_socket: bool = True) -> None:
        """Сначала проиграть буфер завершённой фазы, затем drains и ack."""
        finished_id = self.marker_id
        self.marker_active = False
        self.marker_id = None
        if self.ipc is not None:
            if include_socket and not self._marker_active():
                self._read_events()  # буфер + свежие строки одним батчем
            else:
                # Новая фаза уже активна: строки из сокета не читаем,
                # чтобы события новой фазы не попали в батч предыдущей.
                self._replay_buffered([])
        self._run_pending_toggles(now)
        self._publish_phase(done_id=finished_id)

    def _sync_phase(self, now: float) -> tuple[bool, str | None]:
        """Сверить id фазы с маркером; при смене без зазора сбросить прежний буфер."""
        active, phase = rt.cascade_marker_phase(self.store.dir)
        if active:
            if self.marker_active and self.marker_id != phase:
                self._flush_phase(now, include_socket=False)
                active, phase = rt.cascade_marker_phase(self.store.dir)
            if active and phase != self.marker_id:
                self.marker_active = True
                self.marker_id = phase
                self._publish_phase(active_id=phase)
        return active, phase

    def _after_control_reply(self) -> None:
        """Собрать журнал control и связать ответ reload с событием ConfigLoaded."""
        assert self.ipc is not None
        for line in self.ipc.logs:
            rt.log(line)
        self.ipc.logs.clear()
        reply = self.ipc.config_reply
        if reply is None:
            return
        self.ipc.config_reply = None
        token, ok = reply
        if token != self.reload_token:
            return  # устаревший/чужой ответ reload
        if not ok:
            rt.log("config reload failed; viewport fix cancelled")
            self._clear_viewport_fix()
            return
        if self.viewport_fix_ws is not None:
            self.viewport_fix_armed = True
            self.viewport_fix_at = time.monotonic()
        if self.config_loaded_pending and self.viewport_fix_armed:
            self._apply_viewport_fix()

    def _buffer_events(self, lines: list[bytes]) -> None:
        """Буферизовать сырые события при активном маркере; при переполнении — сброс."""
        if not lines:
            return
        self.event_buffer.extend(lines)
        if len(self.event_buffer) <= EVENT_BUFFER_LIMIT:
            return
        rt.log(f"cascade event buffer overflow ({len(self.event_buffer)} lines); flushing")
        self._replay_buffered([])

    def _read_events(self) -> None:
        """Прочитать события IPC (и буфер) в порядке; при маркере только буферизовать."""
        assert self.ipc is not None
        try:
            lines = self.ipc.event_lines()
        except OSError as exc:
            self._disconnect(str(exc))
            return
        active, _ = self._sync_phase(time.monotonic())
        if active:
            self._buffer_events(lines)
            return
        if self.marker_active:
            self._flush_phase(time.monotonic(), include_socket=False)
        self._replay_buffered(lines)

    def _process_events(self, events: list[Any]) -> None:
        """Применить батч событий к модели и запланировать ответные действия."""
        assert self.ipc is not None
        config_loaded = False
        config_failed = False
        for ev in events:
            if not isinstance(ev, dict) or len(ev) != 1 or "ConfigLoaded" not in ev:
                continue
            failed = proto.as_dict(ev["ConfigLoaded"]).get("failed")
            if failed is False:
                config_loaded = True
            elif failed is True:
                config_failed = True
        # До feed: закрытые окна ещё есть в модели — проверяем тайловые окна
        # активного стола независимо от порядка событий фокуса и закрытия.
        closed_ws = self.model.active_ws
        closed_active_tile = False
        for ev in events:
            if not isinstance(ev, dict) or len(ev) != 1 or "WindowClosed" not in ev:
                continue
            wid = proto.as_int(proto.as_dict(ev["WindowClosed"]).get("id"))
            win = self.model.windows.get(wid) if wid is not None else None
            if (
                win is not None
                and not win.get("is_floating")
                and win.get("workspace_id") == closed_ws
            ):
                closed_active_tile = True
                break
        if events:
            now = time.monotonic()
            before_ws = {wid: win.get("workspace_id") for wid, win in self.model.windows.items()}
            before_windows = set(before_ws)
            before = self.model.dump()
            rejected = self.model.feed(events, now)
            if rejected:
                self._bad(f"rejected {rejected} malformed event(s)")
            # active_ws/active_mode/modes/ready/columns — всё, что читает иконка.
            if self.model.dump() != before:
                self.state_dirty = True
            if self.model.overview_open != self.overview_published:
                self.state_dirty = True
            persisted = self.model.persistent_modes()
            if self.persisted != persisted:
                self.persisted = persisted
                self.store.save_modes(self.persisted)
            # Переезд окна может прийти несколькими батчами: помним кандидатов
            # до истечения TTL, отбрасывая исчезнувшие и переехавшие дальше окна.
            self.moved_candidates = {
                wid: entry
                for wid, entry in self.moved_candidates.items()
                if entry[1] > now
                and (win := self.model.windows.get(wid)) is not None
                and win.get("workspace_id") == entry[0]
            }
            for wid, win in self.model.windows.items():
                old_ws = before_ws.get(wid)
                new_ws = win.get("workspace_id")
                if (
                    wid in before_ws
                    and not win.get("is_floating")
                    and new_ws is not None
                    and old_ws != new_ws
                ):
                    self.moved_candidates[wid] = (new_ws, now + MOVE_CANDIDATE_TTL)
            cur_ws = self.model.active_ws
            moved_now_active = any(
                not win.get("is_floating")
                and win.get("workspace_id") == cur_ws
                and wid in before_ws
                and before_ws[wid] != cur_ws
                for wid, win in self.model.windows.items()
            )
            moved_in_active = moved_now_active or (
                cur_ws is not None and any(ws == cur_ws for ws, _ in self.moved_candidates.values())
            )
            relevant = any(
                name in MOVE_RELEVANT_EVENTS
                for ev in events
                if isinstance(ev, dict) and len(ev) == 1
                for name in ev
            )
            if relevant:
                self._reschedule_move_viewport(now)
            # Закрытие тайлового окна или возврат окна с другого стола:
            # Niri оставляет фокус в правой колонке, а левую не показывает —
            # нudge до ConfigLoaded/после width-действий.
            viewport_ws = (
                cur_ws is not None
                and self.model.active_mode() == proto.MODE_NIRI
                and not self.model.overview_open
                and self.viewport_fix_ws != cur_ws
                and self.model.viewport_fix_needed(cur_ws)
            )
            if closed_active_tile and cur_ws == closed_ws and viewport_ws:
                # Немедленный нudge закрытия/возврата заменяет отложенный.
                self.model.unfloat_viewport_ws = None
                self.model.float_viewport_ws = None
                if self.move_viewport_ws == cur_ws:
                    self.move_viewport_ws = None
                    self.move_viewport_at = 0.0
                    self.move_viewport_cap = 0.0
                    self.move_viewport_force = False
                self._drain()
                self._nudge_viewport(cur_ws)
            self._arm_viewport_reset(now)
            if moved_in_active and cur_ws is not None:
                self._arm_move_viewport(cur_ws, now)
            if config_failed:
                if self.viewport_fix_ws is not None:
                    rt.log("config load failed; viewport fix cancelled")
                self._clear_viewport_fix()
            elif config_loaded and self.viewport_fix_ws is not None:
                if self.viewport_fix_armed:
                    self._apply_viewport_fix()
                else:  # ConfigLoaded пришёл раньше Ok reload — ждём ответ в этой итерации
                    self.config_loaded_pending = True
            # open-focused false на правилах стола: Niri не фокусирует новое окно
            # на активном столе — фокусируем его сами (кроме превью ueberzugpp_*).
            new_ids = set(self.model.windows) - before_windows
            ws = self.model.active_ws
            if (
                new_ids
                and getattr(self.model, "bootstrapped", True)
                and ws is not None
                and not self.model.overview_open
            ):
                helpers = helper_window_ids(events)
                new_on_ws = [
                    (wid, win)
                    for wid in new_ids
                    if (win := self.model.windows.get(wid)) is not None
                    and win.get("workspace_id") == ws
                ]
                candidates = [
                    wid
                    for wid, win in new_on_ws
                    if wid not in helpers and not win.get("is_focused")
                ]
                if candidates and not any(win.get("is_focused") for _, win in new_on_ws):
                    wid = max(candidates)
                    self.ipc.enqueue(0, proto.focus_window_action(wid), "focus", ws, self.selector)
                    rt.log(f"focus new window ws={ws} id={wid}")

    def _bad(self, message: str) -> None:
        """Учесть битое событие и логировать первое из серии."""
        self.bad += 1
        if self.bad == 1:
            rt.log(message)
        elif self.bad == 50:
            rt.log(f"suppressed further bad-event logs (count={self.bad})")

    def _publish(self, now: float) -> None:
        """Опубликовать state.json и watch.pid после ready; ошибки I/O не роняют демон."""
        if not self.model.ready or self.model.outputs_dirty:
            return  # pid/state только после ready + свежих Outputs
        fresh = self.model.ready != self.published_ready
        overview_changed = self.model.overview_open != self.overview_published
        if self.state_dirty or fresh or overview_changed:
            if now < self.state_retry_at:
                return
            if fresh and self._gaps_sync():  # только первая публикация/реконнект
                self._request_reload()
            self.published_ready = self.model.ready  # не перезапрашивать reload при ошибке
            if self.store.write_state(self.model, os.getpid()):
                self.state_dirty = False
                self.state_retry_at = 0.0
                if overview_changed:
                    rt.log(f"overview {self.model.overview_open}; zoom refresh")
                    signal_waybar_zoom()
                self.overview_published = self.model.overview_open
            else:
                self.state_dirty = True
                self.state_retry_at = now + 1.0
                return
        if not self.pid_written and now >= self.state_retry_at:
            if self.store.write_pid(os.getpid()):
                self.pid_written = True
            else:
                self.state_retry_at = now + 1.0

    def _timeout(self, now: float) -> float | None:
        """Время до ближайшего таймера; опрос маркера ≤50 мс в простое и ≤20 мс при каскаде."""
        remaining = rt.cascade_marker_remaining(self.store.dir)
        if remaining is not None:
            return min(remaining, MARKER_POLL)
        cap = MARKER_POLL if self.marker_active else IDLE_POLL
        times = [self.model.deadline(), self.retry_at, self.state_retry_at]
        if self.ipc is not None:
            times.append(self.ipc.outputs_retry_at)
            if self.ipc.control is None:
                times.append(self.ipc.retry_at)
            if self.ipc.inflight:
                times.append(self.ipc.inflight[2])
        if self.move_viewport_ws is not None:
            times.append(self.move_viewport_at)
        if self.viewport_fix_ws is not None:
            times.append(self.viewport_fix_at + VIEWPORT_FIX_TIMEOUT)
        if self.ctl is not None:
            times.extend(c.deadline for c in self.ctl.clients.values())
            if self.ctl.listener is None:
                times.append(self.ctl.retry_at)
        times = [t for t in times if t is not None and t > now]
        delay = min(times) - now if times else cap
        return min(delay, cap)

    def _disconnect(self, reason: str) -> None:
        """Отключиться, удалить PID/state и запланировать реконнект."""
        rt.log(f"disconnected: {reason}")
        self.store.remove("watch.pid")
        self.store.remove("state.json")
        self.pid_written = self.published_ready = False
        self.state_dirty = False
        self.overview_published = False
        self.event_buffer.clear()
        # pending_toggles сохраняем: отложенные ctl-toggle выполнятся после реконнекта.
        self._clear_viewport_fix()
        if self.ipc is not None:
            self.ipc.close(self.selector)
            self.ipc = None
        self.model = lm.LayoutModel(persisted_modes=self.persisted)
        self.model.mark_outputs_dirty()
        self._backoff(time.monotonic())

    def _service_selector(self, key: selectors.SelectorKey, now: float) -> bool:
        """Обслужить signal/ctl из селектора; False, если ключ от Niri IPC."""
        if key.data == "signal":
            try:
                os.read(self.rpipe, 4096)
            except OSError:
                pass
            return True
        if key.data == "ctl-listen":
            assert self.ctl is not None
            self.ctl.accept(self.selector, now)
            return True
        if key.data == "ctl-client":
            assert self.ctl is not None
            client_sock = key.fileobj
            if isinstance(client_sock, socket.socket):
                if key.events & selectors.EVENT_WRITE:
                    self.ctl.write(client_sock, self.selector)
                else:
                    self.ctl.read(client_sock, self.selector, now, self.toggle)
            return True
        return False

    def _wait_marker(self, now: float) -> None:
        """При маркере буферизовать поток событий, не трогая модель/outbox/таймеры."""
        assert self.ctl is not None
        self.ctl.expire(self.selector, now)
        if self.ipc is None and now >= self.retry_at:
            # Отключение во время каскада не должно ждать истечения маркера:
            # восстановить IPC, сохранив очередь ctl-toggle.
            self.connect(now)
        for key, _ in self.selector.select(self._timeout(now)):
            if self.stop:
                break
            if self._service_selector(key, now):
                continue
            if key.data == "event" and self.ipc is not None:
                self._read_events()  # только буферизация сырых строк

    def run(self) -> None:
        """Главный event loop вотчера до сигнала остановки."""
        self.ctl = rt.CtlServer(str(self.store.path("ctl.sock")), self.selector)
        while not self.stop:
            now = time.monotonic()
            marker, phase = rt.cascade_marker_phase(self.store.dir)
            if (self.marker_active and (not marker or phase != self.marker_id)) or (
                self.event_buffer and not marker
            ):
                # Фаза снята/истекла или заменена новой без видимого зазора:
                # сначала проиграть её буфер отдельным батчем, затем обработать новую.
                # Вторая ветка страхует фазу, созданную и снятую между опросами.
                self._flush_phase(now)
                marker, phase = rt.cascade_marker_phase(self.store.dir)
            if marker and phase != self.marker_id:
                self._publish_phase(active_id=phase)
            self.marker_active = marker
            self.marker_id = phase if marker else None
            if marker:
                self._wait_marker(now)
                continue
            for line in self.model.logs:
                rt.log(line)
            self.model.logs.clear()
            if self.model.expire_pending(now):
                self.state_dirty = True
            self.ctl.expire(self.selector, now)
            if self.ipc is None:
                if now >= self.retry_at:
                    self.connect(now)
                    continue
                # ctl и сигналы обслуживаем и без Niri IPC: toggle отвечает
                # ошибкой сразу, не дожидаясь реконнекта.
                selected = self.selector.select(self._timeout(now))
                event_now = time.monotonic()
                for key, _ in selected:
                    if self.stop:
                        break
                    self._service_selector(key, event_now)
                continue
            if self.event_buffer or b"\n" in self.ipc.evbuf:
                self._read_events()
                if self.ipc is None:
                    continue
            self._run_pending_toggles(now)
            if (
                self.model.outputs_dirty
                and not self.ipc.wants_outputs(now)
                and now >= self.ipc.outputs_retry_at
            ):
                self.ipc.enqueue(0, "Outputs", "outputs", 0, self.selector)
            self._drain()
            if self.move_viewport_ws is not None and now >= self.move_viewport_at:
                ws = self.move_viewport_ws
                cap = self.move_viewport_cap
                force = self.move_viewport_force
                self.move_viewport_ws = None
                self.move_viewport_at = 0.0
                self.move_viewport_cap = 0.0
                self.move_viewport_force = False
                if (
                    ws == self.model.active_ws
                    and self.model.active_mode() == proto.MODE_NIRI
                    and not self.model.overview_open
                    and self.viewport_fix_ws != ws
                    and (force or self.model.viewport_fix_needed(ws))
                ):
                    settled = self._ws_settled(ws)
                    if not settled and now < cap:
                        self.move_viewport_ws = ws
                        self.move_viewport_cap = cap
                        self.move_viewport_force = force
                        self.move_viewport_at = min(now + MOVE_SETTLE, cap)
                    else:
                        if not settled:
                            rt.log(f"viewport fix fallback ws={ws}")
                        self._nudge_viewport(ws)
            self._publish(now)
            # Реконнект и timeout control управляются таймером, не selector.
            if (self.ipc.control is None and now >= self.ipc.retry_at) or (
                self.ipc.inflight and now >= self.ipc.inflight[2]
            ):
                self.ipc.control_ready(self.selector, now)
                self._after_control_reply()
                self._drain()
                self._arm_viewport_reset(now)
            self._expire_viewport_fix(now)
            for key, _ in self.selector.select(self._timeout(now)):
                if self.stop:
                    break
                if self._service_selector(key, now):
                    continue
                if key.data == "event":
                    self._read_events()
                    if self.ipc is None:
                        continue
                elif key.data == "control":
                    if self.ipc is None:
                        continue
                    control_now = time.monotonic()
                    self.ipc.control_ready(self.selector, control_now)
                    self._after_control_reply()
                    self._drain()
                    self._arm_viewport_reset(control_now)
        self.cleanup()

    def cleanup(self) -> None:
        """Закрыть IPC, ctl, pipes и удалить рабочие файлы."""
        if self.cleaned:
            return
        self.cleaned = True
        if self.ipc is not None:
            self.ipc.close(self.selector)
        if self.ctl is not None:
            self.ctl.shutdown(self.selector)
        self.selector.close()
        try:
            signal.set_wakeup_fd(-1)
        except ValueError:
            pass
        os.close(self.rpipe)
        os.close(self.wpipe)
        self.store.remove("ctl.sock")
        self.store.remove("watch.pid")
        self.store.remove("state.json")
        self.store.remove(rt.CASCADE_ACK)


def _pid_cmdline(pid: int) -> list[str] | None:
    """Безопасно прочитать argv процесса; None, если процесс недоступен."""
    if pid <= 0:
        return None
    try:
        data = Path(f"/proc/{pid}/cmdline").read_bytes()
    except (OSError, ValueError):
        return None
    parts = [part.decode("utf-8", "replace") for part in data.split(b"\0") if part]
    return parts or None


def _is_watcher_argv(argv: list[str] | None) -> bool:
    """Проверить по cmdline, что процесс — наш вотчер `layout_watch.py watch`."""
    if not argv:
        return False
    exe = Path(argv[0]).name
    args = argv[1:]
    return (
        (exe.startswith("python") or exe == "env")
        and "watch" in args
        and any(Path(arg).name == "layout_watch.py" for arg in args)
    )


def _is_watcher_pid(pid: int) -> bool:
    """Жив ли именно вотчер с этим pid (защита от повторного использования pid)."""
    return pid > 0 and pid != os.getpid() and _is_watcher_argv(_pid_cmdline(pid))


def _flock(path: Path, wait: float = 0.0) -> int | None:
    """Взять flock без блокировки с ограниченным ожиданием; вернуть fd или None."""
    deadline = time.monotonic() + wait
    while True:
        fd = os.open(path, os.O_CREAT | os.O_RDWR, 0o600)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            return fd
        except OSError:
            os.close(fd)
            if time.monotonic() >= deadline:
                return None
            time.sleep(0.05)


def _terminate_watcher(pid: int, store: rt.Store, timeout: float) -> bool:
    """SIGTERM точно по pid, затем ждать выхода и освобождения watch.lock."""
    if not _is_watcher_pid(pid):
        return True  # нет/чужой pid: сигнал не шлём
    try:
        os.kill(pid, signal.SIGTERM)
    except ProcessLookupError:
        return True
    except OSError:
        return False
    deadline = time.monotonic() + timeout
    while True:
        lock = _flock(store.path("watch.lock"))
        if lock is not None:
            os.close(lock)
        if not _is_watcher_pid(pid) and lock is not None:
            return True
        if time.monotonic() >= deadline:
            return False
        time.sleep(0.05)


def _spawn_watcher() -> subprocess.Popen[bytes]:
    """Запустить новый detached watch тем же интерпретатором, env сохранить."""
    script = str(Path(__file__).resolve())
    with open(WATCH_LOG, "ab") as handle:
        return subprocess.Popen(
            [sys.executable, "-B", script, "watch"],
            stdin=subprocess.DEVNULL,
            stdout=handle,
            stderr=subprocess.STDOUT,
            start_new_session=True,
            env=os.environ.copy(),
        )


def _wait_ready(store: rt.Store, proc: subprocess.Popen[bytes], timeout: float) -> bool:
    """Ждать ready state.json и watch.pid именно нового процесса."""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if proc.poll() is not None:
            return False
        state = store.read("state.json")
        if (
            store.read_pid() == proc.pid
            and isinstance(state, dict)
            and state.get("ready")
            and state.get("pid") == proc.pid
        ):
            return True
        time.sleep(0.05)
    return False


def restart() -> int:
    """Перезапустить вотчер: остановить старый, запустить новый watch, вывести JSON."""
    store = rt.Store()
    rlock = _flock(store.path("restart.lock"), wait=RESTART_READY_TIMEOUT)
    if rlock is None:
        print(json.dumps({"ok": False, "Err": "restart in progress"}, separators=(",", ":")))
        return 1
    try:
        old_pid = store.read_pid()
        if old_pid and not _terminate_watcher(old_pid, store, RESTART_STOP_TIMEOUT):
            print(
                json.dumps(
                    {"ok": False, "Err": "old watcher did not exit", "pid": old_pid},
                    separators=(",", ":"),
                )
            )
            return 1
        lock = _flock(store.path("watch.lock"))
        if lock is None:
            print(json.dumps({"ok": False, "Err": "watcher lock busy"}, separators=(",", ":")))
            return 1
        os.close(lock)
        try:
            proc = _spawn_watcher()
        except OSError as exc:
            print(json.dumps({"ok": False, "Err": str(exc)}, separators=(",", ":")))
            return 1
        ready = _wait_ready(store, proc, RESTART_READY_TIMEOUT)
        if proc.poll() is not None:
            print(
                json.dumps(
                    {"ok": False, "Err": "new watcher exited", "pid": proc.pid},
                    separators=(",", ":"),
                )
            )
            return 1
        print(json.dumps({"ok": True, "pid": proc.pid, "ready": ready}, separators=(",", ":")))
        return 0
    finally:
        os.close(rlock)


def status() -> int:
    """Вывести JSON со статусом вотчера; код 0 при ready."""
    store = rt.Store()
    state = store.read("state.json")
    pid = store.read_pid()
    alive = False
    if pid is not None and pid > 0:
        try:
            os.kill(pid, 0)
            alive = True
        except OSError:
            pass
    ok = bool(alive and isinstance(state, dict) and state.get("ready"))
    print(
        json.dumps(
            {
                "ok": ok,
                "pid": pid,
                "alive": alive,
                "active_mode": state.get("active_mode") if isinstance(state, dict) else None,
            },
            separators=(",", ":"),
        )
    )
    return 0 if ok else 1


def toggle_cli() -> int:
    """Отправить toggle через ctl.sock и вывести ответ."""
    store = rt.Store()
    sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    sock.settimeout(1.0)
    try:
        sock.connect(str(store.path("ctl.sock")))
        sock.sendall(b'{"cmd":"toggle"}\n')
        line = b""
        while b"\n" not in line:
            chunk = sock.recv(4096)
            if not chunk:
                break
            line += chunk
    except OSError as exc:
        print(json.dumps({"Err": str(exc)}, separators=(",", ":")))
        return 1
    finally:
        sock.close()
    text = line.split(b"\n", 1)[0].decode("utf-8", "replace")
    try:
        reply = json.loads(text)
    except ValueError:
        reply = None
    if not isinstance(reply, dict) or "Ok" not in reply:
        print(
            json.dumps(
                {"Err": f"invalid ctl reply: {text[:80]!r}"},
                separators=(",", ":"),
            )
        )
        return 1
    print(json.dumps(reply, separators=(",", ":")))
    return 0


def main() -> int:
    """Точка входа: watch, status, toggle или restart."""
    mode = sys.argv[1] if len(sys.argv) > 1 else "watch"
    if mode == "watch":
        store = rt.Store()
        lock = store.lock()
        if lock is None:
            return 0
        store.stale()
        watcher = Watcher(store)
        watcher.setup()
        try:
            watcher.run()
        finally:
            watcher.cleanup()
        return 0
    if mode == "status":
        return status()
    if mode == "toggle":
        return toggle_cli()
    if mode == "restart":
        return restart()
    print(f"usage: {sys.argv[0]} watch|status|toggle|restart", file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
