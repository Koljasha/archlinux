#!/usr/bin/env -S python3 -B
"""Панель задач Waybar: 10 слотов в одном потребительском модуле.

Слои: константы/модели, чистая логика, SwayBackend/HyprlandBackend/NiriBackend,
Store, CLI watch/render/click. Только стандартная библиотека. Выбор бэкенда —
TASKBAR_BACKEND, затем WM_NAME (из autostart.sh), затем env (NIRI_SOCKET /
HYPRLAND_INSTANCE_SIGNATURE / SWAYSOCK) — защита от устаревших socket-переменных
прошлых сеансов.
Niri: снимки через NIRI_SOCKET (фолбэк — `niri msg --json`) и поток NiriStream;
Sway/Hyprland: снимки прямо по SWAYSOCK/i3-ipc и `.socket.sock` socket1
(фолбэки — `swaymsg`/`hyprctl -j`), события — прямой SUBSCRIBE-поток
SWAYSOCK (Sway) или `.socket2.sock` (Hyprland); клики/фокус — команды WM.
Сигналы taskbar по слотам:
SIGRTMIN+23..+30 для слотов 0..7 и +9/+11 для слотов 8/9 (только изменённые);
SIGRTMIN+8 (updates), +10 (layout) и +12 (zoom) шлют другие вотчеры.
"""

import fcntl
import json
import os
import re
import select
import signal
import socket
import subprocess
import sys
import time
import unicodedata
from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from hypr_ipc import socket1_json
from niri_ipc import NiriClient, NiriStream, open_niri_stream
from sway_ipc import GET_TREE, GET_WORKSPACES, SwayClient, SwayEventStream, open_sway_stream

SLOT_COUNT, OVERFLOW_SLOT, PLAIN_SLOTS, TITLE_LIMIT = 10, 9, 9, 20
SCRATCH_WS, GLYPH_FALLBACK = "__i3_scratch", "\uf2d2"
DEBOUNCE_SECONDS = 0.01
# Слоты 0..7 -> WAYBAR offset 23..30, слот 8 -> 9, слот 9 -> 11: только
# изменённые слоты. +8 (updates), +10 (layout), +12 (zoom) — не наши сигналы.
TASKBAR_SLOT_SIGNALS = tuple(range(23, 31)) + (9, 11)
SUBSCRIBE_EVENTS = ["window", "workspace", "output"]
# socket2: только значимые для панели события; layer/keyboard/screencast и шум игнорируем.
HYPR_EVENTS = frozenset(
    """
    workspace workspacev2 focusedmon focusedmonv2 activewindow activewindowv2 fullscreen
    openwindow closewindow kill movewindow movewindowv2 createworkspace createworkspacev2
    destroyworkspace destroyworkspacev2 moveworkspace moveworkspacev2 renameworkspace
    activespecial activespecialv2 changefloatingmode windowtitle windowtitlev2
    togglegroup moveintogroup moveoutofgroup urgent minimized pin
    monitoradded monitoraddedv2 monitorremoved monitorremovedv2
    """.split()  # noqa: SIM905 — компактный список имен событий
)
EMPTY_PAYLOAD: dict[str, Any] = {"text": "", "class": ["empty"]}
PANGO_ESCAPE = str.maketrans({"&": "&amp;", "<": "&lt;", ">": "&gt;"})
Events = socket.socket | NiriStream | SwayEventStream  # поток событий бэкендов

# Глифы сверены с сеткой /usr/share/fonts/awesome-terminal-fonts/fontawesome-regular.ttf.
_GLYPH_SPEC = (
    "firefox:269 chrome:268 chromium:268 brave:268 "
    "terminal:120 konsole:120 alacritty:120 kitty:120 wezterm:120 xterm:120 urxvt:120 foot:120 "
    "nautilus:07b thunar:07b pcmanfm:07b dolphin:07b nemo:07b "
    "obsidian:02d vlc:03d mpv:03d telegram:2c6 virtualbox:1b2 boxes:1b2 remmina:108 "
    "calculator:1ec calc:1ec screenshot:030 flameshot:030 scrot:030"
)
GLYPH_RULES = tuple(
    (n, chr(0xF000 + int(c, 16))) for n, c in (part.split(":") for part in _GLYPH_SPEC.split())
)

# --- Модели ------------------------------------------------------------------


@dataclass(frozen=True)
class Window:
    """Окно дерева sway: идентификатор, заголовок, опознаватели."""

    con_id: int
    title: str
    app_id: str = ""
    window_class: str = ""
    instance: str = ""


@dataclass(frozen=True)
class Slot:
    """Слот панели: вид, текст, цель клика, CSS-классы."""

    index: int
    text: str
    con_id: int | None
    classes: list[str]


class Mru:
    """История фокуса по рабочим столам, свежие окна впереди."""

    def __init__(self) -> None:
        """Создать пустую историю фокуса по рабочим столам."""
        self._order: dict[str, list[int]] = {}

    def get(self, workspace: str) -> list[int]:
        """Порядок окон рабочего стола."""
        return list(self._order.get(workspace, []))

    def init(self, workspace: str, focused: int | None, ids: Iterable[int]) -> None:
        """Начальная история: фокус, затем остальные в порядке дерева."""
        self._order[workspace] = ([focused] if focused is not None else []) + [
            i for i in ids if i != focused
        ]

    def update(self, workspace: str, con_id: int | None) -> None:
        """Поднять окно на вершину после события фокуса."""
        if con_id is not None:
            self._order[workspace] = [con_id] + [i for i in self.get(workspace) if i != con_id]

    def prune(self, workspace: str, valid: set[int]) -> None:
        """Выбросить устаревшие идентификаторы."""
        self._order[workspace] = [i for i in self.get(workspace) if i in valid]


