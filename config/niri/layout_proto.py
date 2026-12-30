"""Чистые константы, валидаторы и парсеры Niri IPC (без I/O и состояния)."""

from __future__ import annotations

import math
import re
from typing import Any

TOL = 0.02
FULL_RATIO = 0.95
HALF_LO, HALF_HI = 0.40, 0.60
FULL, HALF = 1.0, 0.5
PENDING = 2.0
PRIORITY = {
    "manual": 5,
    "adopted": 4,
    "exempt_full": 3,
    "auto_full": 2,
    "normal": 1,
}
MODE_NIRI, MODE_MAX = "niri", "max"


def as_dict(value: Any) -> dict[str, Any]:
    """Вернуть value как dict или пустой dict."""
    return value if isinstance(value, dict) else {}


def as_list(value: Any) -> list[Any]:
    """Вернуть value как list или пустой list."""
    return value if isinstance(value, list) else []


def as_int(value: Any) -> int | None:
    """Вернуть целое, исключая bool; иначе None."""
    if isinstance(value, bool) or not isinstance(value, int):
        return None
    return value


def as_float(value: Any) -> float | None:
    """Вернуть конечное число как float; иначе None."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    result = float(value)
    return result if math.isfinite(result) else None


def parse_window(value: Any) -> dict[str, Any] | None:
    """Нормализовать окно Niri; None при битом id, столе или размере."""
    win = as_dict(value)
    wid, wsid = as_int(win.get("id")), as_int(win.get("workspace_id"))
    if wid is None or wid <= 0 or wsid is None or wsid <= 0:
        return None
    if win.get("is_floating") is True:
        return {
            "id": wid,
            "workspace_id": wsid,
            "is_focused": win.get("is_focused") is True,
            "is_floating": True,
            "layout": {},
        }
    layout = as_dict(win.get("layout"))
    pos = as_list(layout.get("pos_in_scrolling_layout"))
    if len(pos) < 2 or as_int(pos[0]) is None:
        return None
    tile = as_list(layout.get("tile_size"))
    if len(tile) < 2:
        return None
    width, height = as_float(tile[0]), as_float(tile[1])
    if width is None or height is None or width < 0 or height < 0:
        return None
    return {
        "id": wid,
        "workspace_id": wsid,
        "is_focused": win.get("is_focused") is True,
        "is_floating": False,
        "layout": {
            "pos_in_scrolling_layout": [as_int(pos[0]), pos[1]],
            "tile_size": [width, height],
        },
    }


def parse_workspace(value: Any) -> dict[str, Any] | None:
    """Нормализовать стол Niri; None при битом id или output."""
    ws = as_dict(value)
    wid = as_int(ws.get("id"))
    if wid is None or wid <= 0:
        return None
    output = ws.get("output")
    if output is not None and not isinstance(output, str):
        return None
    name = ws.get("name")
    return {
        "id": wid,
        "idx": as_int(ws.get("idx")) or wid,
        "name": name if isinstance(name, str) else None,
        "output": output,
        "is_focused": ws.get("is_focused") is True,
        "is_active": ws.get("is_active") is True,
        "active_window_id": as_int(ws.get("active_window_id")),
    }


def parse_overview(value: Any) -> bool | None:
    """Разобрать is_open события OverviewOpenedOrClosed; None при битом формате."""
    flag = as_dict(value).get("is_open")
    return flag if isinstance(flag, bool) else None


def workspace_number(ws: dict[str, Any] | None) -> int | None:
    """Номер стола из idx или имени; None, если не найти."""
    if not ws:
        return None
    number = as_int(ws.get("idx"))
    if number is not None and number > 0:
        return number
    name = ws.get("name")
    if isinstance(name, str):
        found = re.match(r"\s*(\d+)", name)
        if found:
            return int(found.group(1))
    return None


def default_mode(ws: dict[str, Any] | None) -> str:
    """1–4 → niri; 5–10 → max; #11 и безымянные → niri."""
    number = workspace_number(ws)
    return MODE_MAX if number is not None and 5 <= number <= 10 else MODE_NIRI


def stable_key(ws: dict[str, Any] | None) -> str | None:
    """Ключ modes.json: имя именованного стола, иначе номер/id."""
    if not ws:
        return None
    name = ws.get("name")
    if isinstance(name, str) and name.strip():
        return name
    number = workspace_number(ws)
    return str(number) if number is not None else str(ws.get("id"))


def parse_changes(value: Any) -> list[tuple[int, dict[str, Any]]] | None:
    """Пропустить floating-записи; остальные пары обязаны быть валидными."""
    items = as_list(value)
    if not isinstance(value, list):
        return None
    pairs: list[tuple[int, dict[str, Any]]] = []
    for item in items:
        if not isinstance(item, (list, tuple)) or len(item) < 2:
            return None
        wid = as_int(item[0])
        if wid is None or wid <= 0:
            return None
        layout = item[1]
        if not isinstance(layout, dict):
            return None
        if layout.get("is_floating") is True or (
            "pos_in_scrolling_layout" in layout and layout["pos_in_scrolling_layout"] is None
        ):
            continue
        parsed = parse_window({"id": wid, "workspace_id": 1, "layout": layout})
        if parsed is None:
            # Niri 26.12 шлёт пустой layout для floating-окон в батче изменений.
            if not layout:
                continue
            return None
        pairs.append((wid, parsed["layout"]))
    return pairs


