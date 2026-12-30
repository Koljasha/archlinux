"""Парсеры конфигов i3/sway, niri и openbox (только stdlib, без запуска WM)."""

from __future__ import annotations

import glob
import os
import re
import shlex
import xml.etree.ElementTree as ET
from pathlib import Path

from wm_cheatsheet_labels import (
    DEFAULT_SECTION,
    MOD_MAP,
    MOUSE_SECTION,
    OPENBOX_MOUSE_BUTTONS,
    CheatsheetError,
    Entry,
    clean,
    combo_from_spec,
    format_combo,
    is_header_comment,
    label_from_action,
    label_from_command,
    meaningful_comment,
    mode_section,
    section_from_header,
)

I3_FLAGS = re.compile(
    r"^--(release|locked|no-startup-id|to-code|no-warn|no-repeat|whole-window|"
    r"border|exclude-titlebar|input-device=\S+)\s+"
)

NIRI_BUILTINS = {
    "focus-column-left": "Колонка влево",
    "focus-column-right": "Колонка вправо",
    "focus-column-up": "Колонка вверх",
    "focus-column-down": "Колонка вниз",
    "move-column-left": "Переместить колонку влево",
    "move-column-right": "Переместить колонку вправо",
    "move-column-up": "Переместить колонку вверх",
    "move-column-down": "Переместить колонку вниз",
    "focus-window-up": "Окно выше",
    "focus-window-down": "Окно ниже",
    "move-window-up": "Окно выше",
    "move-window-down": "Окно ниже",
    "focus-workspace": "Рабочий стол",
    "move-column-to-workspace": "На стол",
    "move-window-to-workspace": "На стол",
}


def _expand_include(pattern: str, parent: Path) -> list[Path]:
    expanded = Path(os.path.expanduser(pattern))
    if not expanded.is_absolute():
        expanded = parent / expanded
    return [p for p in (Path(m) for m in sorted(glob.glob(str(expanded)))) if p.is_file()]


def substitute_vars(text: str, variables: dict[str, str]) -> str:
    for _ in range(3):
        new = re.sub(r"\$(\w+)", lambda m: variables.get(m.group(1), m.group(0)), text)
        if new == text:
            break
        text = new
    return text


# --------------------------------------------------------------------------- #
# i3 / sway
# --------------------------------------------------------------------------- #


def i3_lines(config: Path, _seen: set[Path] | None = None) -> list[tuple[str, str]]:
    """Собрать строки конфига с рекурсивным include в порядке появления."""
    seen = _seen if _seen is not None else set()
    resolved = config.resolve()
    if resolved in seen or not resolved.is_file():
        return []
    seen.add(resolved)
    try:
        lines = resolved.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError as exc:
        raise CheatsheetError(f"не удалось прочитать {config}: {exc}") from exc
    result: list[tuple[str, str]] = []
    for line in lines:
        stripped = line.strip()
        if stripped.startswith("include "):
            pattern = stripped[len("include ") :].strip().strip('"').strip("'")
            for inc in _expand_include(pattern, resolved.parent):
                result.extend(i3_lines(inc, seen))
        else:
            result.append((line, resolved.name))
    return result