# --- Чистая логика -----------------------------------------------------------


def normalize_text(raw: str) -> str:
    """Убрать управляющие символы, свернуть пробелы, сохранить Unicode."""
    clean = "".join(" " if unicodedata.category(ch) == "Cc" else ch for ch in raw)
    return re.sub(r"\s+", " ", clean, flags=re.UNICODE).strip()


def format_title(raw: str) -> str:
    """Нормализовать, урезать до 20 символов + …, экранировать Pango."""
    text = normalize_text(raw)
    if len(text) > TITLE_LIMIT:
        text = text[:TITLE_LIMIT] + "…"
    return text.translate(PANGO_ESCAPE)


def extract_title(node: dict[str, Any]) -> str:
    """Источник: name -> window title -> app_id/class/instance -> «окно»."""
    props = node.get("window_properties") or {}
    for value in (
        node.get("name"),
        props.get("title"),
        node.get("app_id"),
        props.get("class"),
        props.get("instance"),
    ):
        if isinstance(value, str) and normalize_text(value):
            return value
    return "окно"


def is_helper_window(*parts: Any) -> bool:
    """Вспомогательное окно ueberzugpp_* (превью ranger): не слот панели."""
    return any(str(part or "").lower().startswith("ueberzugpp_") for part in parts)


def window_from_node(node: dict[str, Any]) -> Window | None:
    """Окно из узла дерева; узел без опознавателей не окно."""
    props = node.get("window_properties") or {}
    app_id, cls = node.get("app_id") or "", props.get("class") or ""
    instance, prop_title = props.get("instance") or "", props.get("title") or ""
    if not (app_id or cls or instance or prop_title):
        return None
    if is_helper_window(app_id, cls, instance, prop_title, node.get("name")):
        return None
    return Window(
        int(node.get("id") or 0), extract_title(node), str(app_id), str(cls), str(instance)
    )


def collect_windows(tree: dict[str, Any], workspace: str) -> list[Window]:
    """DFS по nodes и floating_nodes: скрытые вкладки видны, scratchpad — нет."""
    found: list[Window] = []

    def walk(node: dict[str, Any], current: str) -> None:
        """Рекурсивно собрать окна узла для стола (кроме scratchpad)."""
        if node.get("scratchpad_state") not in (None, "none"):
            return
        if node.get("type") == "workspace":
            current = str(node.get("name") or "")
            if current == SCRATCH_WS:
                return
        if node.get("type") == "con":
            window = window_from_node(node)
            if window is not None and current == workspace:
                found.append(window)
        for child in list(node.get("nodes") or []) + list(node.get("floating_nodes") or []):
            if isinstance(child, dict):
                walk(child, current)

    if isinstance(tree, dict):
        walk(tree, "")
    return found


def focus_info(tree: Any) -> tuple[str, int | None]:
    """Фокусный стол и окно из дерева (один обход)."""
    workspace = ""

    def walk(node: Any, current: str) -> tuple[str, int | None] | None:
        """Найти фокусные стол и окно за один обход дерева."""
        nonlocal workspace
        if not isinstance(node, dict):
            return None
        if node.get("type") == "workspace":
            current = str(node.get("name") or "")
            if node.get("focused"):
                workspace = current
        if node.get("focused") and node.get("type") == "con":
            return current, int(node.get("id") or 0) or None
        for child in list(node.get("nodes") or []) + list(node.get("floating_nodes") or []):
            found = walk(child, current)
            if found is not None:
                return found
        return None

    found = walk(tree, "") if isinstance(tree, dict) else None
    return (found[0] if found else workspace), (found[1] if found else None)


def find_focused_workspace(workspaces: Any, tree: Any) -> str:
    """Активный стол из get_workspaces, иначе из фокусного листа дерева."""
    for ws in workspaces if isinstance(workspaces, list) else []:
        if isinstance(ws, dict) and ws.get("focused"):
            return str(ws.get("name") or "")
    return focus_info(tree)[0]


def find_focused_id(tree: Any, workspace: str) -> int | None:
    """Идентификатор фокусного окна на заданном столе."""
    found_ws, con_id = focus_info(tree)
    return con_id if found_ws == workspace else None


def glyph_for(app_id: str, window_class: str, instance: str) -> str:
    """Глиф по приложению, иначе универсальный \uf2d2."""
    ident = " ".join(str(part or "").lower() for part in (app_id, window_class, instance))
    return next((g for n, g in GLYPH_RULES if n in ident), GLYPH_FALLBACK)


def previous_mru(order: Iterable[int], current: Any, live: set[int]) -> int | None:
    """Окно после текущего в MRU; при одном окне — no-op."""
    if len(live) <= 1:
        return None
    sequence = list(order)
    after = sequence[sequence.index(current) + 1 :] if current in sequence else []
    return next((cid for cid in [*after, *sequence] if cid != current and cid in live), None)


def build_slots(windows: list[Window], focused: int | None, order: list[int]) -> list[Slot]:
    """Разложить окна по 10 слотам, считая переполнение и активный класс."""
    ids = [w.con_id for w in windows]
    overflow = len(ids) > SLOT_COUNT
    visible = ids[:PLAIN_SLOTS] if overflow else ids
    hidden = ids[PLAIN_SLOTS:] if overflow else []
    slots: list[Slot] = []
    for index in range(SLOT_COUNT):
        if index < len(visible):
            cid, window = visible[index], windows[index]
            glyph = glyph_for(window.app_id, window.window_class, window.instance)
            text = glyph + " " + format_title(window.title)
            classes = ["active"] if cid == focused else ["inactive"]
            slots.append(Slot(index, text, cid, classes))
        elif overflow and index == OVERFLOW_SLOT:
            active = focused not in visible
            hidden_live = set(hidden)
            if active:
                target = previous_mru(order, focused, hidden_live | set(visible))
            else:
                target = next((c for c in order if c in hidden_live), hidden[0] if hidden else None)
            classes = ["overflow"] + (["active"] if active else [])
            slots.append(Slot(index, f"+{len(ids) - PLAIN_SLOTS}", target, classes))
        else:
            slots.append(Slot(index, "", None, ["empty"]))
    return slots


