#!/usr/bin/env python3
"""Панель задач Waybar: 10 слотов в одном потребительском модуле.

Слои: константы/модели, чистая логика, SwayBackend/HyprlandBackend/NiriBackend,
Store, CLI watch/render/click. Только стандартная библиотека. Выбор бэкенда —
TASKBAR_BACKEND или env (NIRI_SOCKET / HYPRLAND_INSTANCE_SIGNATURE / SWAYSOCK).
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

SLOT_COUNT, OVERFLOW_SLOT, PLAIN_SLOTS, TITLE_LIMIT = 10, 9, 9, 20
SCRATCH_WS, GLYPH_FALLBACK = "__i3_scratch", "\uf2d2"
DEBOUNCE_SECONDS, WAYBAR_SIGNAL = 0.01, int(signal.SIGRTMIN) + 9
# SIGRTMIN+9 — слоты taskbar; SIGRTMIN+10 — custom/layout у Niri (иконка меняется
# при смене фокуса внутри стола). Sway/Hyprland получают только +9, как и раньше.
WAYBAR_LAYOUT_SIGNAL = int(signal.SIGRTMIN) + 10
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
Events = subprocess.Popen[bytes] | socket.socket  # общий тип потока событий бэкендов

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
    """Обращения к sway через swaymsg (argv, без shell).

    Интерфейс snapshot(), open_events()/read_events()/close_events(), focus()
    общий с HyprlandBackend; выбор — в select_backend(). Поведение sway не меняем.
    """

    def __init__(self) -> None:
        """Инициализировать буфер чтения событий swaymsg."""
        self._buffer = b""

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
        """Список рабочих столов."""
        return self._json([], "-t", "get_workspaces")

    def tree(self) -> dict[str, Any]:
        """Дерево окон."""
        parsed = self._json({}, "-t", "get_tree")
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
        """Подписка на window/workspace/output ДО первого снимка."""
        try:
            proc = subprocess.Popen(
                ["swaymsg", "-t", "subscribe", "-m", json.dumps(SUBSCRIBE_EVENTS)],
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
            )
        except OSError:
            return None
        return proc

    def read_events(
        self, proc: Events, should_stop: Callable[[], bool] = lambda: False
    ) -> Iterator[str]:
        """Читать события: select с таймаутом + флаг (сигнал не блокирует)."""
        if not isinstance(proc, subprocess.Popen) or proc.stdout is None:
            return
        fd = proc.stdout.fileno()
        while not should_stop():
            try:
                ready, _, _ = select.select([fd], [], [], 0.2)  # не busy loop
            except (OSError, ValueError):
                return
            if should_stop():
                return
            if not ready:
                continue
            chunk = os.read(fd, 65536)
            if not chunk:
                return  # EOF
            self._buffer += chunk
            while b"\n" in self._buffer:
                raw, self._buffer = self._buffer.split(b"\n", 1)
                yield raw.decode("utf-8", "replace")

    def debounce(
        self,
        proc: Events,
        seconds: float,
        should_stop: Callable[[], bool] = lambda: False,
    ) -> None:
        """Слить пачку событий за seconds, прерваться по сигналу."""
        if not isinstance(proc, subprocess.Popen) or proc.stdout is None:
            return
        fd = proc.stdout.fileno()
        deadline = time.monotonic() + seconds
        while not should_stop() and time.monotonic() < deadline:
            try:
                ready, _, _ = select.select([fd], [], [], max(0.0, deadline - time.monotonic()))
            except (OSError, ValueError):
                return
            if should_stop():
                return
            if ready and not os.read(fd, 65536):
                return

    def close_events(self, proc: Events | None) -> None:
        """Закрыть и дождаться дочерний swaymsg, закрыть pipe."""
        if not isinstance(proc, subprocess.Popen):
            return
        if proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=0.5)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait(timeout=1)
        else:
            proc.wait()
        if proc.stdout is not None:
            proc.stdout.close()


# --- HyprlandBackend ----------------------------------------------------------


class HyprlandBackend:
    """Hyprland через hyprctl (-j) и socket2; интерфейс тот же, что у SwayBackend.

    Поля сверены с исходниками Hyprland 0.57.2 (src/ipc/s1/Commands.cpp):
    clients[] — address ("0x..."), workspace.{id,name,type}, title/class/
    initialClass/initialTitle, hidden, grouped. `hidden` означает скрытое
    состояние окна (в т.ч. неактивную вкладку группы), поэтому по нему НЕ
    фильтруем: как в sway, видны все вкладки. special:* — аналог scratchpad,
    исключаем по workspace.type/name. Порядок слотов — по возрастанию адреса:
    стабилен и не зависит от фокуса (focusHistoryID намеренно не используем).
    Адрес нормализуется в "0x..." для dispatch и в int для Window/Mru/state —
    формат состояния и чистая логика остаются прежними. Синтаксис IPC и события
    проверены по документации/исходникам; live-проверка в сессии Hyprland —
    отдельный шаг (здесь Hyprland не запущен).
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
        """JSON-ответ hyprctl или fallback."""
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
        """Читать EVENT>>DATA; EOF/обрыв -> конец итератора (очистка в watcher)."""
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
            while b"\n" in self._buffer:
                raw, self._buffer = self._buffer.split(b"\n", 1)
                line = raw.decode("utf-8", "replace").strip()
                if line.split(">>", 1)[0] in HYPR_EVENTS:
                    yield line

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
    """Niri через `niri msg --json`; события — `niri msg --json event-stream`.

    Интерфейс тот же, что у SwayBackend/HyprlandBackend. Чтение/debounce/закрытие
    Popen-потока наследуем от SwayBackend (поведение sway при этом не меняется):
    каждая строка события просто запускает новый snapshot. Окна берём из
    `niri msg --json windows`, активный стол — из `workspaces` (is_focused,
    фолбэк — is_active). Порядок слотов стабилен: позиция в layout, затем id.
    """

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
        """Массив JSON-объектов из `niri msg --json <command>`."""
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

    def open_events(self) -> Events | None:
        """Подписка на event-stream ДО первого снимка."""
        try:
            proc = subprocess.Popen(
                ["niri", "msg", "--json", "event-stream"],
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                stdin=subprocess.DEVNULL,
            )
        except OSError:
            return None
        return proc


