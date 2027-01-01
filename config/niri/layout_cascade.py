"""Перехват новых окон Niri при активном каскаде (durable cascade state).

Работает поверх модели/IPC вотчера через явный интерфейс WatcherHost; не создаёт
новых блокировок и не трогает тайловые правила/режимы. При активном состоянии
каскада новые обычные окна получают геометрию 75% по центру без реконсиляции,
а существующие окна каскада не затрагиваются.
"""

from __future__ import annotations

import selectors
import sys
from collections.abc import Callable, Collection
from pathlib import Path
from typing import Any, Protocol

_SCRIPTS = str(Path(__file__).resolve().parents[1] / "scripts")
if _SCRIPTS not in sys.path:
    sys.path.insert(0, _SCRIPTS)
import wm_cascade.state as cs  # ty: ignore[import-not-found]
import wm_floating.common as wf  # ty: ignore[import-not-found]
import wm_floating.niri_ipc as nipc  # ty: ignore[import-not-found]

import layout_model as lm
import layout_proto as proto
import layout_runtime as rt

CASCADE_FALLBACK_OUTPUT = (1920, 1080)  # геометрия до прихода Outputs


class WatcherHost(Protocol):
    """Минимальный интерфейс вотчера для перехватчика каскада."""

    model: lm.LayoutModel
    ipc: rt.NiriIPC | None
    selector: selectors.DefaultSelector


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


def state_workspaces() -> list[str]:
    """Список ws_id из файлов cascade-state-niri-<ws>.json в приватном runtime."""
    prefix = f"{cs.CASCADE_PREFIX}niri-"
    try:
        return [
            name[len(prefix) : -5]
            for path in Path(wf.lock_dir()).iterdir()
            if (name := path.name).startswith(prefix)
            and name.endswith(".json")
            and len(name) > len(prefix) + 5
        ]
    except OSError:
        return []