def parse_outputs(inner: Any) -> dict[str, tuple[float, float]]:
    """Ожидает внутренний объект ответа: {"Outputs": {...}}."""
    data = as_dict(as_dict(inner).get("Outputs"))
    outputs: dict[str, tuple[float, float]] = {}
    for name, info in data.items():
        logical = as_dict(as_dict(info).get("logical"))
        width, height = as_float(logical.get("width")), as_float(logical.get("height"))
        if width is not None and height is not None and width > 0 and height > 0:
            outputs[name] = (width, height)
    return outputs


def outputs_from_reply(reply: Any) -> dict[str, tuple[float, float]] | None:
    """Полный reply Niri -> словарь выводов; None при Err/битом формате."""
    if not isinstance(reply, dict) or "Err" in reply:
        return None
    ok = reply.get("Ok")
    if not isinstance(ok, dict) or not isinstance(ok.get("Outputs"), dict):
        return None
    outputs = parse_outputs(ok)
    return outputs or None


def parse_modes(value: Any) -> dict[str, str]:
    """Разобрать modes.json версии 1: ключ -> режим."""
    raw = as_dict(value)
    if as_int(raw.get("version")) != 1:
        return {}
    result: dict[str, str] = {}
    for key, mode in as_dict(raw.get("modes")).items():
        stable = str(key) if isinstance(key, (int, str)) else ""
        if stable and stable != "0" and mode in (MODE_NIRI, MODE_MAX):
            result[stable] = mode
    return result


def set_width_action(wid: int, percent: float) -> dict[str, Any]:
    """Действие SetWindowWidth с долей ширины в процентах."""
    return {
        "Action": {
            "SetWindowWidth": {
                "id": wid,
                "change": {"SetProportion": percent},
            }
        }
    }


def focus_column_first_action() -> dict[str, Any]:
    """Действие Niri IPC: перевести фокус на первую колонку."""
    return {"Action": {"FocusColumnFirst": {}}}


def focus_column_last_action() -> dict[str, Any]:
    """Действие Niri IPC: перевести фокус на последнюю колонку."""
    return {"Action": {"FocusColumnLast": {}}}


def focus_column_left_action() -> dict[str, Any]:
    """Действие Niri IPC: перевести фокус на колонку слева."""
    return {"Action": {"FocusColumnLeft": {}}}


def focus_column_right_action() -> dict[str, Any]:
    """Действие Niri IPC: перевести фокус на колонку справа."""
    return {"Action": {"FocusColumnRight": {}}}


def focus_window_action(wid: int) -> dict[str, Any]:
    """Действие Niri IPC: перевести фокус на окно по id."""
    return {"Action": {"FocusWindow": {"id": wid}}}


def is_full(ratio: float | None) -> bool:
    """Проверить долю на полный экран (>= FULL_RATIO)."""
    return ratio is not None and ratio >= FULL_RATIO


def is_half(ratio: float | None) -> bool:
    """Проверить долю на половину экрана (HALF_LO..HALF_HI)."""
    return ratio is not None and HALF_LO <= ratio <= HALF_HI


def near(a: float | None, b: float) -> bool:
    """Истина, если a не None и отличается от b не более чем на TOL."""
    return a is not None and abs(a - b) <= TOL


# Метки дословно из settings.sh (глифы Nerd Font и завершающий пробел).
# Генератор пишет эти 10 именованных столов (label + gaps) в один workspaces.kdl;
# #11 и безымянные столы в конфиг не попадают.
NAMED_WORKSPACES: tuple[tuple[int, str], ...] = (
    (1, "1: \uf120 "),
    (2, "2: \uf120 "),
    (3, "3: \uf120 "),
    (4, "4: \uf07c "),
    (5, "5: \uf269 "),
    (6, "6: \uf07c "),
    (7, "7: \uf03d "),
    (8, "8: \uf019 "),
    (9, "9: \uf109 "),
    (10, "10: \uf108 "),
)
MODE_GAPS = {MODE_NIRI: 3, MODE_MAX: 1}
GAPS_HEADER = "// generated by layout_watch.py: named workspaces with per-mode gaps (do not edit)\n"


def gaps_for_mode(mode: str) -> int:
    """Gaps для режима: niri → 3, max → 1, прочее → 3."""
    return MODE_GAPS.get(mode, MODE_GAPS[MODE_NIRI])


def gaps_modes(
    _modes: dict[int, str],
    _workspaces: dict[int, dict[str, Any]],
    persisted: dict[str, str],
) -> dict[str, str]:
    """Режимы 10 именованных столов: persisted override по имени, иначе дефолт по номеру.

    Режим по id стола не используется: при пересоздании именованных столов
    Niri меняет id, а сохранённый по id режим становится stale. Toggle всегда
    пишет persisted до публикации файла, поэтому override по имени полон.
    """
    return {
        name: persisted.get(name) or default_mode({"idx": number})
        for number, name in NAMED_WORKSPACES
    }


def gaps_content(modes: dict[str, str]) -> str:
    """Содержимое workspaces.kdl: по одному объявлению на стол, gaps по режиму.

    Niri вставляет multipart-секции (workspace) как есть, без merge, поэтому
    каждая метка обязана встречаться ровно один раз — иначе первое объявление
    без layout перебивает последующее с gaps.
    """
    lines = [GAPS_HEADER.rstrip("\n")]
    for number, name in NAMED_WORKSPACES:
        mode = modes.get(name) or default_mode({"idx": number})
        lines.extend(
            (
                f'workspace "{name}" {{',
                "    layout {",
                f"        gaps {gaps_for_mode(mode)}",
                "    }",
                "}",
            )
        )
    return "\n".join(lines) + "\n"


def load_config_action() -> dict[str, Any]:
    """Действие Niri IPC: перечитать текущий конфиг (payload проверен на связи)."""
    return {"Action": {"LoadConfigFile": {}}}
