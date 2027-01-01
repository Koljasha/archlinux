"""CLI dispatcher for floating-window and layout operations."""

from __future__ import annotations

import sys
from collections.abc import Sequence

from . import layout as layout_cmd
from . import toggle_active, toggle_all

USAGE = (
    "usage: python3 -m wm_floating <toggle-all|toggle-active|layout> ...\n"
    "  toggle-all [i3|sway|hyprland|niri]\n"
    "  toggle-active [i3|sway|hyprland|niri]\n"
    "  layout <i3|sway> [toggle|state]"
)


def main(argv: Sequence[str] | None = None) -> int:
    """Dispatch one subcommand and propagate its exit status."""
    args = list(sys.argv[1:] if argv is None else argv)
    if not args:
        print(USAGE, file=sys.stderr)
        return 2
    command, rest = args[0], args[1:]
    if command == "toggle-all":
        return toggle_all.main(rest)
    if command == "toggle-active":
        return toggle_active.main(rest)
    if command == "layout":
        return layout_cmd.main(rest)
    print(USAGE, file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