def state_payload(
    workspace: str, focused: int | None, windows: list[Window], slots: list[Slot], order: list[int]
) -> dict[str, Any]:
    """Снимок состояния для команды click."""

    def kind(s: Slot) -> str:
        """Классифицировать слот: empty / overflow / window."""
        return (
            "empty"
            if s.classes == ["empty"]
            else ("overflow" if "overflow" in s.classes else "window")
        )

    return {
        "workspace": workspace,
        "focused": focused,
        "windows": [w.con_id for w in windows],
        "mru": list(order),
        "slots": {
            str(s.index): {"kind": kind(s), "con_id": s.con_id, "active": "active" in s.classes}
            for s in slots
        },
    }


def click_target(index: int, state: dict[str, Any], live_ids: set[int]) -> int | None:
    """Цель клика: активный слот -> предыдущий MRU, пустой/устаревший -> no-op."""
    slots = state.get("slots")
    slot = slots.get(str(index)) if isinstance(slots, dict) else None
    if not isinstance(slot, dict) or slot.get("kind") == "empty":
        return None
    cid = slot.get("con_id")
    if not isinstance(cid, int) or cid not in live_ids:
        return None
    return (
        previous_mru(state.get("mru") or [], state.get("focused"), live_ids)
        if slot.get("active")
        else cid
    )


def valid_payload(data: Any) -> bool:
    """Проверить JSON-нагрузку слота перед выдачей Waybar."""
    return (
        isinstance(data, dict)
        and isinstance(data.get("text"), str)
        and isinstance(data.get("class"), list)
        and all(isinstance(c, str) for c in data["class"])
    )


# --- SwayBackend -------------------------------------------------------------


class SwayBackend:
    """Снимки и события через SWAYSOCK i3-ipc (фолбэк снимков — swaymsg argv).

    Интерфейс snapshot(), open_events()/read_events()/close_events(), focus()
    общий с HyprlandBackend; выбор — в select_backend(). События идут прямым
    SUBSCRIBE-потоком без дочернего swaymsg; клики остаются на swaymsg.
    """

    def __init__(self) -> None:
        """Инициализировать клиент прямых запросов к sway."""
        self._client = SwayClient()

    def call(self, *args: str) -> str | None:
        """Вызвать swaymsg; ошибка или ненулевой код -> None."""
        try:
            result = subprocess.run(
                ["swaymsg", *args], capture_output=True, text=True, timeout=5, check=False
            )
        except (OSError, subprocess.SubprocessError):
            return None
        return result.stdout if result.returncode == 0 else None

    def _json(self, fallback: Any, *args: str) -> Any:
        """JSON-ответ swaymsg или fallback."""
        output = self.call(*args)
        if output is None:
            return fallback
        try:
            return json.loads(output)
        except ValueError:
            return fallback

    def workspaces(self) -> Any:
        """Список столов: SWAYSOCK, при сбое — swaymsg get_workspaces."""
        raw = self._client.request(GET_WORKSPACES)
        if isinstance(raw, list):
            return raw
        return self._json([], "-t", "get_workspaces")

    def tree(self) -> dict[str, Any]:
        """Дерево окон: SWAYSOCK, при сбое — swaymsg get_tree."""
        raw = self._client.request(GET_TREE)
        parsed = raw if isinstance(raw, dict) else self._json({}, "-t", "get_tree")
        return parsed if isinstance(parsed, dict) else {}

    def snapshot(self) -> tuple[str, list[Window], int | None]:
        """Активный стол, окна на нём, фокусное окно."""
        tree = self.tree()
        workspace = find_focused_workspace(self.workspaces(), tree)
        return workspace, collect_windows(tree, workspace), find_focused_id(tree, workspace)

    def focus(self, con_id: int) -> None:
        """Фокус командой [con_id=ID] focus."""
        self.call(f"[con_id={con_id}]", "focus")

    def open_events(self) -> Events | None:
        """Подписка на window/workspace/output по SWAYSOCK ДО первого снимка.

        Возвращает прямой SwayEventStream (NiriBackend сужает до NiriStream).
        """
        return open_sway_stream(SUBSCRIBE_EVENTS)

    def read_events(
        self, proc: Events, should_stop: Callable[[], bool] = lambda: False
    ) -> Iterator[str]:
        """Один триггер на пачку кадров SUBSCRIBE; флаг/EOF — конец итератора."""
        if isinstance(proc, SwayEventStream):
            yield from proc.events(should_stop)

    def debounce(
        self,
        proc: Events,
        seconds: float,
        should_stop: Callable[[], bool] = lambda: False,
    ) -> None:
        """Слить пачку событий за seconds, не сбивая границы кадров."""
        if isinstance(proc, SwayEventStream):
            proc.debounce(seconds, should_stop)

    def close_events(self, proc: Events | None) -> None:
        """Закрыть поток событий и клиент прямых запросов."""
        if isinstance(proc, SwayEventStream):
            proc.close()
        self._client.close()


# --- HyprlandBackend ----------------------------------------------------------