def select_backend() -> SwayBackend | HyprlandBackend | NiriBackend:
    """Выбор бэкенда: явный TASKBAR_BACKEND (для тестов), затем env WM.

    По умолчанию — как раньше: sway. NIRI_SOCKET указывает на niri,
    HYPRLAND_INSTANCE_SIGNATURE — на Hyprland; SWAYSOCK — на sway. Неизвестное
    значение override отпадает к обычному определению.
    """
    override = os.environ.get("TASKBAR_BACKEND", "").strip().lower()
    if override == "sway":
        return SwayBackend()
    if override == "hyprland":
        return HyprlandBackend()
    if override == "niri":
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


def signal_waybar() -> None:
    """Signal SIGRTMIN+9 (+10 для Niri) только waybar (сигнал 8 — custom/updates).

    Каждый сигнал шлётся только после установки его обработчика: вотчер ждёт
    SigCgt до ~1 с, чтобы не убить только что стартовавший Waybar. У Niri оба
    RT-обработчика (+9/+10) устанавливаются вместе, но ждём каждый перед
    отправкой. Локальные модули Sway/Hyprland получают только +9, как и раньше.
    """
    if os.environ.get("TASKBAR_NO_SIGNAL"):  # тестовый хук: не трогать Waybar
        return
    signals = [WAYBAR_SIGNAL]
    if isinstance(select_backend(), NiriBackend):
        signals.append(WAYBAR_LAYOUT_SIGNAL)  # иконка custom/layout при фокусе
    for entry in Path("/proc").iterdir():
        if not entry.name.isdigit():
            continue
        try:
            if (entry / "comm").read_text(encoding="utf-8").strip() != "waybar":
                continue
        except (OSError, UnicodeError):
            continue
        pid = int(entry.name)
        for sig in signals:
            if not wait_for_handler(pid, sig):
                break  # процесс исчез или обработчик так и не появился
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
    notify: Callable[[], None] = signal_waybar,
) -> None:
    """Снимок, MRU, запись слотов и уведомление Waybar."""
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
    store.write("state.json", state_payload(workspace, focused, windows, slots, order))
    for slot in slots:
        store.write(f"slot-{slot.index}.json", {"text": slot.text, "class": list(slot.classes)})
    notify()


def watch_session(
    store: Store,
    backend: SwayBackend | HyprlandBackend | NiriBackend,
    events: Iterable[str],
    should_stop: Callable[[], bool] = lambda: False,
    debounce: Callable[[], None] = lambda: None,
    notify: Callable[[], None] = signal_waybar,
) -> int:
    """Сеанс наблюдателя: снимок, события с debounce, очистка на выходе."""
    store.prepare()
    lock_fd = store.acquire_lock()
    if lock_fd is None:
        return 0  # другой watcher уже работает
    mru, initialized, backoff = Mru(), set(), 0.1
    try:
        refresh_once(store, backend, mru, initialized, notify)
        # PID — маркер готовности: начальный снимок готов до старта Waybar,
        # иначе ранний SIGRTMIN+9 убьёт его до установки обработчика сигналов.
        store.write_pid(os.getpid())
        for line in events:
            if should_stop():
                break
            if not isinstance(line, str) or not line.strip():
                continue
            debounce()
            try:
                refresh_once(store, backend, mru, initialized, notify)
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
