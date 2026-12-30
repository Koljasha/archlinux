"""Рантайм-адаптеры Hyprland (hyprctl binds -j) и Qtile (headless import keys.py)."""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from pathlib import Path

from wm_cheatsheet_labels import (
    DEFAULT_SECTION,
    GENERIC_ARGS,
    MOD_ORDER,
    MOUSE_SECTION,
    CheatsheetError,
    Entry,
    clean,
    hypr_submap_name,
    is_human_label,
    label_from_action,
    label_from_command,
    label_from_hypr,
    normalize_key,
)

# /usr/include/hyprland/src/input/Keys.hpp: SHIFT=1, CAPS=2, CTRL=4, ALT=8,
# MOD2=16, MOD3=32, META=64 (Super/mod4), MOD5=128. Нестандартные биты
# сохраняются отдельными токенами и не подменяются на C/A.
HYPRLAND_MODS = (
    (1, "S"),
    (4, "C"),
    (8, "A"),
    (64, "W"),
    (2, "Caps"),
    (16, "Mod2"),
    (32, "Mod3"),
    (128, "Mod5"),
)

QTILE_MODS = {
    "mod4": "W",
    "super": "W",
    "mod1": "A",
    "alt": "A",
    "control": "C",
    "ctrl": "C",
    "shift": "S",
}

# Иконки имён KeyChord в ~/.config/qtile/keys.py (те же, что в i3/sway mode).
CHORD_SECTIONS = {
    "": "Режим изменения размера",
    "": "Режим отступов",
    "": "Режим мышь с клавиатуры",
}


def hyprland_combo(binding: dict) -> str:
    mask = binding.get("modmask", 0) or 0
    found = [letter for bit, letter in HYPRLAND_MODS if mask & bit]
    ordered = [m for m in MOD_ORDER if m in found]
    ordered += [m for m in found if m not in MOD_ORDER]
    ordered.append(normalize_key(str(binding.get("key", ""))))
    return "-".join(ordered)


def normalize_hypr_dispatcher(raw: str) -> str:
    """Привести `HL.Dispatcher(name)` / `hl.dsp.name` к имени диспетчера."""
    text = clean(raw)
    wrapped = re.fullmatch(r"HL\.Dispatcher\(([^)]*)\)", text)
    if wrapped:
        text = clean(wrapped.group(1))
    if text.lower().startswith("hl.dsp."):
        text = clean(text[len("hl.dsp.") :])
    # Имена диспетчеров (close, exec_cmd, window.close) допустимы; адреса
    # функций, HL.* и прочий мусор отбрасываются.
    return text if re.fullmatch(r"[a-z][a-z0-9_.]*", text.lower()) else ""


def hypr_fallback_label(dispatcher: str, arg: str, combo: str, section: str) -> str:
    """Человеческий фолбэк, если description в hyprctl пуст или технический."""
    safe_arg = arg if arg.lower() in GENERIC_ARGS or arg.isdigit() else ""
    label = label_from_hypr(dispatcher, safe_arg, hyprctl=True) if dispatcher else None
    if label and is_human_label(label):
        return label
    if section == "Режим отступов":
        key = combo.rsplit("-", 1)[-1].lower()
        return "Уменьшить отступы" if key in ("up", "left", "k", "h") else "Увеличить отступы"
    if section == "Режим изменения размера":
        return "Изменить размер окна"
    return "Действие"


HYPRLAND_KEYS = Path.home() / ".config/hypr/keys.lua"
HYPRLAND_SECTION_HELPER = Path(__file__).with_name("wm_cheatsheet_hypr.lua")


def hyprland_sections(data: list) -> list[str] | None:
    """Секции из `-- @section:` в keys.lua через Lua-stub hl; None при расхождении."""
    if not HYPRLAND_KEYS.is_file() or not HYPRLAND_SECTION_HELPER.is_file():
        return None
    try:
        proc = subprocess.run(
            ["/usr/bin/lua", str(HYPRLAND_SECTION_HELPER), str(HYPRLAND_KEYS)],
            capture_output=True,
            text=True,
            timeout=2,
            check=True,
        )
        parsed = json.loads(proc.stdout)
    except (OSError, subprocess.SubprocessError, ValueError):
        return None
    if not isinstance(parsed, list) or len(parsed) != len(data):
        return None
    sections: list[str] = []
    for helper_item, item in zip(parsed, data):
        if not isinstance(helper_item, dict) or not isinstance(item, dict):
            return None
        section = clean(str(helper_item.get("section") or ""))
        if not section or clean(str(helper_item.get("description") or "")) != clean(
            str(item.get("description") or "")
        ):
            return None
        sections.append(section)
    return sections