class HyprlandBackend:
    """Hyprland: снимки из socket1 (.socket.sock), фолбэк — `hyprctl -j`;
    события — socket2, фокус — hyprctl; интерфейс тот же, что у SwayBackend.

    Поля сверены с исходниками Hyprland 0.57.2 (src/ipc/s1/Commands.cpp):
    clients[] — address ("0x..."), workspace.{id,name,type}, title/class/
    initialClass/initialTitle, hidden, grouped. `hidden` означает скрытое
    состояние окна (в т.ч. неактивную вкладку группы), поэтому по нему НЕ
    фильтруем: как в sway, видны все вкладки. special:* — аналог scratchpad,
    исключаем по workspace.type/name. Порядок слотов — по возрастанию адреса:
    стабилен и не зависит от фокуса (focusHistoryID намеренно не используем).
    Адрес нормализуется в "0x..." для dispatch и в int для Window/Mru/state —
    формат состояния и чистая логика остаются прежними. Синтаксис IPC и события
    проверены по документации/исходникам; факты сверены живой приёмкой в сессии
    Hyprland (Unit 14, §7.2 wm-parity.md), результат принят пользователем.
    """

    def __init__(self) -> None:
        """Инициализировать буфер событий и карту адресов окон."""
        self._buffer = b""
        self._addresses: dict[int, str] = {}

    def call(self, *args: str) -> str | None:
        """Вызвать hyprctl; ошибка/ненулевой код -> None."""
        try:
            result = subprocess.run(
                ["hyprctl", *args], capture_output=True, text=True, timeout=5, check=False
            )
        except (OSError, subprocess.SubprocessError):
            return None
        return result.stdout if result.returncode == 0 else None

    def _json(self, fallback: Any, *args: str) -> Any:
        """JSON из socket1 (быстро), при сбое — hyprctl, иначе fallback."""
        if len(args) == 2 and args[0] == "-j":
            value = socket1_json(f"j/{args[1]}")
            if value is not None:
                return value
        output = self.call(*args)
        if output is None:
            return fallback
        try:
            return json.loads(output)
        except ValueError:
            return fallback

    @staticmethod
    def _parse_address(raw: Any) -> tuple[str, int] | None:
        """Нормализованный адрес '0x...' и числовой ключ слотов/MRU."""
        text = str(raw or "").strip()
        if not text:
            return None
        if not text.lower().startswith("0x"):
            text = "0x" + text
        try:
            value = int(text, 16)
        except ValueError:
            return None
        return f"0x{value:x}", value

    @staticmethod
    def _workspace_match(active: dict[str, Any], other: Any) -> bool:
        """Сравнить стол по id, если он есть у обоих, иначе по имени."""
        if not isinstance(other, dict):
            return False
        aid, oid = active.get("id"), other.get("id")
        if isinstance(aid, int) and isinstance(oid, int):
            return aid == oid
        return str(active.get("name") or "") == str(other.get("name") or "")

    @staticmethod
    def _special(workspace: Any) -> bool:
        """special:* — скрытый стол (скретчпад), в обычных слотах не показываем."""
        if not isinstance(workspace, dict):
            return False
        return str(workspace.get("type") or "") == "special" or str(
            workspace.get("name") or ""
        ).startswith("special")

    def active_workspace(self) -> dict[str, Any]:
        """Активный стол из activeworkspace, фолбэк — monitors (focused)."""
        data = self._json({}, "-j", "activeworkspace")
        if isinstance(data, dict) and data.get("name"):
            return data
        monitors = self._json([], "-j", "monitors")
        for monitor in monitors if isinstance(monitors, list) else []:
            if isinstance(monitor, dict) and monitor.get("focused"):
                ws = monitor.get("activeWorkspace")
                if isinstance(ws, dict) and ws.get("name"):
                    return ws
        return {}

    def snapshot(self) -> tuple[str, list[Window], int | None]:
        """Активный стол, все его окна (включая группы), фокусное окно."""
        active = self.active_workspace()
        workspace = str(active.get("name") or "")
        if self._special(active):
            self._addresses.clear()
            return workspace, [], None
        clients = self._json([], "-j", "clients")
        found: list[tuple[int, Window, str]] = []
        for client in clients if isinstance(clients, list) else []:
            if not isinstance(client, dict) or self._special(client.get("workspace")):
                continue
            if not self._workspace_match(active, client.get("workspace")):
                continue
            parsed = self._parse_address(client.get("address"))
            if parsed is None:
                continue
            address, cid = parsed
            cls = str(client.get("class") or client.get("initialClass") or "")
            initial = str(client.get("initialClass") or "")
            if is_helper_window(cls, initial, client.get("title"), client.get("initialTitle")):
                continue
            node = {
                "name": client.get("title") or client.get("initialTitle"),
                "window_properties": {
                    "title": client.get("initialTitle"),
                    "class": cls,
                    "instance": initial,
                },
            }
            window = Window(cid, extract_title(node), cls, initial, initial)
            found.append((cid, window, address))
        found.sort(key=lambda item: item[0])  # стабильный порядок, не зависит от фокуса
        self._addresses = {cid: address for cid, _, address in found}
        focused_window = self._json({}, "-j", "activewindow")
        focused: int | None = None
        if isinstance(focused_window, dict) and self._workspace_match(
            active, focused_window.get("workspace")
        ):
            parsed = self._parse_address(focused_window.get("address"))
            if parsed is not None and parsed[1] in self._addresses:
                focused = parsed[1]
        return workspace, [w for _, w, _ in found], focused

    def focus(self, con_id: int) -> None:
        """Фокус по адресу: 0.57.x — Lua dispatcher, старый синтаксис — фолбэк."""
        address = self._addresses.get(con_id)
        if address is None:
            return
        for args in (
            ("dispatch", f'hl.dsp.focus({{ window = "address:{address}" }})'),
            ("dispatch", "focuswindow", f"address:{address}"),
        ):
            output = self.call(*args)
            if output is not None and ("ok" in output.lower() or not output.strip()):
                return

    def open_events(self) -> Events | None:
        """Подписка на .socket2.sock ДО первого снимка."""
        signature = os.environ.get("HYPRLAND_INSTANCE_SIGNATURE", "").strip()
        if not signature:
            return None
        runtime = os.environ.get("XDG_RUNTIME_DIR") or str(Path.home() / ".cache")
        target = Path(runtime) / "hypr" / signature / ".socket2.sock"
        try:
            sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        except OSError:
            return None
        try:
            sock.settimeout(0.2)  # SIGTERM/SIGINT проверяются не реже 0.2 с
            sock.connect(str(target))
        except (OSError, ValueError):
            sock.close()
            return None
        return sock

    def read_events(
        self, sock: Events, should_stop: Callable[[], bool] = lambda: False
    ) -> Iterator[str]:
        """Один маркер на пачку EVENT>>DATA; EOF/обрыв -> конец итератора."""
        if not isinstance(sock, socket.socket) or sock.fileno() < 0:
            return
        while not should_stop():
            try:
                ready, _, _ = select.select([sock], [], [], 0.2)
            except (OSError, ValueError):
                return
            if should_stop():
                return
            if not ready:
                continue
            try:
                chunk = sock.recv(65536)
            except (OSError, TimeoutError):
                return
            if not chunk:
                return  # Hyprland вышел — аналог EOF swaymsg
            self._buffer += chunk
            parts = self._buffer.split(b"\n")
            self._buffer = parts.pop()  # неполный хвост ждёт следующую пачку
            if any(
                raw.decode("utf-8", "replace").strip().split(">>", 1)[0] in HYPR_EVENTS
                for raw in parts
            ):
                yield "event"  # одна пачка = один debounce + один снимок

    def debounce(
        self, sock: Events, seconds: float, should_stop: Callable[[], bool] = lambda: False
    ) -> None:
        """Слить пачку событий за seconds, прерваться по сигналу/EOF."""
        if not isinstance(sock, socket.socket):
            return
        deadline = time.monotonic() + seconds
        while not should_stop() and time.monotonic() < deadline:
            try:
                ready, _, _ = select.select([sock], [], [], max(0.0, deadline - time.monotonic()))
            except (OSError, ValueError):
                return
            if should_stop():
                return
            if not ready:
                continue
            try:
                if not sock.recv(65536):
                    return
            except (OSError, TimeoutError):
                return

    def close_events(self, sock: Events | None) -> None:
        """Закрыть сокет подписки."""
        if not isinstance(sock, socket.socket):
            return
        try:
            sock.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass
        try:
            sock.close()
        except OSError:
            pass


