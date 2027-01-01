"""CLI dispatcher for cascade state helpers and the i3/sway listener."""

from __future__ import annotations

import sys
from collections.abc import Sequence

from . import bar_state, focus_next, hypr_open, listener

USAGE = (
    "usage: python3 -m wm_cascade <listen|bar-state|hypr-open|focus-next> ...\n"
    "  listen <i3|sway>\n"
    "  bar-state waybar <niri|hyprland|sway> | bar-state polybar i3\n"
    "  hypr-open --append-only <window-address> <ws> | --sync\n"
    "  focus-next sway"
)


def main(argv: Sequence[str] | None = None) -> int:
    """Dispatch one subcommand and propagate its exit status."""
    args = list(sys.argv[1:] if argv is None else argv)
    if not args:
        print(USAGE, file=sys.stderr)
        return 2
    command, rest = args[0], args[1:]
    if command == "listen":
        return listener.main(rest)
    if command == "bar-state":
        return bar_state.main(rest)
    if command == "hypr-open":
        return hypr_open.main(rest)
    if command == "focus-next":
        return focus_next.main(rest)
    print(USAGE, file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