def parse_hyprland_data(data: object) -> list[Entry]:
    """Разбор JSON от `hyprctl binds -j` (вынесен для fixture-тестов)."""
    if not isinstance(data, list):
        raise CheatsheetError("hyprctl binds -j вернул не список биндов")
    sections = hyprland_sections(data)
    entries: list[Entry] = []
    for idx, item in enumerate(data):
        if not isinstance(item, dict):
            continue
        submap = clean(str(item.get("submap") or ""))
        section = (
            f"Режим {hypr_submap_name(submap)}"
            if submap and submap.lower() != "global"
            else (sections[idx] if sections else DEFAULT_SECTION)
        )
        combo = hyprland_combo(item)
        dispatcher = normalize_hypr_dispatcher(str(item.get("dispatcher") or ""))
        raw_arg = clean(str(item.get("arg") or ""))
        # В 0.57.2 arg для Lua-биндов — внутренний числовой id (LuaRef), не команда.
        arg = raw_arg if is_human_label(raw_arg) else ""
        action = f"{dispatcher} {arg}".strip()
        description = clean(str(item.get("description") or ""))
        label = (
            description
            if is_human_label(description)
            else hypr_fallback_label(dispatcher, arg, combo, section)
        )
        if not is_human_label(label):
            label = "Действие"
        entries.append(
            Entry(
                section=section,
                combo=combo,
                label=label,
                action=action,
                source="hyprland:hyprctl",
            )
        )
    return entries


def parse_hyprland() -> list[Entry]:
    try:
        proc = subprocess.run(
            ["hyprctl", "binds", "-j"], capture_output=True, text=True, timeout=3, check=True
        )
        data = json.loads(proc.stdout)
    except (OSError, subprocess.SubprocessError, ValueError) as exc:
        raise CheatsheetError(f"hyprctl binds -j недоступен (Hyprland не запущен?): {exc}") from exc
    return parse_hyprland_data(data)


def qtile_sections(source: str, descs: list[str]) -> list[str]:
    """Сопоставить каждому Key секцию по `# ######### Заголовок #########`."""
    section = DEFAULT_SECTION
    result: list[str] = []
    idx = 0
    for line in source.splitlines():
        stripped = line.strip()
        if re.match(r"^#\s*#{3,}", stripped) or re.match(r"^#{4,}", stripped):
            candidate = stripped.strip("# ").strip()
            if candidate:
                section = candidate
        for match in re.finditer(r"\bdesc\s*=\s*(f?)([\"'])(.*?)\2", line):
            raw = clean(match.group(3))
            while idx < len(descs) and not descs[idx]:
                result.append(section)
                idx += 1
            if idx < len(descs):
                # f-строка: сверяем статический префикс до первой подстановки.
                if match.group(1) == "f":
                    prefix = raw.split("{", 1)[0]
                    matched = bool(prefix) and descs[idx].startswith(prefix)
                else:
                    matched = descs[idx] == raw
                if matched:
                    result.append(section)
                    idx += 1
    while idx < len(descs):
        result.append(section)
        idx += 1
    return result


def qtile_action(commands: tuple | list) -> str:
    if not commands:
        return ""
    cmd = commands[0]
    name = getattr(cmd, "name", "")
    args = getattr(cmd, "args", ())
    parts = [str(a) for a in args if isinstance(a, (str, int, float))]
    return " ".join([name, *parts]).strip()


