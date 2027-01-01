"""Транспорт Niri IPC, ctl-сокет и файловое хранилище вотчера."""

from __future__ import annotations

import contextlib
import fcntl
import glob
import json
import math
import os
import selectors
import socket
import stat
import sys
import time
from collections import deque
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Any

import layout_model as lm
import layout_proto as proto

BACKOFF = (0.5, 1.0, 2.0, 5.0)
CTL_TIMEOUT = 2.0
INFLIGHT_TIMEOUT = 1.0
# Маркер каскада (пишет wm-floating.sh toggle-all через wm_floating).
CASCADE_MARKER = "cascade.marker"
CASCADE_MARKER_TTL = 5.0
# Ack фазы каскада: вотчер публикует завершение проигрывания буфера для CLI.
CASCADE_ACK = "cascade.ack"
# Таймаут одной control-заявки по её типу (LoadConfigFile/Outputs длиннее действий).
TIMEOUTS = {"action": 1.0, "focus": 1.0, "config": 3.0, "outputs": 2.0}


def log(message: str) -> None:
    """Выписать сообщение вотчера в stderr."""
    print(f"layout-watch: {message}", file=sys.stderr, flush=True)


def _mtime_or_zero(path: str) -> float:
    """mtime сокета; 0, если файл исчез или недоступен."""
    try:
        return os.path.getmtime(path)
    except OSError:
        return 0.0