# --- NiriBackend --------------------------------------------------------------


class NiriBackend(SwayBackend):
    """Niri через прямой Unix-сокет NIRI_SOCKET; фолбэк — `niri msg --json`.

    Интерфейс тот же, что у SwayBackend/HyprlandBackend. Снимки и события идут
    по сокету (NiriStream); каждая строка события просто запускает snapshot.
    Окна берём из `windows`, активный стол — из `workspaces` (is_focused,
    фолбэк — is_active). Порядок слотов стабилен: позиция в layout, затем id.
    """

    def __init__(self) -> None:
        """Унаследовать клиент SwayBackend, заменить его на запрос к Niri."""
        super().__init__()
        self._client: NiriClient = NiriClient()

    def call(self, *args: str) -> str | None:
        """Вызвать niri msg; ошибка/ненулевой код -> None (NIRI_SOCKET из env)."""
        try:
            result = subprocess.run(
                ["niri", "msg", *args], capture_output=True, text=True, timeout=5, check=False
            )
        except (OSError, subprocess.SubprocessError):
            return None
        return result.stdout if result.returncode == 0 else None

    def _items(self, command: str) -> list[dict[str, Any]]:
        """Массив JSON-объектов: сокет Niri, при сбое — `niri msg --json`."""
        key = "Workspaces" if command == "workspaces" else "Windows"
        ok = self._client.request(key)
        if isinstance(ok, dict) and isinstance(ok.get(key), list):
            return [item for item in ok[key] if isinstance(item, dict)]
        data = self._json([], "--json", command)
        return [item for item in data if isinstance(item, dict)] if isinstance(data, list) else []

    def snapshot(self) -> tuple[str, list[Window], int | None]:
        """Активный стол, его окна (кроме helpers), фокусное окно."""
        workspaces = self._items("workspaces")
        active = next((ws for ws in workspaces if ws.get("is_focused")), None)
        if active is None:
            active = next((ws for ws in workspaces if ws.get("is_active")), None)
        if active is None:
            return "", [], None
        ws_id = active.get("id")
        name = str(active.get("name") or "")
        idx = active.get("idx")
        workspace = name if name.strip() else str(idx if idx is not None else ws_id or "")

        found: list[tuple[tuple[int, int], int, Window, bool]] = []
        for win in self._items("windows"):
            if win.get("workspace_id") != ws_id:
                continue
            app_id = str(win.get("app_id") or "")
            title = str(win.get("title") or "")
            if is_helper_window(app_id, title):
                continue
            cid = int(win.get("id") or 0)
            if cid <= 0:
                continue
            node = {
                "name": title,
                "window_properties": {"title": title, "class": app_id, "instance": app_id},
            }
            window = Window(cid, extract_title(node), app_id, app_id, app_id)
            layout = win.get("layout")
            pos = layout.get("pos_in_scrolling_layout") if isinstance(layout, dict) else None
            if isinstance(pos, (list, tuple)) and len(pos) >= 2:
                try:
                    order = (int(pos[0]), int(pos[1]))
                except (TypeError, ValueError):
                    order = (10**9, cid)
            else:
                order = (10**9, cid)
            found.append((order, cid, window, bool(win.get("is_focused"))))
        found.sort(key=lambda item: (item[0], item[1]))
        focused = next((cid for _, cid, _, flag in found if flag), None)
        return workspace, [window for _, _, window, _ in found], focused

    def focus(self, con_id: int) -> None:
        """Фокус окна по id; ошибка niri — no-op."""
        self.call("action", "focus-window", "--id", str(int(con_id)))

    def open_events(self) -> NiriStream | None:
        """Подписка на NiriStream через NIRI_SOCKET ДО первого снимка."""
        return open_niri_stream()

    def read_events(
        self, proc: Events, should_stop: Callable[[], bool] = lambda: False
    ) -> Iterator[str]:
        """Читать события NiriStream; поток Sway — у SwayBackend."""
        if isinstance(proc, NiriStream):
            yield from proc.events(should_stop)

    def debounce(
        self,
        proc: Events,
        seconds: float,
        should_stop: Callable[[], bool] = lambda: False,
    ) -> None:
        """Слить пачку событий NiriStream; поток Sway — у SwayBackend."""
        if isinstance(proc, NiriStream):
            proc.debounce(seconds, should_stop)

    def close_events(self, proc: Events | None) -> None:
        """Закрыть поток NiriStream и клиент запросов; Sway — у SwayBackend."""
        if isinstance(proc, NiriStream):
            proc.close()
        self._client.close()