def parse_qtile() -> list[Entry]:
    qdir = Path.home() / ".config/qtile"
    if not (qdir / "keys.py").is_file():
        raise CheatsheetError(f"не найден {qdir / 'keys.py'}")
    is_wayland = os.environ.get("XDG_SESSION_TYPE") == "wayland" or bool(
        os.environ.get("WAYLAND_DISPLAY")
    )
    sys.path.insert(0, str(qdir))
    try:
        import common  # type: ignore

        if is_wayland:
            common.qtile.core.name = "wayland"
            common.IS_WAYLAND = True
        import keys as qkeys  # type: ignore
    except Exception as exc:  # конфиг Qtile исполняет произвольный Python
        raise CheatsheetError(f"не удалось загрузить qtile/keys.py: {exc}") from exc
    finally:
        if str(qdir) in sys.path:
            sys.path.remove(str(qdir))

    try:
        source = (qdir / "keys.py").read_text(encoding="utf-8", errors="replace")
    except OSError as exc:
        raise CheatsheetError(f"не удалось прочитать qtile/keys.py: {exc}") from exc

    items = list(qkeys.keys)
    descs = [clean(getattr(item, "desc", "") or "") for item in items]
    sections = qtile_sections(source, descs)
    entries: list[Entry] = []

    for item, section in zip(items, sections):
        # Заголовок `######### Мышь #########` стоит перед mouse=..., но после
        # него в keys.py идут циклы keys.extend() с клавишами рабочих столов.
        if section == MOUSE_SECTION:
            section = "Рабочие столы"
        kind = type(item).__name__
        mods = [QTILE_MODS.get(str(m).lower(), str(m)) for m in getattr(item, "modifiers", [])]
        combo = "-".join(
            [m for m in MOD_ORDER if m in mods]
            + [m for m in mods if m not in MOD_ORDER]
            + [normalize_key(str(getattr(item, "key", "?")))]
        )
        desc = clean(getattr(item, "desc", "") or "")
        action = qtile_action(getattr(item, "commands", ()))
        if kind == "KeyChord":
            chord_name = str(getattr(item, "name", "") or "")
            chord_section = next(
                (title for icon, title in CHORD_SECTIONS.items() if icon in chord_name),
                f"Режим {combo}",
            )
            entries.append(
                Entry(
                    section=section,
                    combo=combo,
                    label=desc or chord_section,
                    action="KeyChord",
                    source="qtile:keys.py",
                )
            )
            for sub in getattr(item, "submappings", ()) or ():
                sub_mods = [
                    QTILE_MODS.get(str(m).lower(), str(m)) for m in getattr(sub, "modifiers", [])
                ]
                sub_combo = "-".join(
                    [m for m in MOD_ORDER if m in sub_mods]
                    + [m for m in sub_mods if m not in MOD_ORDER]
                    + [normalize_key(str(getattr(sub, "key", "?")))]
                )
                sub_desc = clean(getattr(sub, "desc", "") or "")
                sub_action = qtile_action(getattr(sub, "commands", ()))
                if not sub_desc:
                    sub_desc = (
                        "Выйти из режима"
                        if sub_combo == combo
                        or str(getattr(sub, "key", "")).lower() in ("escape", "esc")
                        else label_from_action(sub_action)
                    )
                entries.append(
                    Entry(
                        section=chord_section,
                        combo=sub_combo,
                        label=sub_desc,
                        action=sub_action or "KeyChord",
                        source="qtile:keys.py",
                    )
                )
        else:
            label = desc or (
                label_from_command(action)
                if action.startswith("spawn")
                else label_from_action(action)
            )
            entries.append(
                Entry(
                    section=section,
                    combo=combo,
                    label=label,
                    action=action,
                    source="qtile:keys.py",
                )
            )

    for m in getattr(qkeys, "mouse", ()):
        mods = [QTILE_MODS.get(str(x).lower(), str(x)) for x in getattr(m, "modifiers", [])]
        combo = "-".join(
            [x for x in MOD_ORDER if x in mods]
            + [x for x in mods if x not in MOD_ORDER]
            + [normalize_key(str(getattr(m, "button", "")))]
        )
        cmd = qtile_action(getattr(m, "commands", ()))
        entries.append(
            Entry(
                section=MOUSE_SECTION,
                combo=combo,
                label=clean(getattr(m, "desc", "") or "") or label_from_action(cmd),
                action=cmd or "Click/Drag",
                source="qtile:keys.py",
            )
        )
    return entries