def parse_i3_like(wm: str, config: Path) -> list[Entry]:
    lines = i3_lines(config)
    variables: dict[str, str] = {}
    for line, _ in lines:
        m = re.match(r"^\s*set\s+\$(\w+)\s+(.+?)\s*$", line)
        if m:
            value = m.group(2).strip()
            if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
                value = value[1:-1]
            variables[m.group(1)] = value

    entries: list[Entry] = []
    section = DEFAULT_SECTION
    pending_comment: str | None = None
    in_comment_block = False
    mode_name: str | None = None
    mode_depth = 0

    for raw, filename in lines:
        stripped = raw.strip()
        if mode_name is not None:
            mode_depth += stripped.count("{") - stripped.count("}")
            if mode_depth <= 0:
                mode_name = None
                mode_depth = 0

        if not stripped:
            pending_comment = None
            in_comment_block = False
            continue

        if stripped.startswith("#"):
            if is_header_comment(stripped):
                section = section_from_header(stripped)
                pending_comment = None
                in_comment_block = True
            else:
                if not in_comment_block:
                    note = meaningful_comment(stripped.lstrip("#").strip())
                    if note:
                        pending_comment = note
                    in_comment_block = True
                # Последующие строки блока комментария — продолжение, не клеим их.
            continue

        in_comment_block = False
        mode_match = re.match(r'^mode\s+"([^"]*)"\s*\{', stripped)
        if mode_match:
            mode_name = mode_match.group(1)
            mode_depth = 1
            pending_comment = None
            continue

        bind = re.match(r"^\s*(bindsym|bindcode)\s+(.+)$", raw)
        if not bind:
            continue
        rest = bind.group(2).strip()
        while I3_FLAGS.match(rest):
            rest = I3_FLAGS.sub("", rest, count=1).strip()
        parts = rest.split(None, 1)
        if len(parts) < 2:
            pending_comment = None
            continue
        spec, action = substitute_vars(parts[0], variables), substitute_vars(parts[1], variables)
        spec = spec.replace('"', "")
        action = re.sub(r"\s*--no-startup-id\b", " ", action).strip()
        label = pending_comment or label_from_action(action)
        pending_comment = None
        if bind.group(1) == "bindcode":
            continue
        if spec.lower().startswith("button"):
            combo = format_combo([], spec.lower())
            entry_section = MOUSE_SECTION
        elif spec:
            combo = combo_from_spec(spec)
            entry_section = mode_section(mode_name) if mode_name else section
        else:
            continue
        entries.append(
            Entry(
                section=entry_section,
                combo=combo,
                label=clean(label),
                action=clean(action),
                source=f"{wm}:{filename}",
            )
        )
    return entries


# --------------------------------------------------------------------------- #
# niri
# --------------------------------------------------------------------------- #


def strip_kdl_comments(line: str) -> tuple[str, str | None]:
    """Убрать `//` вне кавычек, вернув (код, комментарий)."""
    in_str = False
    quote = ""
    for i, ch in enumerate(line):
        if ch in "\"'" and (i == 0 or line[i - 1] != "\\"):
            if not in_str:
                in_str, quote = True, ch
            elif ch == quote:
                in_str = False
        elif not in_str and line[i : i + 2] == "//":
            return line[:i], line[i + 2 :].strip()
    return line, None


def niri_lines(config: Path, _seen: set[Path] | None = None) -> list[tuple[str, str]]:
    seen = _seen if _seen is not None else set()
    resolved = config.resolve()
    if resolved in seen or not resolved.is_file():
        return []
    seen.add(resolved)
    try:
        lines = resolved.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError as exc:
        raise CheatsheetError(f"не удалось прочитать {config}: {exc}") from exc
    result: list[tuple[str, str]] = []
    for line in lines:
        code, _ = strip_kdl_comments(line)
        inc = re.match(r'^\s*include\s+"([^"]+)"', code)
        if inc:
            for path in _expand_include(inc.group(1), resolved.parent):
                result.extend(niri_lines(path, seen))
        else:
            result.append((line, resolved.name))
    return result


def niri_action_label(body: str) -> tuple[str, str]:
    """Разобрать тело бинда niri: вернуть (подпись, действие)."""
    actions = [clean(part) for part in body.split(";") if clean(part)]
    if not actions:
        return "Действие", ""
    first = actions[0]
    m = re.match(r"^(spawn-sh|spawn)\s+(.+)$", first)
    if m:
        try:
            parts = shlex.split(m.group(2))
        except ValueError:
            parts = m.group(2).split()
        cmd = " ".join(parts)
        return label_from_command(cmd), cmd
    name, _, arg = first.partition(" ")
    arg = arg.strip().strip('"')
    base = name.lower()
    if base in NIRI_BUILTINS:
        label = NIRI_BUILTINS[base]
        if arg and "workspace" in base:
            # Niri передаёт "1: <иконка> ": сохраняем номер стола, глиф убирает i18n.
            num = re.match(r"^(\d+)", arg)
            if num:
                label = f"{label} {num.group(1)}"
            else:
                named = re.sub(r"[\ue000-\uf8ff]", "", arg).strip(" :")
                label = f"{label} {clean(named)}" if named else label
        elif arg in {"up", "down", "left", "right", "first", "last", "previous"}:
            label = f"{label}: {arg}"
    else:
        label = label_from_action(first)
    return label, first


