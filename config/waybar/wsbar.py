#!/usr/bin/env python3
"""Слоты рабочих столов для Waybar: 10 custom-модулей, Sway, Hyprland и Niri.

Только стандартная библиотека. Бэкенд: WSBAR_BACKEND, иначе env (NIRI_SOCKET /
HYPRLAND_INSTANCE_SIGNATURE / SWAYSOCK). Наблюдатель слушает события WM, снимает
состояние (Niri — `niri msg --json`, Hyprland — socket1 с фолбэком на hyprctl,
Sway — swaymsg) и пишет слоты и state.json атомарно; Waybar обновляется сигналами
SIGRTMIN+11 (слоты) и SIGRTMIN+10 (custom/layout при смене активного стола у
Hyprland, Sway и Niri). CLI: watch / render N / click N. Клик по активному столу —
на предыдущий.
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
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

SLOT_COUNT = 10
DEBOUNCE_SECONDS = 0.005
WAYBAR_SIGNAL = int(signal.SIGRTMIN) + 11
# SIGRTMIN+11 — слоты wsbar (все бэкенды); SIGRTMIN+10 — custom/layout у Hyprland,
# Sway и Niri (иконка раскладки при смене активного стола).
WAYBAR_LAYOUT_SIGNAL = int(signal.SIGRTMIN) + 10
EMPTY_PAYLOAD: dict[str, Any] = {"text": "", "class": []}
SWAY_NUMBER = re.compile(r"^(\d+)")  # ведущий номер в имени стола sway

# socket2: значимые для столов события; остальной шум игнорируем. activewindow*
# не берём: смена фокуса внутри стола не меняет слоты, а лишь даёт лишний сигнал.
HYPR_EVENTS = frozenset(
    """
    workspace workspacev2 focusedmon focusedmonv2
    openwindow closewindow kill movewindow movewindowv2 createworkspace createworkspacev2
    destroyworkspace destroyworkspacev2 moveworkspace moveworkspacev2 renameworkspace
    urgent configreloaded
    """.split()  # noqa: SIM905 — компактный список имен событий
)


# --- Вспомогательная логика ---------------------------------------------------


def call_hyprctl(*args: str) -> str | None:
    """Вызвать hyprctl (argv, без shell); ошибка/ненулевой код -> None."""
    try:
        result = subprocess.run(
            ["hyprctl", *args], capture_output=True, text=True, timeout=5, check=False
        )
    except (OSError, subprocess.SubprocessError):
        return None
    return result.stdout if result.returncode == 0 else None


def call_sway(*args: str) -> str | None:
    """Вызвать swaymsg (argv, без shell); ошибка/ненулевой код -> None."""
    try:
        result = subprocess.run(
            ["swaymsg", *args], capture_output=True, text=True, timeout=5, check=False
        )
    except (OSError, subprocess.SubprocessError):
        return None
    return result.stdout if result.returncode == 0 else None


def sway_json(fallback: Any, *args: str) -> Any:
    """JSON-ответ swaymsg или fallback."""
    output = call_sway(*args)
    if output is None:
        return fallback
    try:
        return json.loads(output)
    except ValueError:
        return fallback


def call_niri(*args: str) -> str | None:
    """Вызвать niri msg (argv, без shell); ошибка/ненулевой код -> None."""
    try:
        result = subprocess.run(
            ["niri", "msg", *args], capture_output=True, text=True, timeout=5, check=False
        )
    except (OSError, subprocess.SubprocessError):
        return None
    return result.stdout if result.returncode == 0 else None


def niri_json(fallback: Any, *args: str) -> Any:
    """JSON-ответ niri msg или fallback."""
    output = call_niri(*args)
    if output is None:
        return fallback
    try:
        return json.loads(output)
    except ValueError:
        return fallback


def select_backend() -> str:
    """Явный WSBAR_BACKEND, затем env WM; без обоих — прежний hyprland."""
    override = os.environ.get("WSBAR_BACKEND", "").strip().lower()
    if override in ("sway", "hyprland", "niri"):
        return override
    if os.environ.get("NIRI_SOCKET", "").strip():
        return "niri"
    if os.environ.get("HYPRLAND_INSTANCE_SIGNATURE", "").strip():
        return "hyprland"
    if os.environ.get("SWAYSOCK"):
        return "sway"
    return "hyprland"


def socket1_json(command: str) -> Any:
    """Прямой JSON-запрос к .socket.sock; None при отсутствии env/сокета/ошибке."""
    signature = os.environ.get("HYPRLAND_INSTANCE_SIGNATURE", "").strip()
    if not signature:
        return None
    runtime = os.environ.get("XDG_RUNTIME_DIR") or str(Path.home() / ".cache")
    target = Path(runtime) / "hypr" / signature / ".socket.sock"
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as sock:
            sock.settimeout(0.5)
            sock.connect(str(target))
            sock.sendall(command.encode("utf-8"))
            sock.shutdown(socket.SHUT_WR)  # Hyprland отвечает после конца запроса
            chunks = []
            while True:
                chunk = sock.recv(65536)
                if not chunk:
                    break
                chunks.append(chunk)
    except (OSError, ValueError, UnicodeError):
        return None
    text = b"".join(chunks).decode("utf-8", "replace").strip()
    try:
        # raw_decode терпит хвост (запятая/перевод строки), если он есть.
        return json.JSONDecoder().raw_decode(text)[0]
    except ValueError:
        return None


def hypr_json(fallback: Any, *args: str) -> Any:
    """JSON из socket1 (быстро), при сбое — hyprctl -j <cmd>, иначе fallback."""
    if len(args) == 2 and args[0] == "-j":
        value = socket1_json(f"j/{args[1]}")
        if value is not None:
            return value
    output = call_hyprctl(*args)
    if output is None:
        return fallback
    try:
        return json.loads(output)
    except ValueError:
        return fallback


def normalize_address(raw: Any) -> str | None:
    """Адрес окна в каноническом виде '0x...'."""
    text = str(raw or "").strip()
    if not text:
        return None
    if not text.lower().startswith("0x"):
        text = "0x" + text
    try:
        value = int(text, 16)
    except ValueError:
        return None
    return f"0x{value:x}"


def is_normal_workspace(ws: Any) -> bool:
    """Обычный стол: id > 0, не special:*."""
    if not isinstance(ws, dict):
        return False
    ws_id = ws.get("id")
    if not isinstance(ws_id, int) or ws_id <= 0:
        return False
    if str(ws.get("type") or "") == "special":
        return False
    return not str(ws.get("name") or "").startswith("special")


def active_workspace() -> dict[str, Any]:
    """Активный стол из activeworkspace, фолбэк — monitors[focused]."""
    data = hypr_json({}, "-j", "activeworkspace")
    if isinstance(data, dict) and data.get("name"):
        return data
    monitors = hypr_json([], "-j", "monitors")
    for monitor in monitors if isinstance(monitors, list) else []:
        if isinstance(monitor, dict) and monitor.get("focused"):
            ws = monitor.get("activeWorkspace")
            if isinstance(ws, dict) and ws.get("name"):
                return ws
    return {}


def snapshot_hyprland() -> tuple[list[dict[str, Any]], Any, dict[str, Any], set[Any]]:
    """Столы по id, id активного, адрес окна -> id стола; urgent находим сами."""
    raw = hypr_json([], "-j", "workspaces")
    workspaces = [ws for ws in raw if is_normal_workspace(ws)] if isinstance(raw, list) else []
    workspaces.sort(key=lambda ws: int(ws["id"]))
    workspaces = workspaces[:SLOT_COUNT]
    active = active_workspace()
    active_id = active.get("id") if isinstance(active.get("id"), int) else None
    clients = hypr_json([], "-j", "clients")
    client_ws: dict[str, Any] = {}
    for client in clients if isinstance(clients, list) else []:
        if not isinstance(client, dict):
            continue
        address = normalize_address(client.get("address"))
        ws = client.get("workspace")
        ws_id = ws.get("id") if isinstance(ws, dict) else None
        if address and isinstance(ws_id, int) and ws_id > 0:
            client_ws[address] = ws_id
    return workspaces, active_id, client_ws, set()


def snapshot_sway() -> tuple[list[dict[str, Any]], Any, dict[str, Any], set[Any]]:
    """Столы sway по имени; active/urgent уже выставлены в JSON swaymsg."""
    raw = sway_json([], "-t", "get_workspaces")
    found: list[dict[str, Any]] = []
    for ws in raw if isinstance(raw, list) else []:
        if not isinstance(ws, dict):
            continue
        name = str(ws.get("name") or "")
        if not name or name.startswith(("__", "special")):
            continue
        found.append(
            {
                "id": name,
                "name": name,
                "active": bool(ws.get("focused")),
                "urgent": bool(ws.get("urgent")),
            }
        )

    def sort_key(ws: dict[str, Any]) -> tuple[int, str]:
        """Ключ сортировки: ведущий номер стола, затем имя."""
        name = str(ws["name"])
        match = SWAY_NUMBER.match(name)
        return (int(match.group(1)), name) if match else (10**9, name)

    found.sort(key=sort_key)
    found = found[:SLOT_COUNT]
    active = next((ws["id"] for ws in found if ws["active"]), None)
    urgent = {ws["id"] for ws in found if ws["urgent"]}
    return found, active, {}, urgent


def is_helper_window(*parts: Any) -> bool:
    """Вспомогательное окно ueberzugpp_* (превью ranger): не слот панели."""
    return any(str(part or "").lower().startswith("ueberzugpp_") for part in parts)


def snapshot_niri() -> tuple[list[dict[str, Any]], Any, dict[str, Any], set[Any]]:
    """Только 10 именованных столов; безымянный динамический (#11) не показываем.

    Как в sway/hyprland: пустые неактивные столы скрыты, активный — виден всегда.
    Все окна именованных столов (кроме ueberzugpp_*) попадают в client_ws, чтобы
    новое окно на неактивном столе давало urgent; флаг is_urgent из niri — тоже.
    """
    raw = niri_json([], "--json", "workspaces")
    windows_raw = niri_json([], "--json", "windows")
    windows = (
        [win for win in windows_raw if isinstance(win, dict)]
        if isinstance(windows_raw, list)
        else []
    )

    named: list[tuple[int, dict[str, Any]]] = []
    names: dict[Any, str] = {}
    for ws in raw if isinstance(raw, list) else []:
        if not isinstance(ws, dict):
            continue
        name = str(ws.get("name") or "")
        if not name.strip():
            continue
        idx = ws.get("idx")
        named.append((idx if isinstance(idx, int) else 10**9, ws))
        names[ws.get("id")] = name
    named.sort(key=lambda item: item[0])

    client_ws: dict[str, Any] = {}
    window_count: dict[Any, int] = {}
    for win in windows:
        name = names.get(win.get("workspace_id"))
        if name is None or is_helper_window(win.get("app_id"), win.get("title")):
            continue
        wid = str(win.get("id") or "")
        if not wid:
            continue
        client_ws[wid] = name
        ws_id = win.get("workspace_id")
        window_count[ws_id] = window_count.get(ws_id, 0) + 1

    found: list[dict[str, Any]] = []
    active_id: Any = None
    backend_urgent: set[Any] = set()
    for _, ws in named:
        name = names[ws.get("id")]
        active = bool(ws.get("is_focused")) or bool(ws.get("is_active"))
        urgent = bool(ws.get("is_urgent"))
        has_windows = (
            ws.get("active_window_id") is not None or window_count.get(ws.get("id"), 0) > 0
        )
        if not (active or urgent or has_windows):
            continue
        found.append({"id": name, "name": name, "active": active, "urgent": urgent})
        if ws.get("is_focused") or (active_id is None and ws.get("is_active")):
            active_id = name
        if urgent:
            backend_urgent.add(name)
    return found[:SLOT_COUNT], active_id, client_ws, backend_urgent


def snapshot(backend: str) -> tuple[list[dict[str, Any]], Any, dict[str, Any], set[Any]]:
    """Общий снимок: ключ стола — int у hyprland, имя-строка у sway и niri."""
    if backend == "sway":
        return snapshot_sway()
    if backend == "niri":
        return snapshot_niri()
    return snapshot_hyprland()


def build_slots(
    workspaces: list[dict[str, Any]], active_id: Any, urgent_ids: set[Any]
) -> list[dict[str, Any]]:
    """Текст — имя стола дословно; активный важнее urgent."""
    slots: list[dict[str, Any]] = []
    for index in range(SLOT_COUNT):
        if index >= len(workspaces):
            slots.append(dict(EMPTY_PAYLOAD))
            continue
        ws = workspaces[index]
        ws_id = ws["id"]
        classes: list[str] = []
        if ws_id == active_id:
            classes.append("active")
        elif ws_id in urgent_ids:
            classes.append("urgent")
        slots.append({"text": str(ws.get("name") or ""), "class": classes})
    return slots


def state_payload(
    workspaces: list[dict[str, Any]],
    active_id: Any,
    previous_id: Any,
    urgent_ids: set[Any],
    backend: str,
) -> dict[str, Any]:
    """Состояние для click: backend, столы/id, активный, предыдущий, urgent, слоты."""
    urgent = sorted(urgent_ids) if backend == "hyprland" else sorted(urgent_ids, key=str)
    return {
        "backend": backend,
        "workspaces": [{"id": ws["id"], "name": str(ws.get("name") or "")} for ws in workspaces],
        "active": active_id,
        "previous": previous_id,
        "urgent": urgent,
        "slots": {
            str(index): workspaces[index]["id"] if index < len(workspaces) else None
            for index in range(SLOT_COUNT)
        },
    }


def refresh_once(
    store: "Store",
    known: set[str],
    urgent: set[Any],
    pending: set[str],
    navigation: dict[str, Any],
    notify: Callable[[], None],
    *,
    seed: bool = False,
    published: dict[str, Any] | None = None,
    backend: str = "hyprland",
) -> None:
    """Снимок, urgent/навигация; запись и сигнал только при изменении видимого состояния."""
    workspaces, active_id, client_ws, backend_urgent = snapshot(backend)
    existing = {ws["id"] for ws in workspaces}
    current = set(client_ws)

    if seed:
        # Стартовые окна уже на своих столах — не считаем их новыми/urgent.
        known.clear()
        known.update(current)
        pending.clear()
    else:
        for address in current - known:
            ws_id = client_ws.get(address)
            if ws_id is not None and ws_id != active_id and ws_id in existing:
                urgent.add(ws_id)
        known.clear()
        known.update(current)
        for address in pending:
            ws_id = client_ws.get(address)
            if ws_id is not None and ws_id != active_id and ws_id in existing:
                urgent.add(ws_id)
        pending.clear()

    # У sway urgent — источник истины в JSON (флаг может сброситься), поэтому
    # заменяем множество целиком; у hyprland backend_urgent пусто, логика та же.
    if backend == "sway":
        urgent.clear()
    urgent.update(backend_urgent)
    if active_id in urgent:
        urgent.discard(active_id)
    urgent.intersection_update(existing)

    # Предыдущий стол запоминаем только при реальной смене активного.
    last = navigation["active"]
    if active_id is not None and active_id != last:
        if last is not None and last != active_id:
            navigation["previous"] = last
        navigation["active"] = active_id

    previous = navigation["previous"]
    if previous is not None and previous not in existing:
        navigation["previous"] = None
        previous = None

    state = state_payload(workspaces, active_id, previous, urgent, backend)
    slots = build_slots(workspaces, active_id, urgent)
    unchanged = (
        not seed
        and published is not None
        and published.get("state") == state
        and published.get("slots") == slots
    )
    if unchanged:
        return  # видимое состояние то же: не пишем и не дёргаем Waybar

    store.write("state.json", state)
    for index, slot in enumerate(slots):
        store.write(f"slot-{index}.json", slot)
    if published is not None:
        published["state"] = state
        published["slots"] = slots
    if not seed:
        notify()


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
            return cls(Path(runtime) / "waybar-wsbar")
        cache = os.environ.get("XDG_CACHE_HOME") or str(Path.home() / ".cache")
        return cls(Path(cache) / "waybar-wsbar")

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
        """Записать PID наблюдателя (маркер готовности)."""
        self.write_raw("watch.pid", str(pid))

    def remove_pid(self) -> None:
        """Удалить PID-файл при завершении."""
        try:
            self.path("watch.pid").unlink(missing_ok=True)
        except (RuntimeError, OSError):
            pass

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

    def cleanup(self) -> None:
        """Удалить слоты, state, pid и lock при EOF/сигнале."""
        names = [f"slot-{i}.json" for i in range(SLOT_COUNT)]
        names += ["state.json", "watch.pid", "watch.lock"]
        for name in names:
            try:
                self.path(name).unlink(missing_ok=True)
            except (RuntimeError, OSError):
                pass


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


def wait_for_handlers(
    pid: int, signals: list[int], timeout: float = 1.0, step: float = 0.02
) -> bool:
    """Ждать до ~1 с установки всех обработчиков signals у pid; исчезновение -> False.

    Свежий Waybar держит SigCgt=0 первые ~150 мс: +11/+10 с действием по
    умолчанию убили бы его до установки обработчиков (лог 0 байт).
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


def signal_waybar() -> None:
    """Сигналы waybar: +11 — слоты wsbar, +10 — layout у Hyprland/Sway/Niri (8/9 — др. модули).

    Оба сигнала шлём только после установки обработчиков: ждём SigCgt до ~1 с,
    чтобы не убить только что стартовавший Waybar. Порядок — [11, 10].
    """
    if os.environ.get("WSBAR_NO_SIGNAL"):
        return  # тестовый хук: не трогать Waybar
    signals = [WAYBAR_SIGNAL]
    if select_backend() in ("hyprland", "sway", "niri"):
        signals.append(WAYBAR_LAYOUT_SIGNAL)  # иконка стола обновляется сразу
    for entry in Path("/proc").iterdir():
        if not entry.name.isdigit():
            continue
        try:
            if (entry / "comm").read_text(encoding="utf-8").strip() != "waybar":
                continue
        except (OSError, UnicodeError):
            continue
        pid = int(entry.name)
        if not wait_for_handlers(pid, signals):
            continue  # процесс исчез или обработчики так и не появились
        for sig in signals:
            try:
                os.kill(pid, sig)
            except (ProcessLookupError, PermissionError):
                break  # процесс исчез: следующий сигнал уже не нужен


# --- Поток socket2 ------------------------------------------------------------


def open_events() -> socket.socket | None:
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


class EventStream:
    """Буфер строк socket2, select с таймаутом, debounce, корректный EOF."""

    def __init__(self, sock: socket.socket) -> None:
        """Создать поток событий socket2 с буфером."""
        self.sock = sock
        self.buffer = b""

    def events(self, should_stop: Callable[[], bool]) -> Iterator[str]:
        """Читать EVENT>>DATA; EOF/обрыв -> конец итератора (очистка в watcher)."""
        while not should_stop():
            try:
                ready, _, _ = select.select([self.sock], [], [], 0.2)
            except (OSError, ValueError):
                return
            if should_stop():
                return
            if not ready:
                continue
            try:
                chunk = self.sock.recv(65536)
            except (OSError, TimeoutError):
                return
            if not chunk:
                return  # Hyprland вышел — аналог EOF swaymsg
            self.buffer += chunk
            while b"\n" in self.buffer:
                raw, self.buffer = self.buffer.split(b"\n", 1)
                line = raw.decode("utf-8", "replace").strip()
                if line.split(">>", 1)[0] in HYPR_EVENTS:
                    yield line

    def debounce(self, seconds: float, should_stop: Callable[[], bool]) -> None:
        """Слить пачку событий за seconds, прерваться по сигналу/EOF."""
        deadline = time.monotonic() + seconds
        while not should_stop() and time.monotonic() < deadline:
            try:
                ready, _, _ = select.select(
                    [self.sock], [], [], max(0.0, deadline - time.monotonic())
                )
            except (OSError, ValueError):
                return
            if should_stop():
                return
            if not ready:
                continue
            try:
                if not self.sock.recv(65536):
                    return
            except (OSError, TimeoutError):
                return

    def close(self) -> None:
        """Закрыть сокет подписки."""
        try:
            self.sock.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass
        try:
            self.sock.close()
        except OSError:
            pass


class SwayStream:
    """Подписка sway: JSON-строки событий, select/flag, debounce, EOF/-cleanup."""

    def __init__(self, proc: subprocess.Popen[bytes]) -> None:
        """Создать поток событий sway/niri с буфером."""
        self.proc = proc
        self.buffer = b""

    def events(self, should_stop: Callable[[], bool]) -> Iterator[str]:
        """Читать JSON-события workspace; EOF/обрыв -> конец итератора."""
        if self.proc.stdout is None:
            return
        fd = self.proc.stdout.fileno()
        while not should_stop():
            try:
                ready, _, _ = select.select([fd], [], [], 0.2)
            except (OSError, ValueError):
                return
            if should_stop():
                return
            if not ready:
                continue
            chunk = os.read(fd, 65536)
            if not chunk:
                return  # swaymsg вышел — cleanup в watch_session
            self.buffer += chunk
            while b"\n" in self.buffer:
                raw, self.buffer = self.buffer.split(b"\n", 1)
                line = raw.decode("utf-8", "replace").strip()
                if line:
                    yield line

    def debounce(self, seconds: float, should_stop: Callable[[], bool]) -> None:
        """Слить пачку событий за seconds, прерваться по сигналу/EOF."""
        if self.proc.stdout is None:
            return
        fd = self.proc.stdout.fileno()
        deadline = time.monotonic() + seconds
        while not should_stop() and time.monotonic() < deadline:
            try:
                ready, _, _ = select.select([fd], [], [], max(0.0, deadline - time.monotonic()))
            except (OSError, ValueError):
                return
            if should_stop():
                return
            if not ready:
                continue
            try:
                if not os.read(fd, 65536):
                    return
            except OSError:
                return

    def close(self) -> None:
        """Завершить подписчика и закрыть pipe."""
        if self.proc.poll() is None:
            self.proc.terminate()
            try:
                self.proc.wait(timeout=0.5)
            except subprocess.TimeoutExpired:
                self.proc.kill()
                self.proc.wait(timeout=1)
        else:
            self.proc.wait()
        if self.proc.stdout is not None:
            self.proc.stdout.close()


def open_sway_events() -> SwayStream | None:
    """Подписка swaymsg -t subscribe -m '["workspace"]' ДО первого снимка."""
    try:
        proc = subprocess.Popen(
            ["swaymsg", "-t", "subscribe", "-m", json.dumps(["workspace"])],
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
        )
    except OSError:
        return None
    return SwayStream(proc)


def open_niri_events() -> SwayStream | None:
    """Подписка `niri msg --json event-stream` ДО первого снимка."""
    try:
        proc = subprocess.Popen(
            ["niri", "msg", "--json", "event-stream"],
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            stdin=subprocess.DEVNULL,
        )
    except OSError:
        return None
    return SwayStream(proc)


# --- Наблюдатель и CLI -------------------------------------------------------


def watch_session(
    store: Store,
    events: Iterator[str],
    should_stop: Callable[[], bool],
    debounce: Callable[[], None],
    notify: Callable[[], None],
    *,
    backend: str = "hyprland",
) -> int:
    """Сеанс наблюдателя: снимок, события с debounce, очистка на выходе."""
    store.prepare()
    lock_fd = store.acquire_lock()
    if lock_fd is None:
        return 0  # другой watcher уже работает
    known: set[str] = set()
    urgent: set[Any] = set()
    pending: set[str] = set()
    navigation: dict[str, Any] = {"active": None, "previous": None}
    published: dict[str, Any] = {}  # последняя выложенная пара state + слоты
    try:
        refresh_once(
            store,
            known,
            urgent,
            pending,
            navigation,
            notify,
            seed=True,
            published=published,
            backend=backend,
        )
        # PID — маркер готовности: слоты и state записаны до старта Waybar.
        store.write_pid(os.getpid())
        for line in events:
            if should_stop():
                break
            if not isinstance(line, str) or not line.strip():
                continue
            name, _, data = line.partition(">>")
            if name == "urgent":
                address = normalize_address(data.split(",", 1)[0])
                if address:
                    pending.add(address)
            debounce()
            try:
                refresh_once(
                    store,
                    known,
                    urgent,
                    pending,
                    navigation,
                    notify,
                    published=published,
                    backend=backend,
                )
            except Exception as exc:  # noqa: BLE001 — сбои бэкенда не роняют daemon
                print(f"wsbar: ошибка обновления: {exc}", file=sys.stderr)
                time.sleep(0.1)  # без busy loop
    finally:
        for action in (store.remove_pid, store.cleanup, notify, lambda: os.close(lock_fd)):
            try:
                action()
            except Exception as exc:  # noqa: BLE001 — очистка не должна падать
                print(f"wsbar: ошибка очистки: {exc}", file=sys.stderr)
    return 0


def run_watch() -> int:
    """watch: подписка ДО снимка; SIGTERM/SIGINT выходят через flag + select."""
    backend = select_backend()
    store = Store.default()
    flag = [False]

    def on_stop(*_: object) -> None:
        """Отметить сигнал: select вернётся не позже чем через 0.2 с."""
        flag[0] = True

    old_term = signal.signal(signal.SIGTERM, on_stop)
    old_int = signal.signal(signal.SIGINT, on_stop)
    stop = lambda: flag[0]
    cleanup: Callable[[], None] = lambda: None
    try:
        if backend == "niri":
            niri = open_niri_events()
            if niri is None:
                print("wsbar: не удалось подписаться на niri event-stream", file=sys.stderr)
                return 1
            cleanup = niri.close
            events = niri.events(stop)
            debounce = lambda: niri.debounce(DEBOUNCE_SECONDS, stop)
        elif backend == "sway":
            sway = open_sway_events()
            if sway is None:
                print("wsbar: не удалось подписаться на swaymsg", file=sys.stderr)
                return 1
            cleanup = sway.close
            events = sway.events(stop)
            debounce = lambda: sway.debounce(DEBOUNCE_SECONDS, stop)
        else:
            sock = open_events()
            if sock is None:
                print("wsbar: не удалось открыть подписку socket2", file=sys.stderr)
                return 1
            stream = EventStream(sock)
            cleanup = stream.close
            events = stream.events(stop)
            debounce = lambda: stream.debounce(DEBOUNCE_SECONDS, stop)
        return watch_session(store, events, stop, debounce, signal_waybar, backend=backend)
    finally:
        signal.signal(signal.SIGTERM, old_term)
        signal.signal(signal.SIGINT, old_int)
        cleanup()


def valid_payload(data: Any) -> bool:
    """Проверить JSON-нагрузку слота перед выдачей Waybar."""
    return (
        isinstance(data, dict)
        and isinstance(data.get("text"), str)
        and isinstance(data.get("class"), list)
        and all(isinstance(c, str) for c in data["class"])
    )


def cmd_render(index: int, store: Store | None = None) -> dict[str, Any]:
    """Слот для Waybar; отсутствие/битый файл -> пустой JSON."""
    store = store or Store.default()
    data = store.read(f"slot-{index}.json")
    if not valid_payload(data):
        return dict(EMPTY_PAYLOAD)
    assert isinstance(data, dict)
    return {"text": data["text"], "class": data["class"]}


def cmd_click(index: int, store: Store | None = None) -> bool:
    """Клик: активный стол -> предыдущий, неактивный -> свой; пустой -> no-op."""
    store = store or Store.default()
    state = store.read("state.json")
    if not isinstance(state, dict):
        return False
    backend = state.get("backend")
    if backend not in ("sway", "hyprland", "niri"):  # старый state без backend
        backend = "hyprland" if isinstance(state.get("active"), int) else "sway"
    slots = state.get("slots")
    target = slots.get(str(index)) if isinstance(slots, dict) else None
    if not isinstance(target, (int, str)) or not str(target):
        return False
    if backend == "hyprland" and (not isinstance(target, int) or target <= 0):
        return False
    if backend == "niri" and not isinstance(target, str):  # niri — имя стола
        return False
    if target == state.get("active"):
        previous = state.get("previous")
        workspaces = state.get("workspaces")
        valid = (
            {ws["id"] for ws in workspaces if isinstance(ws, dict)}
            if isinstance(workspaces, list)
            else set()
        )
        if not isinstance(previous, (int, str)) or previous not in valid:
            return False
        target = previous
    if backend == "sway":
        name = str(target)
        escaped = name.replace("\\", "\\\\").replace('"', '\\"')
        # Флаг относится к команде workspace: всё сообщение — один аргумент
        # swaymsg, иначе getopt сочтёт --no-auto-back-and-forth своим option.
        call_sway(f'workspace --no-auto-back-and-forth "{escaped}"')
    elif backend == "niri":
        call_niri("action", "focus-workspace", str(target))
    else:
        call_hyprctl("dispatch", f"hl.dsp.focus({{ workspace = {target} }})")
    return True


def main(argv: list[str]) -> int:
    """CLI watch/render/click; неверные аргументы -> код 2, stderr."""
    usage = "использование: wsbar.py watch | render N (0..9) | click N (0..9)"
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
        if command == "render":
            print(json.dumps(dict(EMPTY_PAYLOAD), ensure_ascii=False))
        return 0  # click 99 / render 99 — мягкий no-op
    if command == "render":
        print(json.dumps(cmd_render(index), ensure_ascii=False))
    else:
        cmd_click(index)
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1:]))
    except Exception as exc:  # noqa: BLE001 — stdout только JSON, без traceback
        print(f"wsbar: {exc}", file=sys.stderr)
        sys.exit(1)