def select_backend() -> SwayBackend | HyprlandBackend | NiriBackend:
    """Приоритет: TASKBAR_BACKEND > WM_NAME > socket env > sway.

    Явный override — для тестов; WM_NAME экспортирует autostart.sh для Waybar,
    модулей и вотчеров. WM_NAME защищает от утечки устаревших socket-переменных
    прошлых сеансов (например, SWAYSOCK под Niri). Неизвестные override/WM_NAME
    отпадают к прежнему порядку socket env: NIRI_SOCKET, HYPRLAND_INSTANCE_SIGNATURE,
    SWAYSOCK, sway (по умолчанию как раньше).
    """
    override = os.environ.get("TASKBAR_BACKEND", "").strip().lower()
    if override == "sway":
        return SwayBackend()
    if override == "hyprland":
        return HyprlandBackend()
    if override == "niri":
        return NiriBackend()
    wm = os.environ.get("WM_NAME", "").strip().lower()
    if wm == "sway":
        return SwayBackend()
    if wm == "hyprland":
        return HyprlandBackend()
    if wm == "niri":
        return NiriBackend()
    if os.environ.get("NIRI_SOCKET"):
        return NiriBackend()
    if os.environ.get("HYPRLAND_INSTANCE_SIGNATURE"):
        return HyprlandBackend()
    if os.environ.get("SWAYSOCK"):
        return SwayBackend()
    return SwayBackend()


# --- Store -------------------------------------------------------------------


class Store:
    """Атомарная запись: каталог 0700, файлы 0600, симлинки отвергаются."""

    def __init__(self, base: Path) -> None:
        """Инициализировать хранилище с базовым каталогом base."""
        self.base = base

    @classmethod
    def default(cls) -> "Store":
        """XDG_RUNTIME_DIR, фолбэк — XDG_CACHE_HOME."""
        runtime = os.environ.get("XDG_RUNTIME_DIR")
        if runtime and os.path.isdir(runtime) and os.access(runtime, os.W_OK):
            return cls(Path(runtime) / "waybar-taskbar")
        cache = os.environ.get("XDG_CACHE_HOME") or str(Path.home() / ".cache")
        return cls(Path(cache) / "waybar-taskbar")

    def prepare(self) -> None:
        """Создать каталог 0700, отвергнув симлинк."""
        if self.base.is_symlink():
            raise RuntimeError(f"симлинк вместо каталога: {self.base}")
        self.base.mkdir(mode=0o700, parents=True, exist_ok=True)
        os.chmod(self.base, 0o700)

    def path(self, name: str) -> Path:
        """Путь к файлу состояния с проверкой на симлинк."""
        target = self.base / name
        if target.is_symlink():
            raise RuntimeError(f"симлинк вместо файла: {target}")
        return target

    def write_raw(self, name: str, text: str) -> None:
        """Атомарно записать текст с режимом 0600."""
        tmp = self.base / f".{name}.tmp"
        if tmp.is_symlink():
            tmp.unlink()
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(text)
            handle.flush()
            os.fsync(handle.fileno())
        os.chmod(tmp, 0o600)
        os.replace(tmp, self.path(name))

    def write(self, name: str, obj: Any) -> None:
        """Атомарно записать JSON."""
        self.write_raw(name, json.dumps(obj, ensure_ascii=False))

    def read_raw(self, name: str) -> str | None:
        """Прочитать текст; отсутствие и ошибки -> None."""
        target = self.path(name)
        if not target.is_file():
            return None
        try:
            return target.read_text(encoding="utf-8")
        except (OSError, UnicodeError):
            return None

    def read(self, name: str) -> Any:
        """Прочитать JSON; отсутствие и ошибки -> None."""
        raw = self.read_raw(name)
        if raw is None:
            return None
        try:
            return json.loads(raw)
        except ValueError:
            return None

    def write_pid(self, pid: int) -> None:
        """Записать PID наблюдателя."""
        self.write_raw("watch.pid", str(pid))

    def read_pid(self) -> int | None:
        """Прочитать PID наблюдателя."""
        try:
            return int(str(self.read_raw("watch.pid")).strip())
        except ValueError:
            return None

    def remove_pid(self) -> None:
        """Удалить PID-файл при завершении."""
        try:
            self.path("watch.pid").unlink(missing_ok=True)
        except (RuntimeError, OSError):
            pass

    def clear_slots(self) -> None:
        """Очистить слоты и state при EOF/завершении."""
        for index in range(SLOT_COUNT):
            self.write(f"slot-{index}.json", EMPTY_PAYLOAD)
        self.write("state.json", {"workspace": "", "focused": None, "slots": {}, "mru": []})

    def acquire_lock(self) -> int | None:
        """Singleton-блокировка; None — watcher уже запущен."""
        fd = os.open(self.path("watch.lock"), os.O_CREAT | os.O_RDWR, 0o600)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            os.close(fd)
            return None
        os.fchmod(fd, 0o600)
        return fd