def parse_niri_lines(lines: list[tuple[str, str]]) -> list[Entry]:
    """Разбор строк KDL (используется и для live-конфига, и для unit-тестов)."""
    entries: list[Entry] = []
    section = DEFAULT_SECTION
    in_binds = False
    block_depth = 0
    depth = 0
    buffer = ""

    def emit_bind(stmt: str, filename: str) -> None:
        m = re.match(r'^\s*"?([^\s{}"]+)"?(?:[^{}]*)\{(.*)\}\s*$', stmt)
        if not m:
            return
        spec = m.group(1)
        if "=" in spec or spec.lower() in ("include", "binds"):
            return
        combo = combo_from_spec(spec)
        label, action = niri_action_label(m.group(2))
        entries.append(
            Entry(
                section=section,
                combo=combo,
                label=clean(label),
                action=clean(action),
                source=f"niri:{filename}",
            )
        )

    for line, filename in lines:
        code, comment = strip_kdl_comments(line)
        if comment is not None and not code.strip() and is_header_comment(comment):
            section = section_from_header(comment)
        stripped = code.strip()
        if not stripped:
            continue
        if not in_binds:
            if re.match(r"^binds\s*\{", stripped):
                in_binds = True
                depth = stripped.count("{") - stripped.count("}")
                block_depth = depth
            continue
        buffer = (buffer + " " + stripped).strip()
        depth += stripped.count("{") - stripped.count("}")
        if depth > block_depth:
            continue
        if depth < block_depth:
            in_binds = False
        emit_bind(buffer, filename)
        buffer = ""
    return entries


def parse_niri(config: Path) -> list[Entry]:
    return parse_niri_lines(niri_lines(config))


# --------------------------------------------------------------------------- #
# openbox
# --------------------------------------------------------------------------- #


def _xml_root(path: Path) -> ET.Element:
    parser = ET.XMLParser(target=ET.TreeBuilder(insert_comments=True))
    try:
        return ET.parse(path, parser=parser).getroot()
    except (OSError, ET.ParseError) as exc:
        raise CheatsheetError(f"не удалось разобрать {path}: {exc}") from exc


def local_tag(tag: object) -> str:
    return str(tag).rsplit("}", 1)[-1]


def openbox_files() -> tuple[Path, Path]:
    base = Path.home() / ".config/openbox"
    rc = base / "rc.xml"
    keyboard, mouse = base / "keyboard.xml", base / "mouse.xml"
    if rc.is_file():
        for elem in _xml_root(rc).iter():
            if local_tag(elem.tag) == "include":
                target = base / elem.get("href", "")
                if target.name == "keyboard.xml":
                    keyboard = target
                elif target.name == "mouse.xml":
                    mouse = target
    return keyboard, mouse


def is_openbox_header(text: str) -> bool:
    text = clean(text)
    return (
        bool(text)
        and "<" not in text
        and "(" not in text
        and "." not in text
        and len(text) <= 42
        and len(text.split()) <= 4
    )


def _child_text(node: ET.Element, name: str) -> str:
    return next((clean(e.text or "") for e in node if local_tag(e.tag) == name), "")


OPENBOX_MENUS = {
    "client-menu": "меню окна",
    "root-menu": "главное меню",
    "client-list-combined-menu": "список окон",
}


