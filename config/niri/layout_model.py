"""Детерминированная модель раскладки: колонки, режимы, reconcile, toggle."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from typing import Any

from layout_proto import (
    FULL,
    HALF,
    MODE_MAX,
    MODE_NIRI,
    PENDING,
    PRIORITY,
    as_dict,
    as_float,
    as_int,
    as_list,
    default_mode,
    is_full,
    near,
    parse_changes,
    parse_modes,
    parse_outputs,
    parse_overview,
    parse_window,
    parse_workspace,
    set_width_action,
    stable_key,
)

__all__ = [
    "Column",
    "LayoutModel",
    "parse_modes",
    "parse_outputs",
]


@dataclass
class Column:
    """Состояние колонки: режим, наблюдаемая и управляемая доля."""

    state: str
    observed: float | None
    managed: float
    pending: tuple[int, float, frozenset[float], float] | None = None
    epoch: int = 0

    def dump(self) -> dict[str, Any]:
        """Словарь состояния колонки для state.json."""
        return {
            "state": self.state,
            "observed": round(self.observed, 4) if self.observed is not None else None,
            "managed": round(self.managed, 4),
        }


@dataclass
class LayoutModel:
    """Без I/O: outbox = [(token, action, ws)], события применяются батчем."""

    modes: dict[int, str] = field(default_factory=dict)
    persisted_modes: dict[str, str] = field(default_factory=dict)
    windows: dict[int, dict[str, Any]] = field(default_factory=dict)
    workspaces: dict[int, dict[str, Any]] = field(default_factory=dict)
    outputs: dict[str, tuple[float, float]] = field(default_factory=dict)
    columns: dict[tuple[int, frozenset[int]], Column] = field(default_factory=dict)
    win_meta: dict[int, Column] = field(default_factory=dict)
    seen: set[int] = field(default_factory=set)
    sent_targets: dict[int, float] = field(default_factory=dict)
    outbox: list[tuple[int, dict[str, Any], int]] = field(default_factory=list)
    logs: list[str] = field(default_factory=list)
    active_ws: int | None = None
    overview_open: bool = False
    ready: bool = False
    bootstrapped: bool = False
    outputs_dirty: bool = True
    snap_ws: bool = False
    snap_win: bool = False
    token: int = 0
    epoch: dict[int, int] = field(default_factory=dict)
    _fs_keys: set[tuple[int, frozenset[int]]] = field(default_factory=set)
    _unfloated: set[int] = field(default_factory=set)
    _floated: set[int] = field(default_factory=set)
    unfloat_viewport_ws: int | None = None
    float_viewport_ws: int | None = None

    def mode(self, ws: int | None = None) -> str:
        """Режим стола: override, персистентный или дефолт по номеру."""
        ws = self.active_ws if ws is None else ws
        if ws is None:
            return MODE_NIRI
        return self.modes.get(ws) or default_mode(self.workspaces.get(ws))

    def active_mode(self) -> str:
        """Режим активного стола."""
        return self.mode()

    def mark_outputs_dirty(self) -> None:
        """Пометить Outputs устаревшими и сбросить ready."""
        self.outputs_dirty = True
        self.ready = False

    def set_outputs(self, outputs: dict[str, tuple[float, float]], now: float) -> None:
        """Принять Outputs, обновить доли и пересобрать колонки."""
        bootstrap = not self.bootstrapped and self.snap_ws and self.snap_win
        self.outputs = outputs
        if not self.bootstrapped and not bootstrap:
            # Outputs пришли между WorkspacesChanged и WindowsChanged: ждём
            # оба снапшота, затем запросим Outputs заново (иначе readiness встане).
            self.outputs_dirty = True
            return
        self.outputs_dirty = False
        self.refresh_observed()
        grouped = self._group()
        fs_keys = {key for key, ids in grouped.items() if self._fullscreen(key[0], ids)}
        self._fs_keys = fs_keys
        if bootstrap:
            self.bootstrapped = True
            self.ready = True
            for col in self.columns.values():
                col.state = "normal"
                col.managed = col.observed if col.observed is not None else 0.0
                col.pending = None
            self.outbox.clear()
            self.sent_targets.clear()
            self.logs.append("snapshot adopted; outputs fresh")
            self._unfloated.clear()
            self._floated.clear()
            self.unfloat_viewport_ws = None
            self.float_viewport_ws = None
            self.reconcile(now)
            return
        if self.workspaces and self.active_ws not in self.workspaces:
            self.active_ws = next(
                (w["id"] for w in self.workspaces.values() if w["is_focused"]),
                None,
            )
        self.ready = bool(self.bootstrapped and self.workspaces is not None)
        present = {wid for ids in grouped.values() for wid in ids}
        unfloated = self._unfloated & present
        self._unfloated.clear()
        parked = {wid: self.win_meta[wid] for wid in unfloated if wid in self.win_meta}
        self._finish_unfloat(unfloated, parked, self.columns, fs_keys, now)
        self.reconcile(now)
        if self._floated:
            floated = self._floated & set(self.windows)
            self._floated.clear()
            self._mark_float_viewport(floated, self.columns, fs_keys)

    def assign_modes(self) -> bool:
        """Явные override по стабильному ключу; иначе дефолт по номеру стола.

        Возвращает True, если набор персистентных ключей изменился (нужна запись).
        """
        self.modes = {ws: m for ws, m in self.modes.items() if ws in self.workspaces}
        for wid, ws in self.workspaces.items():
            key = stable_key(ws)
            if key is not None and key in self.persisted_modes:
                self.modes[wid] = self.persisted_modes[key]
            elif wid not in self.modes:
                self.modes[wid] = default_mode(ws)
        if not (self.snap_ws and self.snap_win):
            return False
        live = {stable_key(ws) for ws in self.workspaces.values()}
        live.discard(None)
        trimmed = {k: m for k, m in self.persisted_modes.items() if k in live}
        changed = trimmed != self.persisted_modes
        self.persisted_modes = trimmed
        return changed

    def persistent_modes(self) -> dict[str, str]:
        """Копия персистентных режимов (ключ -> режим)."""
        return dict(self.persisted_modes)

    def _dim(self, ws: int, idx: int) -> float | None:
        """Размер стола по индексу 0/1 из его output или None."""
        ws_data = self.workspaces.get(ws)
        if ws_data is None:
            return None
        output = ws_data.get("output")
        if not isinstance(output, str):
            return None
        out = self.outputs.get(output)
        return float(out[idx]) if out is not None else None

    def _observed(self, ws: int, ids: list[int]) -> float | None:
        """Наблюдаемая доля ширины колонки по первому окну."""
        width = self._dim(ws, 0)
        if width is None or width <= 0:
            return None
        for wid in ids:
            tile = as_list((self.windows.get(wid) or {}).get("_tile"))
            if len(tile) >= 2:
                return as_float(tile[0])
        return None

    def _group(self) -> dict[tuple[int, frozenset[int]], list[int]]:
        """Сгруппировать окна по (стол, колонка) в отсортированные id."""
        groups: dict[tuple[int, int], list[int]] = defaultdict(list)
        for wid, win in self.windows.items():
            if win.get("is_floating") or win["workspace_id"] not in self.workspaces:
                continue
            pos = as_list(win["layout"].get("pos_in_scrolling_layout"))
            col = as_int(pos[0]) if len(pos) >= 2 else None
            if col is None:
                continue
            groups[(win["workspace_id"], col)].append(wid)
        return {(ws, frozenset(ids)): sorted(ids) for (ws, _), ids in groups.items()}

    def _fullscreen(self, ws: int, ids: list[int]) -> bool:
        """Проверить, есть ли в колонке окно во весь экран по высоте."""
        height = self._dim(ws, 1)
        if height is None:
            return False
        for wid in ids:
            tile = as_list((self.windows.get(wid) or {}).get("_tile"))
            if (
                len(tile) >= 2
                and (tile_height := as_float(tile[1])) is not None
                and tile_height >= height - 1
            ):
                return True
        return False

    def _recalc_tiles(self) -> None:
        """Пересчитать _tile окон как доли ширины стола."""
        for win in self.windows.values():
            width = self._dim(win["workspace_id"], 0)
            tile = as_list(win["layout"].get("tile_size"))
            if width is None or width <= 0 or len(tile) < 2:
                win["_tile"] = []
                continue
            win["_tile"] = [tile[0] / width, tile[1]]

    def refresh_observed(self) -> None:
        """Обновить наблюдаемую долю каждой колонки."""
        self._recalc_tiles()
        for key, col in self.columns.items():
            col.observed = self._observed(key[0], sorted(key[1]))

    def feed(self, events: list[Any], now: float) -> int:
        """Применить батч; вернуть число отклонённых событий."""
        bad = 0
        old = self.columns
        was_floating: set[int] = set()
        became_floating: set[int] = set()
        for ev in events:
            if not isinstance(ev, dict) or len(ev) != 1:
                bad += 1
                continue
            name, payload = next(iter(ev.items()))
            body = as_dict(payload)
            if name == "WorkspacesChanged":
                raw = body.get("workspaces")
                if not isinstance(raw, list):
                    bad += 1
                    continue
                parsed = [p for p in (parse_workspace(w) for w in raw) if p]
                if len(parsed) != len(raw):
                    bad += 1
                    continue
                self.workspaces = {w["id"]: w for w in parsed}
                self.snap_ws = True
                self.mark_outputs_dirty()
                self.assign_modes()
                focused = [w for w in parsed if w["is_focused"]]
                self.active_ws = focused[0]["id"] if focused else None
            elif name == "WindowsChanged":
                raw = body.get("windows")
                if not isinstance(raw, list):
                    bad += 1
                    continue
                parsed = [p for p in (parse_window(w) for w in raw) if p]
                if len(parsed) != len(raw):
                    bad += 1
                    continue
                was_floating.update(
                    wid for wid, win in self.windows.items() if win.get("is_floating")
                )
                became_floating.update(
                    wid for wid, win in self.windows.items() if not win.get("is_floating")
                )
                self.windows = {w["id"]: w for w in parsed}
                self.snap_win = True
                self.win_meta = {
                    wid: meta for wid, meta in self.win_meta.items() if wid in self.windows
                }
            elif name == "WindowOpenedOrChanged":
                parsed = parse_window(body.get("window"))
                if parsed is None:
                    bad += 1
                    continue
                prev = self.windows.get(parsed["id"])
                if prev is not None and prev.get("is_floating") and not parsed["is_floating"]:
                    was_floating.add(parsed["id"])
                elif prev is not None and not prev.get("is_floating") and parsed["is_floating"]:
                    became_floating.add(parsed["id"])
                self.windows[parsed["id"]] = parsed
                if parsed["is_focused"]:
                    self._only_focus(parsed["id"])
            elif name == "WindowClosed":
                wid = as_int(body.get("id"))
                if wid is None or wid <= 0:
                    bad += 1
                    continue
                self.windows.pop(wid, None)
                self.win_meta.pop(wid, None)
            elif name == "WindowLayoutsChanged":
                changes = parse_changes(body.get("changes"))
                if changes is None:
                    bad += 1
                    continue
                for wid, layout in changes:
                    if wid in self.windows:
                        self.windows[wid]["layout"] = layout
            elif name == "WindowFocusChanged":
                fid = body.get("id")
                self._only_focus(as_int(fid) if fid is not None else None)
            elif name == "WorkspaceActivated":
                wid = as_int(body.get("id"))
                if wid is None or wid <= 0:
                    bad += 1
                    continue
                focused = body.get("focused") is True
                for ws_id, ws in self.workspaces.items():
                    ws["is_active"] = ws_id == wid
                    ws["is_focused"] = (ws_id == wid) and focused
                if focused:
                    self.active_ws = wid
                elif not any(w["is_focused"] for w in self.workspaces.values()):
                    self.active_ws = None
            elif name == "WorkspaceActiveWindowChanged":
                wid = as_int(body.get("workspace_id"))
                if wid is None or wid <= 0 or wid not in self.workspaces:
                    bad += 1
                    continue
                self.workspaces[wid]["active_window_id"] = as_int(body.get("active_window_id"))
            elif name == "OverviewOpenedOrClosed":
                opened = parse_overview(body)
                if opened is None:
                    bad += 1
                    continue
                self.overview_open = opened
            elif name == "ConfigLoaded":
                self.mark_outputs_dirty()
            elif name in (
                "KeyboardLayoutsChanged",
                "KeyboardLayoutSwitched",
                "ScreenshotCaptured",
                "CastsChanged",
                "CastStartedOrChanged",
                "CastStopped",
                "WindowFocusTimestampChanged",
                "WindowUrgencyChanged",
                "WorkspaceUrgencyChanged",
                "TouchpadToggled",
            ):
                continue
            else:
                bad += 1
        newly_unfloated = {
            wid for wid in was_floating if not (self.windows.get(wid) or {}).get("is_floating")
        }
        self._unfloated.update(newly_unfloated)
        if self.bootstrapped:
            self._floated.update(
                wid for wid in became_floating if (self.windows.get(wid) or {}).get("is_floating")
            )
        if self.snap_ws and self.snap_win and self.assign_modes():
            self.logs.append("modes pruned")
        self._rebuild(old, now)
        return bad

    def _only_focus(self, wid: int | None) -> None:
        """Пометить фокусным только wid; при None снять фокус со всех."""
        for other, win in self.windows.items():
            win["is_focused"] = wid is not None and other == wid

    def _rebuild(self, old: dict[tuple[int, frozenset[int]], Column], now: float) -> None:
        """Пересобрать колонки из old с учётом фокуса и времени now."""
        grouped = self._group()
        if self.outputs_dirty:
            # Пока нет свежих Outputs: проект колонок без детекции manual,
            # но сохраняем мета ушедших в floating окон для восстановления.
            present = {wid for ids in grouped.values() for wid in ids}
            for key, col in old.items():
                for wid in key[1]:
                    if wid in self.windows and wid not in present:
                        parked = self._park(col)
                        existing = self.win_meta.get(wid)
                        if col.observed is None and existing is not None:
                            parked = existing
                        self.win_meta[wid] = parked
            self.columns = {key: old[key] for key in grouped if key in old}
            for key, ids in grouped.items():
                if key not in self.columns:
                    meta = next((self.win_meta[wid] for wid in ids if wid in self.win_meta), None)
                    state = "normal" if meta is None or meta.state == "auto_full" else meta.state
                    self.columns[key] = Column(state, None, meta.managed if meta else 0.0)
            self._fs_keys &= set(self.columns)
            return
        self._recalc_tiles()
        fs_keys = {key for key, ids in grouped.items() if self._fullscreen(key[0], ids)}
        present = {wid for ids in grouped.values() for wid in ids}
        unfloated = self._unfloated & present
        self._unfloated.clear()
        floated = self._floated & set(self.windows)
        self._floated.clear()
        # Сохранить parked до очистки win_meta для возвращающихся из floating.
        parked_unfloated = dict(self.win_meta)
        for key, col in old.items():
            for wid in key[1]:
                if wid in self.windows and wid not in present:
                    existing = self.win_meta.get(wid)
                    if col.observed is None and existing is not None:
                        self.win_meta[wid] = existing
                    else:
                        self.win_meta[wid] = self._park(col)
        fresh: dict[tuple[int, frozenset[int]], Column] = {}
        for key, ids in grouped.items():
            ws = key[0]
            ratio = self._observed(ws, ids)
            prev = old.get(key)
            if prev is None:
                candidates = [self.win_meta[wid] for wid in ids if wid in self.win_meta]
                candidates.extend(c for k, c in old.items() if k[0] == ws and k[1] & key[1])
                prev = self._merge(candidates, ratio) if candidates else None
            for wid in ids:
                self.win_meta.pop(wid, None)
            if prev is not None:
                if key in fs_keys and prev.observed is not None:
                    fresh[key] = prev
                elif key in self._fs_keys:
                    fresh[key] = self._exit_fullscreen(prev, ratio)
                else:
                    fresh[key] = self._detect(prev, ratio, ids)
                    if ratio is not None:
                        fresh[key].observed = ratio
                continue
            # В max новые окна — обычные управляемые колонки (даже если уже
            # полные); exempt — только запасной случай для niri.
            if (
                self.mode(ws) == MODE_NIRI
                and is_full(ratio)
                and all(wid not in self.seen and wid not in unfloated for wid in ids)
            ):
                fresh[key] = Column("exempt_full", ratio, ratio or 0.0)
            else:
                fresh[key] = Column("normal", ratio, ratio or 0.0)
        self.seen.update(present)
        self._fs_keys = fs_keys
        self.columns = fresh
        if self.snap_ws and self.snap_win and not self.bootstrapped:
            self.ready = False  # ждём свежие Outputs (set_outputs)
            return
        if not (self.ready and not self.outputs_dirty):
            return
        self._mark_float_viewport(floated, fresh, fs_keys)
        # _finish_unfloat всегда вызывает reconcile — даже без вернувшихся из
        # floating окон (иначе обычные open/close/switch не запускают правила).
        self._finish_unfloat(unfloated, parked_unfloated, fresh, fs_keys, now)
        immediate: dict[int, set[int]] = defaultdict(set)
        for wid in unfloated:
            ws = (self.windows.get(wid) or {}).get("workspace_id")
            if ws is not None:
                immediate[ws].add(wid)
        for ws, ids in immediate.items():
            usable = [
                k
                for k in fresh
                if k[0] == ws and fresh[k].state != "exempt_full" and k not in fs_keys
            ]
            if not (self.mode(ws) == MODE_NIRI and len(usable) < 2):
                for wid in ids:
                    self.win_meta.pop(wid, None)

    def _mark_float_viewport(
        self,
        floated: set[int],
        columns: dict[tuple[int, frozenset[int]], Column],
        fs_keys: set[tuple[int, frozenset[int]]],
    ) -> None:
        """Отметить активный стол для нudge, если после ухода в floating осталось ≥2 колонок."""
        if not floated or self.overview_open:
            return
        for wid in floated:
            win = self.windows.get(wid)
            if win is None or not win.get("is_floating"):
                continue
            ws = win["workspace_id"]
            if ws != self.active_ws or self.mode(ws) != MODE_NIRI:
                continue
            usable = [
                k
                for k in columns
                if k[0] == ws and columns[k].state != "exempt_full" and k not in fs_keys
            ]
            if len(usable) >= 2:
                self.float_viewport_ws = ws

    def _finish_unfloat(
        self,
        unfloated: set[int],
        parked: dict[int, Column],
        columns: dict[tuple[int, frozenset[int]], Column],
        fs_keys: set[tuple[int, frozenset[int]]],
        now: float,
    ) -> None:
        """Скорректировать вернувшееся окно, reconcile и пометить нudge viewport."""
        before = len(self.outbox)
        affected = self._correct_unfloated(unfloated, parked, columns, fs_keys, now)
        self.reconcile(now)
        for ws in affected:
            if any(item[2] == ws for item in self.outbox[before:]):
                self.unfloat_viewport_ws = ws

    def _correct_unfloated(
        self,
        unfloated: set[int],
        parked: dict[int, Column],
        fresh: dict[tuple[int, frozenset[int]], Column],
        fs_keys: set[tuple[int, frozenset[int]]],
        now: float,
    ) -> set[int]:
        """Скорректировать ширину колонки, вернувшейся из floating."""
        if not unfloated:
            return set()
        affected: set[int] = set()
        by_ws: dict[int, list[tuple[int, frozenset[int]]]] = defaultdict(list)
        for key in fresh:
            by_ws[key[0]].append(key)
        for ws, keys in by_ws.items():
            mode = self.mode(ws)
            usable = [k for k in keys if fresh[k].state != "exempt_full" and k not in fs_keys]
            if mode == MODE_MAX:
                # В max возврат из каскада восстанавливает FULL, а не parked manual;
                # nudge viewport нужен только в niri, поэтому affected не трогаем.
                for key in usable:
                    if key[1] & unfloated:
                        self._aim(key, fresh[key], FULL, "normal", now)
                continue
            if mode != MODE_NIRI:
                continue
            if len(usable) < 2:
                continue
            for key in usable:
                if not (key[1] & unfloated):
                    # Колонка с сохранённой parked manual из отложенного unfloat.
                    meta = next(
                        (
                            parked[wid]
                            for wid in sorted(key[1])
                            if wid in parked and parked[wid].state == "manual"
                        ),
                        None,
                    )
                    if meta is None or meta.state != "manual" or meta.managed <= 0:
                        continue
                    col = fresh[key]
                    if col.state != "manual" or not near(col.observed, meta.managed):
                        affected.add(ws)
                        self._aim(key, col, meta.managed, "manual", now)
                    continue
                affected.add(ws)
                col = fresh[key]
                old = next((parked[wid] for wid in sorted(key[1]) if wid in parked), None)
                if old is not None and old.state == "manual" and old.managed > 0:
                    if col.state != "manual" or not near(col.observed, old.managed):
                        self._aim(key, col, old.managed, "manual", now)
                    continue
                if col.state in ("normal", "auto_full"):
                    self._aim(key, col, HALF, "normal", now)
        return affected

    def actions_clear(self) -> None:
        """Очистить outbox и sent_targets."""
        self.outbox.clear()
        self.sent_targets.clear()

    def _park(self, col: Column) -> Column:
        """Сохранить состояние колонки для окна, ушедшего из раскладки."""
        state = "normal" if col.state == "auto_full" else col.state
        # Pending/ручная доля приоритетнее observed: действие могло не успеть
        # отразиться в tile_size до ухода окна в floating.
        managed = (
            col.pending[1]
            if col.pending is not None
            else (col.managed if state == "manual" else (col.observed or 0.0))
        )
        return Column(state, col.observed, managed)

    def _merge(self, cols: list[Column], ratio: float | None) -> Column | None:
        """Объединить колонки по приоритету состояния в одну."""
        if not cols:
            return None
        state = max((c.state for c in cols), key=lambda s: PRIORITY.get(s, 0))
        return Column(
            "normal" if state == "auto_full" else state,
            ratio,
            ratio or 0.0,
            epoch=max(c.epoch for c in cols),
        )

    def _confirm(self, col: Column) -> None:
        """Подтвердить pending: убрать токен из sent_targets."""
        if col.pending is not None:
            self.sent_targets.pop(col.pending[0], None)
            col.pending = None

    def _detect(self, col: Column, ratio: float | None, ids: list[int]) -> Column:
        """Определить manual по доле, подтвердив или сняв pending."""
        if ratio is None:
            return col
        if col.pending is not None:
            target, tolerated = col.pending[1], col.pending[2]
            if near(ratio, target):
                self._confirm(col)
                col.managed = target
                return col
            if any(near(ratio, value) for value in tolerated):
                return col
        if near(ratio, col.managed):
            return col
        col.state = "manual"
        col.managed = ratio
        self._confirm(col)
        self.logs.append(f"manual ids={sorted(ids)} ratio={ratio:.3f}")
        return col

    def expire_pending(self, now: float) -> bool:
        """Закрыть просроченные pending в manual; вернуть флаг изменений."""
        changed = False
        for col in self.columns.values():
            if col.pending is None or now < col.pending[3]:
                continue
            self._confirm(col)
            col.state = "manual"
            col.managed = col.observed if col.observed is not None else col.managed
            self.logs.append(f"pending timeout ids -> manual ratio={col.observed}")
            changed = True
        return changed

    def _exit_fullscreen(self, prev: Column, ratio: float | None) -> Column:
        """Принять долю после выхода из fullscreen, сохранив manual/exempt."""
        if prev.pending is not None:
            self.sent_targets.pop(prev.pending[0], None)
        managed = (
            prev.managed
            if prev.state in ("manual", "exempt_full")
            else (ratio if ratio is not None else prev.managed)
        )
        return Column(prev.state, ratio, managed, epoch=prev.epoch)

    def fail_action(self, token: int) -> bool:
        """Отметить manual при ошибке действия с токеном token."""
        for col in self.columns.values():
            if col.pending is None or col.pending[0] != token:
                continue
            self._confirm(col)
            col.state = "manual"
            col.managed = col.observed if col.observed is not None else col.managed
            self.logs.append(f"action error token={token} -> manual")
            return True
        return False

    def recover_ws(self, ws: int, tokens: set[int] | frozenset[int] | None = None) -> None:
        """Сбросить прерванные pending стола; manual и exempt_full сохранить."""
        affected = set(tokens or ())
        for token, _, item_ws in list(self.outbox):
            if item_ws == ws:
                affected.add(token)
        self.outbox = [item for item in self.outbox if item[2] != ws]
        for token in affected:
            self.sent_targets.pop(token, None)
        for key, col in list(self.columns.items()):
            if key[0] != ws or col.state in ("manual", "exempt_full"):
                continue
            if col.pending is None or col.pending[0] not in affected:
                continue
            self._confirm(col)
            col.state = "normal"
            col.managed = col.observed if col.observed is not None else col.managed
        self.logs.append(f"recovered ws={ws}")

    def supersede(
        self,
        ws: int,
        inflight: set[int] | None = None,
    ) -> frozenset[float]:
        """Снять actions/pending стола; вернуть старые цели в tolerated."""
        ratios: set[float] = set()
        for item in list(self.outbox):
            if item[2] != ws:
                continue
            change = item[1]["Action"]["SetWindowWidth"]["change"]
            ratios.add(float(change["SetProportion"]) / 100.0)
            self.sent_targets.pop(item[0], None)
        self.outbox = [item for item in self.outbox if item[2] != ws]
        for token in inflight or set():
            if token in self.sent_targets:
                ratios.add(self.sent_targets.pop(token))
        for key, col in list(self.columns.items()):
            if key[0] != ws:
                continue
            if col.pending is not None:
                ratios.add(col.pending[1])
                ratios.update(col.pending[2])
                self._confirm(col)
            col.epoch = self.epoch.get(ws, 0) + 1
        return frozenset(ratios)

    def _rep_id(self, key: tuple[int, frozenset[int]]) -> int:
        """Представитель колонки: фокусное окно или минимальный id."""
        for wid in key[1]:
            win = self.windows.get(wid)
            if win is not None and win.get("is_focused"):
                return wid
        return min(key[1])

    def _aim(
        self,
        key: tuple[int, frozenset[int]],
        col: Column,
        target: float,
        state: str,
        now: float,
        tolerated: frozenset[float] | None = None,
    ) -> None:
        """Нацелить колонку на target: outbox, sent_targets и pending."""
        col.state = state
        if near(col.observed, target):
            self._confirm(col)
            col.managed = target
            return
        old = col.managed
        self.token += 1
        token = self.token
        action = set_width_action(self._rep_id(key), target * 100.0)
        self.outbox.append((token, action, key[0]))
        self.sent_targets[token] = target
        values = {old}
        if col.pending is not None:
            values.add(col.pending[1])
            values.update(col.pending[2])
        if tolerated:
            values.update(tolerated)
        self._confirm(col)
        col.pending = (token, target, frozenset(values), now + PENDING)
        col.managed = target
        self.logs.append(f"set {target} ids={sorted(key[1])}")

    def reconcile(self, now: float) -> None:
        """Привести колонки к режиму стола (полная/половинная доля)."""
        if not self.ready or self.outputs_dirty:
            return
        by_ws: dict[int, list[tuple[int, frozenset[int]]]] = defaultdict(list)
        for key in self.columns:
            by_ws[key[0]].append(key)
        for ws, keys in by_ws.items():
            mode = self.mode(ws)
            usable = [
                k for k in keys if self.columns[k].state != "exempt_full" and k not in self._fs_keys
            ]
            if mode == MODE_MAX:
                for key in usable:
                    col = self.columns[key]
                    if col.pending is not None and near(col.pending[1], FULL):
                        continue
                    if col.state == "normal" and not is_full(col.observed):
                        self._aim(key, col, FULL, "normal", now)
                continue
            if len(keys) == 1 and usable:
                key = usable[0]
                col = self.columns[key]
                if col.state == "normal":
                    self._aim(key, col, FULL, "auto_full", now)
            elif len(usable) >= 2:
                for key in usable:
                    col = self.columns[key]
                    if col.state == "auto_full" or (
                        col.state == "normal" and is_full(col.managed) and is_full(col.observed)
                    ):
                        self._aim(key, col, HALF, "normal", now)

    def toggle_error(self) -> str | None:
        """Проверка перед снятием очередных действий (не мутирует состояние)."""
        if not self.ready or self.outputs_dirty or self.active_ws is None:
            return "watcher not ready"
        if self.active_ws not in self.workspaces:
            return f"workspace {self.active_ws} not present"
        return None

    def toggle(
        self,
        now: float,
        inflight: set[int] | None = None,
        queued: set[int] | None = None,
    ) -> tuple[dict[str, Any], str | None]:
        """Переключить режим активного стола; вернуть (результат, ошибка)."""
        error = self.toggle_error()
        if error:
            return {}, error
        ws = self.active_ws
        assert ws is not None
        new_mode = MODE_NIRI if self.mode(ws) == MODE_MAX else MODE_MAX
        tokens = self.supersede(ws, (inflight or set()) | (queued or set()))
        self.epoch[ws] = self.epoch.get(ws, 0) + 1
        self.modes[ws] = new_mode
        key = stable_key(self.workspaces.get(ws))
        if key:
            self.persisted_modes[key] = new_mode
        for col_key, col in list(self.columns.items()):
            if col_key[0] != ws or col.state == "exempt_full":
                continue
            col.state = "normal"
            col.managed = col.observed if col.observed is not None else 0.0
            col.epoch = self.epoch[ws]
        keys = [k for k in self.columns if k[0] == ws]
        usable = [k for k in keys if self.columns[k].state != "exempt_full"]
        if new_mode == MODE_MAX:
            for col_key in usable:
                self._aim(col_key, self.columns[col_key], FULL, "normal", now, tokens)
        elif len(keys) == 1 and usable:
            col_key = usable[0]
            self._aim(col_key, self.columns[col_key], FULL, "auto_full", now, tokens)
        elif len(usable) >= 2:
            for col_key in usable:
                self._aim(col_key, self.columns[col_key], HALF, "normal", now, tokens)
        return {"mode": new_mode, "ws": ws}, None

    def viewport_fix_needed(self, ws: int) -> bool:
        """Нужен ли нudge колонок: в niri ≥2 колонок, фокус не в первой или floating."""
        if self.overview_open or self.mode(ws) != MODE_NIRI:
            return False
        usable = [
            key
            for key, col in self.columns.items()
            if key[0] == ws and col.state != "exempt_full" and key not in self._fs_keys
        ]
        if len(usable) < 2:
            return False
        focused = [
            win
            for win in self.windows.values()
            if win.get("workspace_id") == ws and win.get("is_focused")
        ]
        if len(focused) != 1:
            return False
        focus = focused[0]
        if focus.get("is_floating"):
            # При фокусе на floating Niri не возвращает viewport к левым колонкам.
            return True
        focus_id = focus["id"]
        if not any(focus_id in key[1] for key in usable):
            return False
        pos = as_list(as_dict(focus.get("layout")).get("pos_in_scrolling_layout"))
        if len(pos) < 2:
            return False
        focus_col = as_int(pos[0])
        if focus_col is None:
            return False
        # Niri после перезагрузки конфига оставляет в viewport только активную
        # колонку; если слева есть колонка, нужен нudge влево-вправо.
        for key in usable:
            for wid in key[1]:
                win = self.windows.get(wid)
                if win is None:
                    continue
                other = as_list(as_dict(win.get("layout")).get("pos_in_scrolling_layout"))
                if (
                    len(other) >= 2
                    and (other_col := as_int(other[0])) is not None
                    and other_col < focus_col
                ):
                    return True
        return False

    def deadline(self) -> float | None:
        """Ближайший срок pending; иначе None."""
        times = [col.pending[3] for col in self.columns.values() if col.pending]
        return min(times) if times else None

    def dump(self) -> dict[str, Any]:
        """Снимок модели для state.json."""
        columns = []
        for key, col in self.columns.items():
            ids = sorted(key[1])
            columns.append({"ws": key[0], "ids": ids, **col.dump()})
        columns.sort(key=lambda c: (c["ws"], c["ids"]))
        return {
            "version": 2,
            "ready": bool(self.ready and not self.outputs_dirty),
            "pid": None,
            "active_ws": self.active_ws,
            "overview_open": self.overview_open,
            "active_mode": self.active_mode(),
            "modes": {str(ws): m for ws, m in sorted(self.modes.items())},
            "columns": columns,
        }