class NiriIPC:
    """Два неблокирующих сокета; control — lock-step, одна заявка в полёте."""

    def __init__(self, path: str, model: lm.LayoutModel) -> None:
        """Подготовить сокеты, очередь заявок и счётчики повторов."""
        self.path = path
        self.model = model
        self.event: socket.socket | None = None
        self.control: socket.socket | None = None
        self.evbuf = b""
        self.cbuf = b""
        self.queue: deque[tuple[int, bytes, str, int]] = deque()
        self.inflight: tuple[int, str, float, int] | None = None
        self.sending = b""
        self.sent = 0
        self.retry_at = 0.0
        self.outputs_retry_at = 0.0
        self.outputs_attempt = 0
        self.attempt = 0
        self.logs: list[str] = []
        self.config_reply: tuple[int, bool] | None = None
        # Обратный вызов при Err/обрыве действий каскада (токен = -id окна).
        self.on_cascade_error: Callable[[int], None] | None = None

    @staticmethod
    def resolve() -> str | None:
        """Найти живой сокет Niri по env и /run/user."""
        base = os.environ.get("XDG_RUNTIME_DIR")
        candidates: list[str] = []
        seen: set[str] = set()

        def add(path: str | None) -> None:
            if path and path not in seen:
                seen.add(path)
                candidates.append(path)

        add(os.environ.get("NIRI_SOCKET"))
        for directory in (base, f"/run/user/{os.getuid()}"):
            if not directory:
                continue
            try:
                matches = glob.glob(f"{directory}/niri.wayland-*.sock")
            except OSError:
                continue
            for path in sorted(matches, key=_mtime_or_zero, reverse=True):
                add(path)
        for path in candidates:
            if not path:
                continue
            probe = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            try:
                probe.settimeout(0.5)
                probe.connect(path)
                probe.close()
                return path
            except OSError:
                probe.close()
        return None

    def _reply(
        self, sock: socket.socket, request: bytes, event: bool = False
    ) -> dict[str, Any] | None:
        """Отправить запрос и прочитать одну JSON-строку ответа."""
        sock.sendall(request)
        buf = self.evbuf if event else b""
        while b"\n" not in buf:
            chunk = sock.recv(65536)
            if not chunk:
                return None
            buf += chunk
        line, rest = buf.split(b"\n", 1)
        if event:
            self.evbuf = rest
        try:
            value = json.loads(line)
        except ValueError:
            return None
        return value if isinstance(value, dict) else None

    def connect(self) -> dict[str, tuple[float, float]]:
        """Подключить event/control сокеты и вернуть Outputs."""
        self.config_reply = None
        try:
            self.event = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            self.event.settimeout(2.0)
            self.event.connect(self.path)
            reply = self._reply(self.event, b'"EventStream"\n', event=True)
            if not reply or "Ok" not in reply:
                raise OSError("EventStream refused")
            self.event.setblocking(False)
            self.control = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            self.control.settimeout(2.0)
            self.control.connect(self.path)
            reply = self._reply(self.control, b'"Outputs"\n')
            outputs = proto.outputs_from_reply(reply)
            if outputs is None:
                raise OSError("invalid initial Outputs reply")
        except OSError:
            self.close()
            raise
        self.control.setblocking(False)
        self.queue.clear()
        self.inflight = None
        self.sending = b""
        self.retry_at = self.outputs_retry_at = 0.0
        self.attempt = self.outputs_attempt = 0
        return outputs

    def _sync(self, selector: selectors.DefaultSelector) -> None:
        """Синхронизировать WRITE-интерес control с очередью."""
        if self.control is None:
            return
        want = selectors.EVENT_READ
        if self.sending or (self.inflight is None and self.queue):
            want |= selectors.EVENT_WRITE
        selector.modify(self.control, want, "control")

    def enqueue(
        self, token: int, action: Any, kind: str, ws: int, selector: selectors.DefaultSelector
    ) -> None:
        """Поставить действие в очередь и обновить интерес селектора."""
        payload = (json.dumps(action, separators=(",", ":")) + "\n").encode()
        self.queue.append((token, payload, kind, ws))
        self._sync(selector)

    def drop_ws(self, ws: int, selector: selectors.DefaultSelector) -> set[int]:
        """Убрать очередные действия стола и снять WRITE-интерес, если очередь пуста."""
        tokens = {item[0] for item in self.queue if item[2] == "action" and item[3] == ws}
        self.queue = deque(
            item for item in self.queue if not (item[2] == "action" and item[3] == ws)
        )
        self._sync(selector)
        return tokens

    def drop_cascade(
        self,
        selector: selectors.DefaultSelector | None = None,
        *,
        ws: int | None = None,
        wid: int | None = None,
        token: int | None = None,
    ) -> None:
        """Убрать очередные cascade-действия по ws/wid/токену, не трогая action."""
        target = -wid if wid is not None else token
        self.queue = deque(
            item
            for item in self.queue
            if not (
                item[2] == "cascade"
                and (ws is None or item[3] == ws)
                and (target is None or item[0] == target)
            )
        )
        if selector is not None and self.control is not None:
            self._sync(selector)

    def inflight_tokens(self, ws: int | None = None) -> set[int]:
        """Токен текущей заявки, опционально только для стола ws."""
        if self.inflight is None:
            return set()
        if ws is not None and self.inflight[3] != ws:
            return set()
        return {self.inflight[0]}

    def wants_outputs(self, now: float) -> bool:
        """Нужно ли запросить Outputs сейчас или запланирован повтор."""
        if self.inflight is not None and self.inflight[1] == "outputs":
            return True
        if any(kind == "outputs" for _, _, kind, _ in self.queue):
            return True
        return now < self.outputs_retry_at

    def event_lines(self) -> list[bytes]:
        """Прочитать полные строки событий из event-сокета."""
        if self.event is None:
            raise OSError("no event socket")
        while b"\n" not in self.evbuf:
            try:
                chunk = self.event.recv(65536)
            except (BlockingIOError, InterruptedError):
                return []
            if not chunk:
                raise OSError("event stream EOF")
            self.evbuf += chunk
        lines: list[bytes] = []
        while b"\n" in self.evbuf:
            line, self.evbuf = self.evbuf.split(b"\n", 1)
            if line.strip():
                lines.append(line)
        return lines

    def control_ready(self, selector: selectors.DefaultSelector, now: float) -> None:
        """Обслужить control: реконнект, отправку и разбор ответов."""
        if self.control is None:
            if now < self.retry_at:
                return
            try:
                self.control = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
                self.control.settimeout(0.2)
                self.control.connect(self.path)
                self.control.setblocking(False)
                self.cbuf = b""
                self.attempt = 0
                self.retry_at = 0.0
                selector.register(self.control, selectors.EVENT_READ, "control")
                self._sync(selector)
                self.model.reconcile(now)
            except OSError as exc:
                if self.control is not None:
                    self.control.close()
                self.control = None
                self._backoff(now)
                self.logs.append(f"control reconnect: {exc}")
            return
        if self.inflight and now >= self.inflight[2]:
            self._transport_error(selector, OSError("control timeout"))
            return
        if not self.inflight and self.queue:
            token, payload, kind, ws = self.queue.popleft()
            limit = TIMEOUTS.get(kind, INFLIGHT_TIMEOUT)
            self.inflight = (token, kind, now + limit, ws)
            self.sending = payload
            self.sent = 0
        if self.inflight and self.sending:
            try:
                self.sent += self.control.send(self.sending[self.sent :])
            except (BlockingIOError, InterruptedError):
                pass
            except OSError as exc:
                self._transport_error(selector, exc)
                return
            if self.sent >= len(self.sending):
                self.sending = b""
                self._sync(selector)  # EVENT_WRITE больше не нужен
        try:
            chunk = self.control.recv(65536)
        except (BlockingIOError, InterruptedError):
            chunk = None
        except OSError as exc:
            self._transport_error(selector, exc)
            return
        if chunk == b"":
            self._transport_error(selector, OSError("control EOF"))
            return
        if chunk:
            self.cbuf += chunk
        while b"\n" in self.cbuf:
            line, self.cbuf = self.cbuf.split(b"\n", 1)
            self._reply_line(line, now, selector)

    def _reply_line(self, line: bytes, now: float, selector: selectors.DefaultSelector) -> None:
        """Разобрать ответ control и применить его к модели."""
        token, kind, _, _ = self.inflight or (-1, "", 0.0, 0)
        self.inflight = None
        self.sending = b""
        try:
            reply = json.loads(line)
        except ValueError:
            reply = {"Err": "bad reply"}
        if not isinstance(reply, dict):
            reply = {"Err": "bad reply"}
        if "Err" in reply:
            if kind == "action":
                self.model.fail_action(token)
                self.logs.append(f"action Err token={token}: {reply['Err']}")
            elif kind == "config":
                self.config_reply = (token, False)
                # best-effort: файл всё равно перечитает watcher конфига Niri.
                self.logs.append(f"config reload Err: {reply['Err']}; ignored")
            elif kind == "focus":
                self.logs.append(f"focus action Err: {reply['Err']}; ignored")
            elif kind == "cascade":
                self.drop_cascade(token=token)
                self.logs.append(f"cascade action Err wid={-token}: {reply['Err']}")
                if self.on_cascade_error is not None:
                    self.on_cascade_error(-token)
            else:
                self.model.mark_outputs_dirty()
                delay = BACKOFF[min(self.outputs_attempt, len(BACKOFF) - 1)]
                self.outputs_attempt += 1
                self.outputs_retry_at = now + delay
                self.logs.append(f"Outputs Err: {reply['Err']}; retry in {delay}")
            self._sync(selector)
            return
        if kind == "config":
            self.config_reply = (token, True)
            self.logs.append("config reload ok")
        elif kind == "focus":
            self.logs.append("focus action ok")
        if kind == "outputs":
            outputs = proto.outputs_from_reply(reply)
            if outputs is None:
                self.model.mark_outputs_dirty()
                self.outputs_retry_at = now + BACKOFF[min(self.outputs_attempt, len(BACKOFF) - 1)]
                self.outputs_attempt += 1
                self.logs.append("Outputs invalid; retrying")
            else:
                self.outputs_attempt = 0
                self.outputs_retry_at = 0.0
                self.model.set_outputs(outputs, now)
        self._sync(selector)

    def _transport_error(self, selector: selectors.DefaultSelector, exc: OSError) -> None:
        """Обработать ошибку транспорта: сброс стола, config_reply и реконнект."""
        if self.inflight:
            token, kind, _, ws = self.inflight
            if kind == "action":
                dropped = self.drop_ws(ws, selector)
                dropped.add(token)
                self.model.recover_ws(ws, dropped)
            elif kind == "config":
                self.config_reply = (token, False)
            elif kind == "cascade":
                self.drop_cascade(token=token)
                if self.on_cascade_error is not None:
                    self.on_cascade_error(-token)
            self.logs.append(f"control transport error token={token}: {exc}")
        else:
            self.logs.append(f"control transport error: {exc}")
        if self.control is not None:
            try:
                selector.unregister(self.control)
            except (KeyError, ValueError):
                pass
            self.control.close()
            self.control = None
        self.inflight = None
        self.sending = b""
        self.cbuf = b""
        self._backoff(time.monotonic())

    def _backoff(self, now: float) -> None:
        """Запланировать повтор с задержкой из BACKOFF."""
        delay = BACKOFF[min(self.attempt, len(BACKOFF) - 1)]
        self.attempt += 1
        self.retry_at = now + delay

    def close(self, selector: selectors.DefaultSelector | None = None) -> None:
        """Закрыть сокеты и сбросить буферы."""
        for sock in (self.event, self.control):
            if sock is not None:
                if selector is not None:
                    try:
                        selector.unregister(sock)
                    except (KeyError, ValueError):
                        pass
                sock.close()
        self.event = self.control = None
        self.evbuf = self.cbuf = b""
        self.config_reply = None


