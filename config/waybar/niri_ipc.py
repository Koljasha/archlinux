"""Прямой доступ к Niri через Unix-сокет NIRI_SOCKET.

Короткие запросы (Workspaces/Windows) и поток событий EventStream идут без
дочерних процессов `niri msg`. Только стандартная библиотека; при ошибке
сокета вызывающие переходят на фолбэк `niri msg --json`.
"""

import json
import os
import select
import socket
import time
from collections.abc import Callable, Iterator
from typing import Any


class NiriClient:
    """Постоянное соединение для коротких запросов к Niri (лено подключается).

    Один сокет переиспользуется между запросами; при ошибке он закрывается,
    а следующий запрос подключается заново. При пустом NIRI_SOCKET запрос
    сразу возвращает None, чтобы вызывающий мог уйти в фолбэк на CLI.
    """

    def __init__(self) -> None:
        """Создать клиента без сокета: подключение произойдёт при первом запросе."""
        self.sock: socket.socket | None = None
        self.buffer = b""

    def close(self) -> None:
        """Закрыть соединение и сбросить буфер ответа."""
        if self.sock is not None:
            try:
                self.sock.close()
            except OSError:
                pass
            self.sock = None
        self.buffer = b""

    def request(self, command: str, timeout: float = 1.0) -> Any | None:
        """Отправить команду и вернуть поле Ok ответа; None при ошибке/Err."""
        path = os.environ.get("NIRI_SOCKET", "").strip()
        if not path:
            return None
        try:
            if self.sock is None:
                self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
                self.sock.settimeout(timeout)
                self.sock.connect(path)
                self.buffer = b""
            self.sock.sendall(f'"{command}"\n'.encode())
            while b"\n" not in self.buffer:
                chunk = self.sock.recv(65536)
                if not chunk:
                    raise OSError("niri: конец потока ответа")
                self.buffer += chunk
            line, self.buffer = self.buffer.split(b"\n", 1)
            reply = json.loads(line)
        except (OSError, ValueError):
            self.close()
            return None
        if not isinstance(reply, dict) or "Err" in reply:
            return None
        return reply.get("Ok")


class NiriStream:
    """Поток событий Niri: буфер строк, select с таймаутом, debounce, EOF.

    События нужны только как триггер обновления: одна пачка recv даёт один
    триггер, а при debounce байты просто сливаются — снимок всё равно полный.
    """

    def __init__(self, sock: socket.socket, buffer: bytes = b"") -> None:
        """Создать поток поверх сокета EventStream с остатком буфера handshake."""
        self.sock = sock
        self.buffer = buffer

    def _drain(self) -> bool:
        """Слить полные строки буфера, оставить хвост; есть ли непустая строка."""
        found = False
        while b"\n" in self.buffer:
            raw, self.buffer = self.buffer.split(b"\n", 1)
            if raw.strip():
                found = True
        return found

    def events(self, should_stop: Callable[[], bool]) -> Iterator[str]:
        """Один триггер на пачку recv: содержимое событий при снимке не нужно."""
        if not should_stop() and self._drain():
            yield "event"  # остаток handshake отработаем так же, как пачку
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
                return
            self.buffer += chunk
            if self._drain():
                yield "event"  # одна пачка = один debounce + один снимок

    def debounce(self, seconds: float, should_stop: Callable[[], bool]) -> None:
        """Слить пачку событий за seconds; сигнал/EOF/ошибка -> возврат."""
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
        """Закрыть сокет подписки (shutdown — лучшее усилие)."""
        try:
            self.sock.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass
        try:
            self.sock.close()
        except OSError:
            pass


def open_niri_stream() -> NiriStream | None:
    """Подписаться на EventStream Niri; None при пустом env/сбое handshake."""
    path = os.environ.get("NIRI_SOCKET", "").strip()
    if not path:
        return None
    sock: socket.socket | None = None
    try:
        sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        sock.settimeout(2.0)
        sock.connect(path)
        sock.sendall(b'"EventStream"\n')
        data = b""
        while b"\n" not in data:
            chunk = sock.recv(65536)
            if not chunk:
                raise OSError("niri: конец потока при handshake")
            data += chunk
        line, rest = data.split(b"\n", 1)
        reply = json.loads(line)
        if not isinstance(reply, dict) or "Err" in reply or "Ok" not in reply:
            raise OSError("niri: ошибка подписки EventStream")
        sock.settimeout(None)
        return NiriStream(sock, rest)
    except (OSError, ValueError):
        if sock is not None:
            try:
                sock.close()
            except OSError:
                pass
        return None