class CascadeInterceptor:
    """Перехватывает новые окна по durable state и держит их в floating до unfloat."""

    def __init__(
        self,
        host: WatcherHost,
        *,
        session: Callable[[], str],
        log: Callable[[str], None],
    ) -> None:
        self.host = host
        self.session = session
        self.log = log
        self.hold: dict[int, int] = {}  # id перехваченного окна -> ws

    def _state_ok(
        self,
        ws: Any,
        live: Any = None,
        *,
        session: str | None = None,
    ) -> dict[str, Any] | None:
        """Вернуть валидный state для текущей сессии, иначе None."""
        token = self.session() if session is None else session
        try:
            if not cs.is_active("niri", ws, session=token, live=live):
                return None
            return cs.load_state("niri", ws)
        except (OSError, ValueError, wf.ToggleError) as exc:
            self.log(f"cascade state read failed ws={ws}: {exc}")
            return None

    def _write_ids(self, ws: int, ids: list[str], state: dict[str, Any]) -> None:
        """Сохранить ids, не меняя сессию существующего state."""
        session = state.get("session") or self.session() or None
        cs.commit("niri", ws, ids, session=session)

    def _release_win(self, wid: int) -> None:
        """Снять hold окна и убрать его очередные cascade-действия."""
        self.hold.pop(wid, None)
        if self.host.ipc is not None:
            self.host.ipc.drop_cascade(wid=wid, selector=self.host.selector)

    def _release_ws(self, ws: int) -> None:
        """Снять hold и убрать очередные cascade-действия всего стола."""
        for wid, hold_ws in list(self.hold.items()):
            if hold_ws == ws:
                self.hold.pop(wid, None)
        if self.host.ipc is not None:
            self.host.ipc.drop_cascade(ws=ws, selector=self.host.selector)

    @staticmethod
    def _live_map(
        events: list[Any], model: lm.LayoutModel
    ) -> tuple[dict[int, int], dict[int, int], set[int] | None, bool]:
        """Окна(id->ws), столы закрытых окон, snapshot столов, флаг WindowsChanged."""
        live = {
            wid: win["workspace_id"]
            for wid, win in model.windows.items()
            if isinstance(win.get("workspace_id"), int)
        }
        closed_ws: dict[int, int] = {}
        present_ws: set[int] | None = None
        has_win_snapshot = False
        for ev in events:
            if not isinstance(ev, dict) or len(ev) != 1:
                continue
            name, payload = next(iter(ev.items()))
            body = proto.as_dict(payload)
            if name == "WindowClosed":
                wid = proto.as_int(body.get("id"))
                if wid is not None:
                    if wid in live:
                        closed_ws[wid] = live[wid]
                    live.pop(wid, None)
            elif name == "WindowOpenedOrChanged":
                win = proto.as_dict(body.get("window"))
                wid, ws = proto.as_int(win.get("id")), proto.as_int(win.get("workspace_id"))
                if wid is not None and ws is not None:
                    live[wid] = ws
            elif name == "WindowsChanged":
                raw = body.get("windows")
                if isinstance(raw, list):
                    has_win_snapshot = True
                    live = {}
                    for item in raw:
                        win = proto.as_dict(item)
                        wid = proto.as_int(win.get("id"))
                        ws = proto.as_int(win.get("workspace_id"))
                        if wid is not None and ws is not None:
                            live[wid] = ws
            elif name == "WorkspacesChanged":
                raw = body.get("workspaces")
                if isinstance(raw, list):
                    present_ws = {
                        ws_id
                        for ws in raw
                        if (ws_id := proto.as_int(proto.as_dict(ws).get("id"))) is not None
                    }
        return live, closed_ws, present_ws, has_win_snapshot

    @staticmethod
    def _effective_focus(events: list[Any], model: lm.LayoutModel) -> tuple[int | None, bool]:
        """Активный стол и overview с учётом активаций внутри батча."""
        active = model.active_ws
        overview = model.overview_open
        for ev in events:
            if not isinstance(ev, dict) or len(ev) != 1:
                continue
            name, payload = next(iter(ev.items()))
            body = proto.as_dict(payload)
            if name == "WorkspacesChanged":
                raw = body.get("workspaces")
                if isinstance(raw, list):
                    parsed = [p for p in (proto.parse_workspace(w) for w in raw) if p]
                    if len(parsed) == len(raw):
                        focused = [p["id"] for p in parsed if p["is_focused"]]
                        active = focused[0] if focused else None
            elif name == "WorkspaceActivated":
                wid = proto.as_int(body.get("id"))
                if wid is None or wid <= 0:
                    continue  # как model.feed: битое событие игнорируется
                # model.feed при focused=False снимает is_focused со всех столов -> None.
                active = wid if body.get("focused") is True else None
            elif name == "OverviewOpenedOrClosed":
                flag = proto.parse_overview(body)
                if flag is not None:
                    overview = flag
        return active, overview

    def _prune(
        self,
        live: dict[int, int],
        closed_ws: dict[int, int],
        present_ws: set[int] | None,
        has_win_snapshot: bool,
    ) -> None:
        """Привести state/hold/очередь к закрытиям и снимкам после реконнекта."""
        session = self.session() or None
        try:
            if present_ws is not None:
                for key in state_workspaces():
                    if key.isdigit() and int(key) in present_ws:
                        continue
                    if self._state_ok(key, session=session) is None:
                        continue
                    cs.clear("niri", key)
                    if key.isdigit():
                        self._release_ws(int(key))
            if has_win_snapshot:
                for key in state_workspaces():
                    if not key.isdigit():
                        continue
                    ws = int(key)
                    if self._state_ok(key, session=session) is None:
                        continue
                    live_ws = [str(wid) for wid, w in live.items() if w == ws]
                    result = cs.prune("niri", key, live_ws, session=session)
                    if result is None:
                        self._release_ws(ws)
                    else:
                        ids = set(result["ids"])
                        for wid, hold_ws in list(self.hold.items()):
                            if hold_ws == ws and str(wid) not in ids:
                                self._release_win(wid)
            for wid, ws in closed_ws.items():
                self._release_win(wid)
                state = self._state_ok(ws)
                if state is None or str(wid) not in state["ids"]:
                    continue
                remaining = [
                    item
                    for item in state["ids"]
                    if item != str(wid) and item.isdigit() and live.get(int(item)) == ws
                ]
                if remaining:
                    if remaining != state["ids"]:
                        self._write_ids(ws, remaining, state)
                else:
                    cs.clear("niri", ws)
                    self._release_ws(ws)
        except (OSError, ValueError, wf.ToggleError, TypeError) as exc:
            self.log(f"cascade state prune failed: {exc}")
        for wid, ws in list(self.hold.items()):
            if self._state_ok(ws) is None:
                self._release_win(wid)
        if self.host.ipc is not None:
            queued_ws = {item[3] for item in self.host.ipc.queue if item[2] == "cascade"}
            for ws in queued_ws:
                if self._state_ok(ws) is None:
                    self._release_ws(ws)

    @staticmethod
    def _new_windows(
        events: list[Any], model: lm.LayoutModel, hold: Collection[int]
    ) -> list[tuple[int, int, dict[str, Any]]]:
        """Новые (ещё не в модели и не в hold) окна из сырых событий батча."""
        known = set(model.windows) | set(hold)
        seen: set[int] = set()
        found: list[tuple[int, int, dict[str, Any]]] = []
        for ev in events:
            if not isinstance(ev, dict) or len(ev) != 1:
                continue
            name, payload = next(iter(ev.items()))
            if name not in ("WindowOpenedOrChanged", "WindowsChanged"):
                continue
            body = proto.as_dict(payload)
            raw_windows = (
                [body.get("window")]
                if name == "WindowOpenedOrChanged"
                else proto.as_list(body.get("windows"))
            )
            for raw in raw_windows:
                win = proto.as_dict(raw)
                wid, ws = proto.as_int(win.get("id")), proto.as_int(win.get("workspace_id"))
                if wid is None or ws is None or wid <= 0 or ws <= 0 or wid in known or wid in seen:
                    continue
                seen.add(wid)
                found.append((wid, ws, win))
        return found

    def _geometry(self, ws: int) -> tuple[int, int, int, int]:
        """Центрированные 75% от логического выхода стола (с TOP_RESERVE)."""
        name = (self.host.model.workspaces.get(ws) or {}).get("output")
        dims = self.host.model.outputs.get(name) if isinstance(name, str) else None
        if dims is None:
            dims = next(iter(self.host.model.outputs.values()), CASCADE_FALLBACK_OUTPUT)
        return wf.float_geometry({"width": dims[0], "height": dims[1]})

    def _apply(
        self,
        wid: int,
        ws: int,
        win: dict[str, Any],
        *,
        active_ws: int | None,
        overview: bool,
    ) -> bool:
        """Записать id в state и поставить прямые IPC-действия в очередь."""
        ipc = self.host.ipc
        assert ipc is not None
        identifiers = (win.get("app_id"), win.get("title"), win.get("class"))
        if is_helper_window(*identifiers) or wf.is_excluded(identifiers):
            return False
        # Niri IPC 26.12 не отдаёт is_fullscreen; проверка best-effort для будущих версий.
        if win.get("is_fullscreen") is True:
            return False
        updated = cs.append_id("niri", ws, wid, session=self.session() or None)
        if updated is None:
            return False
        self.hold[wid] = ws
        key = str(wid)
        width, height, x, y = self._geometry(ws)
        actions = [
            nipc.niri_action_float(key)[0],
            nipc.niri_action_width_px(key, width)[0],
            nipc.niri_action_height_px(key, height)[0],
            nipc.niri_action_move_floating(key, x, y - wf.TOP_RESERVE)[0],
        ]
        if ws == active_ws and not overview:
            actions.append(nipc.niri_action_focus(key)[0])
        for inner in actions:
            # kind="cascade" и отрицательный токен не затрагивают fail_action/recover_ws.
            ipc.enqueue(-wid, {"Action": inner}, "cascade", ws, self.host.selector)
        self.log(f"cascade new window ws={ws} id={wid} state={len(updated['ids'])}")
        return True

    def action_failed(self, wid: int) -> None:
        """Снять hold, убрать cascade-очередь окна и только его id из state."""
        if self.host.ipc is not None:
            self.host.ipc.drop_cascade(wid=wid, selector=self.host.selector)
        ws = self.hold.pop(wid, None)
        if ws is None:
            return
        try:
            state = self._state_ok(ws)
            if state is None or str(wid) not in state["ids"]:
                return
            remaining = [item for item in state["ids"] if item != str(wid)]
            if remaining:
                self._write_ids(ws, remaining, state)
            else:
                cs.clear("niri", ws)
                self._release_ws(ws)
            self.log(f"cascade action failed; released ws={ws} id={wid}")
        except (OSError, ValueError, wf.ToggleError, TypeError) as exc:
            self.log(f"cascade failure cleanup failed ws={ws} id={wid}: {exc}")

    @staticmethod
    def _float_event(ev: Any, held: set[int]) -> Any:
        """Подменить заheld-окна на floating-копию (parse_window: layout={})."""
        if not isinstance(ev, dict) or len(ev) != 1:
            return ev
        name, payload = next(iter(ev.items()))
        if name not in ("WindowOpenedOrChanged", "WindowsChanged"):
            return ev
        body = proto.as_dict(payload)
        if name == "WindowOpenedOrChanged":
            win = proto.as_dict(body.get("window"))
            if proto.as_int(win.get("id")) not in held:
                return ev
            return {"WindowOpenedOrChanged": {**body, "window": {**win, "is_floating": True}}}
        raw = body.get("windows")
        if not isinstance(raw, list):
            return ev
        windows = []
        changed = False
        for item in raw:
            win = proto.as_dict(item)
            if proto.as_int(win.get("id")) in held:
                win = {**win, "is_floating": True}
                changed = True
            windows.append(win)
        return {"WindowsChanged": {**body, "windows": windows}} if changed else ev

    def process(self, events: list[Any]) -> tuple[list[Any], set[int]]:
        """До feed: перехватить новые окна и синтезировать floating; вернуть (events, excluded)."""
        assert self.host.ipc is not None
        try:
            model = self.host.model
            active_ws, overview = self._effective_focus(events, model)
            live, closed_ws, present_ws, has_win_snapshot = self._live_map(events, model)
            self._prune(live, closed_ws, present_ws, has_win_snapshot)
            held = set(self.hold)
            excluded: set[int] = set()
            for wid, ws, win in self._new_windows(events, model, held):
                if wid in held or wid not in live or live[wid] != ws:
                    continue
                live_ws = {str(other) for other, w in live.items() if w == ws}
                state = self._state_ok(ws, live=live_ws)
                if state is None:
                    continue
                if str(wid) in state["ids"]:
                    # Снимок после реконнекта: окно уже в каскаде — только hold,
                    # без повторных действий, чтобы не сбить геометрию/фокус.
                    self.hold[wid] = ws
                    held.add(wid)
                    excluded.add(wid)
                    continue
                try:
                    if self._apply(wid, ws, win, active_ws=active_ws, overview=overview):
                        held.add(wid)
                        excluded.add(wid)
                except (OSError, ValueError, wf.ToggleError, TypeError) as exc:
                    self.log(f"cascade new window error ws={ws} id={wid}: {exc}")
            return [self._float_event(ev, held) for ev in events], excluded
        except (OSError, ValueError, wf.ToggleError, KeyError, TypeError) as exc:
            self.log(f"cascade interception error: {exc}")
            return events, set()