def has_live_watcher(store: Store) -> bool:
    """PID-файл указывает на живой процесс?"""
    pid = store.read_pid()
    if pid is None or pid <= 0:
        return False
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        return True


def _status_text(pid: int) -> str | None:
    """Содержимое /proc/<pid>/status; исчезновение процесса/ошибка -> None."""
    try:
        return Path(f"/proc/{int(pid)}/status").read_text(encoding="utf-8")
    except (OSError, UnicodeError, ValueError):
        return None


def _sig_caught_in(status: str, sig: int) -> bool:
    """Бит sig-1 в маске SigCgt статуса: обработчик сигнала уже установлен."""
    for line in status.splitlines():
        if line.startswith("SigCgt:"):
            try:
                mask = int(line.split(":", 1)[1].strip(), 16)
            except ValueError:
                return False  # битая маска — не шлём сигнал
            return bool(mask & (1 << (sig - 1)))
    return False  # поля нет (гонка чтения) — считаем неготовым


def wait_for_handler(pid: int, sig: int, timeout: float = 1.0, step: float = 0.02) -> bool:
    """Ждать до ~1 с установки обработчика sig у pid; исчезновение -> False.

    Свежий Waybar первые ~150 мс держит SigCgt=0: сигнал с действием по
    умолчанию убил бы его до установки обработчика (лог 0 байт).
    """
    attempts = max(1, int(timeout / step))
    for attempt in range(attempts):
        status = _status_text(pid)
        if status is None:  # процесс исчез во время ожидания
            return False
        if _sig_caught_in(status, sig):
            return True
        if attempt + 1 < attempts:
            time.sleep(step)
    return False


def wait_for_handlers(
    pid: int, signals: list[int], timeout: float = 1.0, step: float = 0.02
) -> bool:
    """Ждать до ~1 с установки всех обработчиков signals; исчезновение -> False.

    Одно чтение статуса за итерацию SigCgt: дешевле, чем по wait_for_handler на
    каждый сигнал. Свежий Waybar первые ~150 мс держит SigCgt=0: сигнал с
    действием по умолчанию убил бы его до установки обработчика.
    """
    attempts = max(1, int(timeout / step))
    for attempt in range(attempts):
        status = _status_text(pid)
        if status is None:  # процесс исчез во время ожидания
            return False
        if all(_sig_caught_in(status, sig) for sig in signals):
            return True
        if attempt + 1 < attempts:
            time.sleep(step)
    return False


def signal_waybar(changed: Iterable[int] | None = None) -> None:
    """Сигналы waybar по слотам: 0..7 -> SIGRTMIN+23..+30, 8 -> +9, 9 -> +11.

    changed=None (очистка в watch_session) — все слоты; иначе только изменённые.
    Сигналы 8 (custom/updates), 10 (custom/layout) и 12 (custom/zoom) taskbar
    не шлёт: их обновляют wm.sh/wsbar.py/zoom.sh. Все обработчики проверяются
    до первой отправки, чтобы не убить только что стартовавший Waybar.
    Сканируем /proc через os.listdir + st_uid: дешевле, чем Path.iterdir.
    """
    if os.environ.get("TASKBAR_NO_SIGNAL"):  # тестовый хук: не трогать Waybar
        return
    if changed is None:
        indices = list(range(SLOT_COUNT))
    else:
        indices = sorted({i for i in changed if isinstance(i, int) and 0 <= i < SLOT_COUNT})
    signals = [int(signal.SIGRTMIN) + TASKBAR_SLOT_SIGNALS[i] for i in indices]
    if not signals:
        return  # пусто — даже /proc не сканируем
    uid = os.getuid()
    try:
        entries = os.listdir("/proc")
    except OSError:
        return
    for entry in entries:
        if not entry.isdigit():
            continue
        try:
            if os.stat(f"/proc/{entry}").st_uid != uid:
                continue
            with open(f"/proc/{entry}/comm", "rb") as handle:
                if handle.read().strip() != b"waybar":
                    continue
        except (OSError, ValueError):
            continue
        pid = int(entry)
        if not wait_for_handlers(pid, signals):
            continue  # процесс исчез или обработчики так и не появились
        for sig in signals:
            try:
                os.kill(pid, sig)
            except (ProcessLookupError, PermissionError):
                break  # процесс исчез: следующий сигнал уже не нужен


# --- Наблюдатель и CLI -------------------------------------------------------


def refresh_once(
    store: Store,
    backend: SwayBackend | HyprlandBackend | NiriBackend,
    mru: Mru,
    initialized: set[str],
    notify: Callable[..., None] = signal_waybar,
    *,
    published: dict[str, Any] | None = None,
) -> None:
    """Снимок, MRU; state и только изменённые слоты, сигнал по ним.

    При изменении видимого состояния всегда пишем state.json, но slot-N.json —
    только для слотов, чья нагрузка отличается от опубликованной; notify получает
    список изменённых индексов (при первом снимке — все 10).
    """
    workspace, windows, focused = backend.snapshot()
    ids = {w.con_id for w in windows}
    if workspace not in initialized:
        mru.init(workspace, focused, [w.con_id for w in windows])
        initialized.add(workspace)
    elif focused in ids:
        mru.update(workspace, focused)
    mru.prune(workspace, ids)
    order = mru.get(workspace)
    slots = build_slots(windows, focused, order)
    state = state_payload(workspace, focused, windows, slots, order)
    slots_payload = [{"text": s.text, "class": list(s.classes)} for s in slots]
    if (
        published is not None
        and published.get("state") == state
        and published.get("slots") == slots_payload
    ):
        return  # MRU уже обновлён, но наружно ничего не изменилось
    old_slots = published.get("slots") if published else None
    changed_indices = [
        i
        for i in range(len(slots_payload))
        if old_slots is None or i >= len(old_slots) or old_slots[i] != slots_payload[i]
    ]
    store.write("state.json", state)
    for index in changed_indices:
        store.write(f"slot-{index}.json", slots_payload[index])
    if published is not None:
        published["state"] = state
        published["slots"] = slots_payload
    notify(changed_indices)


