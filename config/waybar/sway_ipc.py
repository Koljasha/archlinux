"""Прямые запросы и события Sway через SWAYSOCK по протоколу i3-ipc, `sway-ipc(7)`.

Кадр: `i3-ipc` (6 байт) + u32 длины + u32 типа (порядок байт нативный), затем
JSON. Типы: GET_WORKSPACES=1, GET_TREE=4, SUBSCRIBE=2. Снимки — `SwayClient`
на постоянном сокете (один запрос в полёте, переподключение после ошибки;
фолбэк вызывающих — `swaymsg`). События — прямой SUBSCRIBE-поток
`SwayEventStream` без дочерних процессов: пачка кадров даёт один триггер,
источник истины — снимок.
"""

import json
import os
import select
import socket
import struct
import time
from collections.abc import Callable, Iterator
from typing import Any

MAGIC = b"i3-ipc"
HEADER = struct.Struct("=6sII")
GET_WORKSPACES = 1
GET_TREE = 4
SUBSCRIBE = 2
MAX_PAYLOAD = 64 * 1024 * 1024


class SwayClient:
    """Постоянное соединение для коротких запросов к Sway (лениво подключается).

    При пустом SWAYSOCK запрос сразу возвращает None, чтобы вызывающий мог
    уйти в фолбэк на `swaymsg`.
    """

    def __init__(self, timeout: float = 1.0) -> None:
        """Создать клиента без сокета: подключение произойдёт при первом запросе."""
        self.timeout = timeout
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

    def request(self, message_type: int, payload: str = "") -> Any | None:
        """Отправить тип/тело i3-ipc и вернуть JSON ответа; None при ошибке."""
        path = os.environ.get("SWAYSOCK", "").strip()
        if not path:
            return None
        body = payload.encode("utf-8")
        try:
            if self.sock is None:
                self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
                self.sock.settimeout(self.timeout)
                self.sock.connect(path)
                self.buffer = b""
            self.sock.sendall(HEADER.pack(MAGIC, len(body), message_type) + body)
            while True:
                if len(self.buffer) >= HEADER.size:
                    magic, length, _ = HEADER.unpack_from(self.buffer)
                    if magic != MAGIC or length > MAX_PAYLOAD:
                        raise OSError("sway: некорректный заголовок i3-ipc")
                    frame_end = HEADER.size + length
                    if len(self.buffer) >= frame_end:
                        frame, self.buffer = self.buffer[:frame_end], self.buffer[frame_end:]
                        return json.loads(frame[HEADER.size :].decode("utf-8"))
                chunk = self.sock.recv(65536)
                if not chunk:
                    raise OSError("sway: конец потока ответа")
                self.buffer += chunk
        except (OSError, ValueError, UnicodeError, struct.error):
            self.close()
            return None


def _take_frames(buffer: bytes) -> tuple[list[tuple[int, bytes]], bytes]:
    """Разобрать все полные кадры i3-ipc: вернуть (кадры, неполный хвост).

    Некорректная сигнатура или длина выше MAX_PAYLOAD — OSError. Хвост
    неполного кадра остаётся в буфере и ждёт следующую порцию байтов.
    """
    frames: list[tuple[int, bytes]] = []
    offset = 0
    while len(buffer) - offset >= HEADER.size:
        magic, length, msg_type = HEADER.unpack_from(buffer, offset)
        if magic != MAGIC or length > MAX_PAYLOAD:
            raise OSError("sway: некорректный заголовок i3-ipc")
        frame_end = offset + HEADER.size + length
        if len(buffer) < frame_end:
            break
        frames.append((msg_type, buffer[offset + HEADER.size : frame_end]))
        offset = frame_end
    return frames, buffer[offset:]


class SwayEventStream:
    """Поток событий sway по прямому SUBSCRIBE-сокету (без swaymsg).

    Каждая пачка полных кадров из одного recv даёт один триггер: содержимое
    событий не используется, состояние берётся из снимка. Неполный хвост
    кадра сохраняется между чтениями, границы кадров не сбиваются.
    """

    def __init__(self, sock: socket.socket, buffer: bytes = b"") -> None:
        """Создать поток с открытым сокетом и хвостом байтов после ack."""
        self.sock = sock
        self.buffer = buffer

    def events(self, should_stop: Callable[[], bool]) -> Iterator[str]:
        """Один триггер на пачку кадров; EOF/обрыв/флаг — конец итератора."""
        while not should_stop():
            try:
                frames, self.buffer = _take_frames(self.buffer)
            except OSError:
                return
            if frames:
                yield "event"  # одна пачка = один debounce + один снимок
                continue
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
                return  # Sway закрыл соединение — cleanup в watch_session
            self.buffer += chunk

    def debounce(self, seconds: float, should_stop: Callable[[], bool]) -> None:
        """Слить пачку событий за seconds, не сбивая границы кадров.

        Полные кадры отбрасываются: снимок после debounce — источник истины.
        Неполный хвост остаётся в буфере для следующего events().
        """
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
                chunk = self.sock.recv(65536)
            except (OSError, TimeoutError):
                return
            if not chunk:
                return
            self.buffer += chunk
            try:
                _, self.buffer = _take_frames(self.buffer)
            except OSError:
                return

    def close(self) -> None:
        """Закрыть сокет подписки (best-effort shutdown + close)."""
        try:
            self.sock.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass
        try:
            self.sock.close()
        except OSError:
            pass


def open_sway_stream(subscriptions: list[str]) -> SwayEventStream | None:
    """Открыть прямой SUBSCRIBE-поток SWAYSOCK; None при пустом env/сбое.

    Первый кадр — ack `{"success": true}`; байты после него в той же порции
    (включая уже пришедшие события) остаются в буфере возвращённого потока.
    """
    path = os.environ.get("SWAYSOCK", "").strip()
    if not path:
        return None
    sock: socket.socket | None = None
    try:
        sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        sock.settimeout(2.0)
        sock.connect(path)
        payload = json.dumps(subscriptions, separators=(",", ":")).encode("utf-8")
        sock.sendall(HEADER.pack(MAGIC, len(payload), SUBSCRIBE) + payload)
        raw = b""
        while True:
            frames, _ = _take_frames(raw)
            if frames:
                break
            chunk = sock.recv(65536)
            if not chunk:
                raise OSError("sway: конец потока перед ответом на подписку")
            raw += chunk
        msg_type, body = frames[0]
        if msg_type != SUBSCRIBE:
            raise OSError("sway: неверный тип ответа на подписку")
        ack = json.loads(body.decode("utf-8"))
        if not isinstance(ack, dict) or ack.get("success") is not True:
            raise OSError("sway: подписка отклонена")
        leftover = raw[HEADER.size + len(body) :]
        sock.settimeout(None)
        return SwayEventStream(sock, leftover)
    except (OSError, ValueError, UnicodeError, struct.error):
        if sock is not None:
            sock.close()
        return None
