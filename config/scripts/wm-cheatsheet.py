#!/usr/bin/env python3
"""CLI шпаргалки горячих клавиш WM: `--format rofi` (Pango) или `--format json`."""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import asdict
from pathlib import Path
from xml.sax.saxutils import escape

sys.path.insert(0, str(Path(__file__).resolve().parent))

from wm_cheatsheet_i18n import polish_entries
from wm_cheatsheet_labels import WMS, CheatsheetError, Entry
from wm_cheatsheet_parsers import parse_i3_like, parse_niri, parse_openbox
from wm_cheatsheet_runtime import parse_hyprland, parse_qtile


def render_rofi(entries: list[Entry]) -> str:
    """Pango-разметка для `rofi -dmenu -markup-rows`: заголовки и строки."""
    lines: list[str] = []
    current: str | None = None
    for e in entries:
        if e.section != current:
            current = e.section
            lines.append(f'<span foreground="#e5e9f0"><b>{escape(current)}</b></span>')
        lines.append(
            f'<span foreground="#99d3ff"><b>{escape(e.combo)}</b></span>  {escape(e.label)}'
        )
    return "\n".join(lines) + ("\n" if lines else "")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Шпаргалка горячих клавиш WM")
    parser.add_argument("--wm", choices=WMS, required=True, help="оконный менеджер")
    parser.add_argument("--format", choices=("rofi", "json"), default="rofi")
    args = parser.parse_args(argv)

    adapters = {
        "i3": lambda: parse_i3_like("i3", Path.home() / ".config/i3/config"),
        "sway": lambda: parse_i3_like("sway", Path.home() / ".config/sway/config"),
        "hyprland": parse_hyprland,
        "qtile": parse_qtile,
        "niri": lambda: parse_niri(Path.home() / ".config/niri/config.kdl"),
        "openbox": parse_openbox,
    }
    try:
        entries = polish_entries(adapters[args.wm]())
    except CheatsheetError as exc:
        print(f"wm-cheatsheet: {exc}", file=sys.stderr)
        return 1
    if not entries:
        print(f"wm-cheatsheet: для {args.wm} не найдено ни одной комбинации", file=sys.stderr)
        return 1

    if args.format == "json":
        print(json.dumps([asdict(e) for e in entries], ensure_ascii=False, indent=2))
    else:
        sys.stdout.write(render_rofi(entries))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