def watch_session(
    store: Store,
    backend: SwayBackend | HyprlandBackend | NiriBackend,
    events: Iterable[str],
    should_stop: Callable[[], bool] = lambda: False,
    debounce: Callable[[], None] = lambda: None,
    notify: Callable[..., None] = signal_waybar,
) -> int:
    """Сеанс наблюдателя: снимок, события с debounce, очистка на выходе."""
    store.prepare()
    lock_fd = store.acquire_lock()
    if lock_fd is None:
        return 0  # другой watcher уже работает
    mru, initialized, backoff = Mru(), set(), 0.1
    published: dict[str, Any] = {}  # последняя выложенная пара state + слоты
    try:
        refresh_once(store, backend, mru, initialized, notify, published=published)
        # PID — маркер готовности: начальный снимок готов до старта Waybar,
        # иначе ранний сигнал слота (+23..+30/+9/+11) убьёт его до установки
        # обработчиков сигналов.
        store.write_pid(os.getpid())
        for line in events:
            if should_stop():
                break
            if not isinstance(line, str) or not line.strip():
                continue
            debounce()
            try:
                refresh_once(store, backend, mru, initialized, notify, published=published)
                backoff = 0.1
            except Exception as exc:  # noqa: BLE001 — сбои swaymsg не роняют daemon
                print(f"taskbar: ошибка обновления: {exc}", file=sys.stderr)
                time.sleep(backoff)
                backoff = min(backoff * 2, 5.0)  # без busy loop
    finally:
        for action in (
            lambda: store.clear_slots(),
            notify,
            store.remove_pid,
            lambda: os.close(lock_fd),
        ):
            try:
                action()
            except Exception as exc:  # noqa: BLE001 — очистка не должна падать
                print(f"taskbar: ошибка очистки: {exc}", file=sys.stderr)
    return 0


def run_watch() -> int:
    """watch: подписка ДО снимка; SIGTERM/SIGINT выходят через flag + select-timeout."""
    store = Store.default()
    backend = select_backend()
    proc = backend.open_events()
    if proc is None:
        print("taskbar: не удалось открыть подписку событий", file=sys.stderr)
        return 1
    flag = [False]

    def on_stop(*_: object) -> None:
        """Отметить сигнал: select вернётся не позже чем через 0.2 с."""
        flag[0] = True

    old_term = signal.signal(signal.SIGTERM, on_stop)
    old_int = signal.signal(signal.SIGINT, on_stop)
    stop = lambda: flag[0]
    try:
        return watch_session(
            store,
            backend,
            backend.read_events(proc, stop),
            stop,
            lambda: backend.debounce(proc, DEBOUNCE_SECONDS, stop),
        )
    finally:
        signal.signal(signal.SIGTERM, old_term)
        signal.signal(signal.SIGINT, old_int)
        backend.close_events(proc)


def cmd_render(index: int, store: Store | None = None) -> dict[str, Any]:
    """Слот для Waybar; без живого watcher или при плохом state — пусто."""
    store = store or Store.default()
    if not has_live_watcher(store):
        return dict(EMPTY_PAYLOAD)
    data = store.read(f"slot-{index}.json")
    if not valid_payload(data):
        return dict(EMPTY_PAYLOAD)
    assert isinstance(data, dict)
    return {"text": data["text"], "class": data["class"]}


def cmd_click(
    index: int,
    store: Store | None = None,
    backend: SwayBackend | HyprlandBackend | NiriBackend | None = None,
) -> None:
    """Левый клик: фокус цели, если она ещё есть в живом дереве."""
    store = store or Store.default()
    backend = backend or select_backend()
    state = store.read("state.json")
    if not isinstance(state, dict):
        return
    workspace, windows, _ = backend.snapshot()
    if workspace != state.get("workspace"):
        return  # состояние устарело
    target = click_target(index, state, {w.con_id for w in windows})
    if target is not None:
        backend.focus(target)


def main(argv: list[str]) -> int:
    """CLI watch/render/click; неверные аргументы -> код 2, stderr."""
    usage = "использование: taskbar.py watch | render N (0..9) | click N (0..9)"
    if not argv:
        print(usage, file=sys.stderr)
        return 2
    command = argv[0]
    if command == "watch" and len(argv) == 1:
        return run_watch()
    if command not in ("render", "click") or len(argv) != 2:
        print(usage, file=sys.stderr)
        return 2
    try:
        index = int(argv[1])
    except ValueError:
        print(usage, file=sys.stderr)
        return 2
    if not 0 <= index < SLOT_COUNT:
        print(usage, file=sys.stderr)
        return 2
    if command == "render":
        print(json.dumps(cmd_render(index), ensure_ascii=False))
    else:
        cmd_click(index)
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1:]))
    except Exception as exc:  # noqa: BLE001 — stdout только JSON, без traceback
        print(f"taskbar: {exc}", file=sys.stderr)
        sys.exit(1)