def openbox_action_desc(action: ET.Element) -> str:
    name = action.get("name", "").strip()
    if name.lower() == "if":
        nested = [a for a in action.iter() if a is not action and local_tag(a.tag) == "action"]
        labels = [openbox_action_desc(a) for a in nested]
        return " / ".join(dict.fromkeys(labels)) or "Условие"
    cmd = _child_text(action, "command")
    to = _child_text(action, "to")
    menu = _child_text(action, "menu")
    if name.lower() == "execute" and cmd:
        return label_from_command(cmd)
    if to and name.lower() in ("gotodesktop", "sendtodesktop"):
        return label_from_action(f"{name} {to}")
    if menu and name.lower() == "showmenu":
        return f"Показать меню: {OPENBOX_MENUS.get(menu, menu)}"
    if name.lower() == "moveresizeto":
        width = _child_text(action, "width")
        height = _child_text(action, "height")
        x, y = _child_text(action, "x"), _child_text(action, "y")
        if width == "100%" and height == "100%":
            return "На весь экран"
        if width == "50%" and height == "100%":
            return "Левая половина экрана" if x == "0" else "Правая половина экрана"
        if width == "100%" and height == "50%":
            return "Верхняя половина экрана" if y == "0" else "Нижняя половина экрана"
    return label_from_action(name)


def openbox_walk(root: ET.Element, filename: str, mouse: bool = False) -> list[Entry]:
    entries: list[Entry] = []
    section = DEFAULT_SECTION
    pending_label: str | None = None
    tag = "mousebind" if mouse else "keybind"

    def walk(node: ET.Element) -> None:
        nonlocal section, pending_label
        for child in node:
            if child.tag is ET.Comment:
                text = clean(child.text or "")
                if not text or "<" in text:
                    continue
                if is_openbox_header(text):
                    section = MOUSE_SECTION if mouse else text
                    pending_label = None
                elif "." not in text and len(text) <= 70:
                    pending_label = text
                continue
            if local_tag(child.tag) == tag:
                spec = child.get("button", "") if mouse else child.get("key", "")
                action_type = child.get("action", "") if mouse else ""
                if not spec or spec.lower() == "none":
                    pending_label = None
                    continue
                parts = [p for p in spec.split("-") if p]
                mods = [p for p in parts[:-1] if p.lower() in MOD_MAP]
                key = parts[-1]
                if mouse:
                    key = OPENBOX_MOUSE_BUTTONS.get(key.lower(), key)
                combo = format_combo(mods, key)
                actions = [a for a in child if local_tag(a.tag) == "action"]
                action_names = [a.get("name", "").strip() for a in actions if a.get("name")]
                action_text = ", ".join(action_names)
                if mouse and action_type:
                    action_text = f"{action_type}: {action_text}"
                labels = [openbox_action_desc(a) for a in actions]
                if any(a.get("name") == "MoveResizeTo" for a in actions):
                    # UnmaximizeFull — подготовка перед MoveResizeTo, не отдельное действие.
                    labels = [
                        lab for a, lab in zip(actions, labels) if a.get("name") != "UnmaximizeFull"
                    ]
                label = pending_label or (
                    " / ".join(dict.fromkeys(labels)) if labels else label_from_action(action_text)
                )
                entries.append(
                    Entry(
                        section=MOUSE_SECTION if mouse else section,
                        combo=combo,
                        label=clean(label),
                        action=clean(action_text),
                        source=f"openbox:{filename}",
                    )
                )
                pending_label = None
            else:
                pending_label = None
                walk(child)

    walk(root)
    return entries


def parse_openbox() -> list[Entry]:
    keyboard, mouse = openbox_files()
    entries = openbox_walk(_xml_root(keyboard), keyboard.name) if keyboard.is_file() else []
    if mouse.is_file():
        seen: set[tuple[str, str]] = set()
        for entry in openbox_walk(_xml_root(mouse), mouse.name, mouse=True):
            key = (entry.combo, entry.label)
            if key not in seen:
                seen.add(key)
                entries.append(entry)
    return entries