class CtlClient:
    """Клиент ctl-сокета с буферами и сроком ответа."""

    def __init__(self, sock: socket.socket, deadline: float) -> None:
        """Запомнить сокет клиента и deadline."""
        self.sock = sock
        self.buf = b""
        self.out = b""
        self.deadline = deadline


class CtlServer:
    """ctl.sock: accept/чтение/ответ в общем event loop, без блокировок."""

    def __init__(self, path: str, selector: selectors.DefaultSelector) -> None:
        """Создать ctl.sock с правами 0600 и регистрацией слушателя."""
        self.path = Path(path)
        self.path.unlink(missing_ok=True)
        self.listener: socket.socket | None = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.listener.bind(path)
        os.chmod(path, 0o600)
        self.listener.listen(8)
        self.listener.setblocking(False)
        selector.register(self.listener, selectors.EVENT_READ, "ctl-listen")
        self.clients: dict[socket.socket, CtlClient] = {}
        self.retry_at = 0.0
        self.attempt = 0

    def _pause(self, selector: selectors.DefaultSelector, now: float) -> None:
        """Закрыть слушатель после серьёзной ошибки и отложить его пересоздание."""
        if self.listener is not None:
            try:
                selector.unregister(self.listener)
            except (KeyError, ValueError):
                pass
            self.listener.close()
            self.listener = None
        delay = BACKOFF[min(self.attempt, len(BACKOFF) - 1)]
        self.attempt += 1
        self.retry_at = now + delay
        log(f"ctl accept paused; retry in {delay}")

    def _reopen(self, selector: selectors.DefaultSelector, now: float) -> None:
        """Повторно создать слушатель ctl.sock после паузы."""
        listener: socket.socket | None = None
        try:
            self.path.unlink(missing_ok=True)
            listener = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            listener.bind(str(self.path))
            os.chmod(str(self.path), 0o600)
            listener.listen(8)
            listener.setblocking(False)
        except OSError as exc:
            if listener is not None:
                listener.close()
            log(f"ctl reopen failed: {exc}")
            self._pause(selector, now)
            return
        self.listener = listener
        self.attempt = 0
        self.retry_at = 0.0
        selector.register(listener, selectors.EVENT_READ, "ctl-listen")

    def accept(self, selector: selectors.DefaultSelector, now: float) -> None:
        """Принять новых клиентов и зарегистрировать их в селекторе."""
        if self.listener is None:
            return
        while True:
            try:
                sock, _ = self.listener.accept()
            except (BlockingIOError, InterruptedError):
                return
            except OSError as exc:
                log(f"ctl accept failed: {exc}")
                self._pause(selector, now)
                return
            sock.setblocking(False)
            client = CtlClient(sock, time.monotonic() + CTL_TIMEOUT)
            self.clients[sock] = client
            selector.register(sock, selectors.EVENT_READ, "ctl-client")

    def read(
        self, sock: socket.socket, selector: selectors.DefaultSelector, now: float, toggle: Any
    ) -> None:
        """Прочитать команду клиента и отправить ответ toggle."""
        client = self.clients.get(sock)
        if client is None:
            return
        try:
            chunk = sock.recv(4096)
        except (BlockingIOError, InterruptedError):
            return
        except OSError:
            self.close(sock, selector)
            return
        if not chunk:
            self.close(sock, selector)
            return
        client.buf += chunk
        if len(client.buf) > 4096 or b"\n" not in client.buf:
            return
        line = client.buf.split(b"\n", 1)[0]
        try:
            request = json.loads(line)
            cmd = request.get("cmd") if isinstance(request, dict) else None
        except ValueError:
            cmd = None
        result, error = toggle() if cmd == "toggle" else ({}, "bad command")
        reply = {"Err": error} if error else {"Ok": result}
        client.out = (json.dumps(reply, separators=(",", ":")) + "\n").encode()
        selector.modify(sock, selectors.EVENT_WRITE, "ctl-client")
        self.write(sock, selector)

    def write(self, sock: socket.socket, selector: selectors.DefaultSelector) -> None:
        """Дослать ответ клиенту и закрыть соединение."""
        client = self.clients.get(sock)
        if client is None:
            return
        try:
            sent = sock.send(client.out)
        except (BlockingIOError, InterruptedError):
            return
        except OSError:
            self.close(sock, selector)
            return
        client.out = client.out[sent:]
        if not client.out:
            self.close(sock, selector)

    def expire(self, selector: selectors.DefaultSelector, now: float) -> None:
        """Восстановить слушатель и закрыть клиентов с истёкшим deadline."""
        if self.listener is None and now >= self.retry_at:
            self._reopen(selector, now)
        for sock, client in list(self.clients.items()):
            if now >= client.deadline:
                self.close(sock, selector)

    def close(self, sock: socket.socket, selector: selectors.DefaultSelector) -> None:
        """Закрыть клиентское соединение и снять регистрацию."""
        if self.clients.pop(sock, None) is None:
            return
        try:
            selector.unregister(sock)
        except (KeyError, ValueError):
            pass
        sock.close()

    def shutdown(self, selector: selectors.DefaultSelector) -> None:
        """Закрыть всех клиентов и слушатель ctl.sock."""
        for sock in list(self.clients):
            self.close(sock, selector)
        if self.listener is not None:
            try:
                selector.unregister(self.listener)
            except (KeyError, ValueError):
                pass
            self.listener.close()
            self.listener = None


