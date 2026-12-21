"""Прямой JSON-запрос к Hyprland через socket1 (.socket.sock).

Короткие команды `j/...` идут без запуска `hyprctl`: клиент пишет команду,
закрывает свою половину записи (shutdown) и читает ответ до EOF. Только
стандартная библиотека; при отсутствии env/сокета или ошибке вызывающий
переходит на фолбэк `hyprctl -j`.
"""

import json
import os
import socket
from pathlib import Path
from typing import Any


def socket1_json(command: str, timeout: float = 0.5) -> Any | None:
    """Прямой JSON-запрос к .socket.sock; None при отсутствии env/сокета/ошибке."""
    signature = os.environ.get("HYPRLAND_INSTANCE_SIGNATURE", "").strip()
    if not signature:
        return None
    runtime = os.environ.get("XDG_RUNTIME_DIR") or str(Path.home() / ".cache")
    target = Path(runtime) / "hypr" / signature / ".socket.sock"
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as sock:
            sock.settimeout(timeout)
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