class Store:
    """runtime-dir 0700, файлы 0600; modes.json переживает рестарт."""

    def __init__(self) -> None:
        """Подготовить рабочий каталог 0700 для файлов вотчера."""
        candidate = os.environ.get("XDG_RUNTIME_DIR")
        if candidate and os.path.isabs(candidate):
            base = Path(candidate)
        else:
            # Относительный XDG_RUNTIME_DIR невалиден: тот же фолбэк, что в wm_floating.
            base = Path(os.environ.get("XDG_CACHE_HOME") or os.path.expanduser("~/.cache"))
        self.dir = base / "niri-layout-watch"
        self.dir.mkdir(mode=0o700, parents=True, exist_ok=True)
        info = self.dir.lstat()
        if (
            not stat.S_ISDIR(info.st_mode)
            or info.st_uid != os.getuid()
            or stat.S_IMODE(info.st_mode) & 0o077
        ):
            raise OSError(f"unsafe runtime directory: {self.dir}")
        try:
            os.chmod(self.dir, 0o700)
        except OSError:
            pass

    def path(self, name: str) -> Path:
        """Путь к файлу хранилища по имени."""
        return self.dir / name

    def lock(self) -> int | None:
        """Захватить watch.lock без ожидания; вернуть fd или None."""
        fd = os.open(self.path("watch.lock"), os.O_CREAT | os.O_RDWR, 0o600)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            os.close(fd)
            return None
        return fd

    def stale(self) -> None:
        """Удалить устаревшие state.json, watch.pid и ctl.sock."""
        for name in ("state.json", "watch.pid", "ctl.sock"):
            try:
                self.path(name).unlink(missing_ok=True)
            except OSError:
                pass

    def write(self, name: str, data: str) -> bool:
        """Атомарно записать файл с правами 0600; False при ошибке I/O."""
        tmp = self.path(f"{name}.tmp")
        try:
            with open(tmp, "w", encoding="utf-8") as handle:
                os.fchmod(handle.fileno(), 0o600)
                handle.write(data)
            os.replace(tmp, self.path(name))
        except OSError as exc:
            try:
                tmp.unlink(missing_ok=True)
            except OSError:
                pass
            log(f"write {name} failed: {exc}")
            return False
        return True

    def read(self, name: str) -> Any:
        """Прочитать JSON файла или None при ошибке."""
        try:
            return json.loads(self.path(name).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None

    def load_modes(self) -> dict[str, str]:
        """Загрузить персистентные режимы из modes.json."""
        return proto.parse_modes(self.read("modes.json"))

    def save_modes(self, modes: dict[str, str]) -> bool:
        """Сохранить режимы в modes.json в отсортированном виде."""
        return self.write(
            "modes.json",
            json.dumps(
                {"version": 1, "modes": dict(sorted(modes.items()))},
                separators=(",", ":"),
            ),
        )

    def write_state(self, model: lm.LayoutModel, pid: int) -> bool:
        """Записать state.json с PID вотчера."""
        data = model.dump()
        data["pid"] = pid
        return self.write("state.json", json.dumps(data, separators=(",", ":")))

    def write_pid(self, pid: int) -> bool:
        """Записать текущий PID в watch.pid."""
        return self.write("watch.pid", f"{pid}\n")

    def read_pid(self) -> int | None:
        """Прочитать PID из watch.pid или None."""
        try:
            return int(self.path("watch.pid").read_text().strip())
        except (OSError, ValueError):
            return None

    def remove(self, name: str) -> None:
        """Удалить файл хранилища, если он есть."""
        try:
            self.path(name).unlink(missing_ok=True)
        except OSError:
            pass


def _cascade_marker_info(
    store_dir: str | Path, now: float | None = None
) -> tuple[bool, float | None, str | None]:
    """Проверить маркер каскада: (активен, срок, id фазы)."""
    path = Path(store_dir) / CASCADE_MARKER
    try:
        info = path.lstat()
    except OSError:
        return False, None, None
    if (
        not stat.S_ISREG(info.st_mode)
        or info.st_uid != os.getuid()
        or stat.S_IMODE(info.st_mode) & 0o077
    ):
        return False, None, None
    current = time.time() if now is None else now
    cap = info.st_mtime + CASCADE_MARKER_TTL
    if current >= cap:
        return False, None, None
    expires: float | None = None
    phase: str | None = None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        data = None
    if isinstance(data, Mapping):
        pid = data.get("pid")
        if isinstance(pid, int) and not isinstance(pid, bool) and pid > 0:
            try:
                os.kill(pid, 0)
            except OSError:
                # Мёрткий процесс не снял маркер при аварийном завершении.
                with contextlib.suppress(OSError):
                    path.unlink(missing_ok=True)
                return False, None, None
        raw_id = data.get("id")
        if isinstance(raw_id, str) and raw_id:
            phase = raw_id
        try:
            raw = float(data["expires"])
            if math.isfinite(raw):
                expires = raw
        except (TypeError, ValueError, KeyError):
            pass
    deadline = min(expires, cap) if expires is not None else cap
    if not current < deadline:
        return False, None, None
    # Для маркеров без id отличаем фазы по inode+mtime атомарной замены.
    return True, deadline, phase or f"{info.st_ino}:{info.st_mtime_ns}"


def cascade_marker_active(store_dir: str | Path, now: float | None = None) -> bool:
    """Активен ли маркер каскада: приватный файл, живой pid, срок не истёк."""
    return _cascade_marker_info(store_dir, now)[0]


def cascade_marker_deadline(store_dir: str | Path, now: float | None = None) -> float | None:
    """Ограниченный срок действия активного маркера (стенное время)."""
    active, deadline, _ = _cascade_marker_info(store_dir, now)
    return deadline if active else None


def cascade_marker_remaining(store_dir: str | Path) -> float | None:
    """Секунды до снятия/истечения маркера (от текущего стенного времени)."""
    active, deadline, _ = _cascade_marker_info(store_dir)
    if not active or deadline is None:
        return None
    return max(0.0, deadline - time.time())


def cascade_marker_phase(
    store_dir: str | Path, now: float | None = None
) -> tuple[bool, str | None]:
    """Активность маркера и уникальный id его фазы (None, если неактивен)."""
    active, _, phase = _cascade_marker_info(store_dir, now)
    return active, phase if active else None


class GapsFile:
    """Атомарная публикация сгенерированного workspaces.kdl (права 0644)."""

    def __init__(self, path: str | Path) -> None:
        """Запомнить путь и последнюю записанную версию содержимого."""
        self.path = Path(path)
        self.written: str | None = None

    def write(self, content: str) -> bool:
        """Записать только при изменении; True, если файл обновлён."""
        if content == self.written:
            return False
        tmp = self.path.with_name(self.path.name + ".tmp")
        try:
            existing = self.path.read_text(encoding="utf-8")
        except (OSError, UnicodeError):
            existing = None
        if existing == content:
            self.written = content
            return False
        try:
            with open(tmp, "w", encoding="utf-8") as handle:
                os.fchmod(handle.fileno(), 0o644)
                handle.write(content)
            os.replace(tmp, self.path)
        except OSError as exc:
            try:
                tmp.unlink(missing_ok=True)
            except OSError:
                pass
            log(f"gaps write failed: {exc}")
            return False
        self.written = content
        return True
