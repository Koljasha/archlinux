"""Группы (рабочие столы) Qtile: метки из settings.sh, раскладки и правила плавающих окон."""

import re
from pathlib import Path

from common import colors
from libqtile import layout
from libqtile.config import DropDown, Group, Match, ScratchPad

######### Группы #########

# Метки столов 1..10 — единый источник ~/.config/scripts/settings.sh
# (include в i3/sway + парсеры wm.sh/setbg.sh/Hyprland). Пробел убираем:
# имена групп в Qtile исторически без него.


def _load_labels():
    """Прочитать метки столов 1..10 из settings.sh (set $workspaceN)."""
    conf = Path.home() / ".config/scripts/settings.sh"
    labels = {}
    for line in conf.read_text().splitlines():
        match = re.match(r'^set \$workspace(\d+)\s+"(.*)"$', line)
        if match:
            labels[int(match.group(1))] = match.group(2).rstrip()
    return labels, conf


LABELS, LABELS_CONF = _load_labels()


def label(num):
    """Вернуть метку стола по номеру; при отсутствии — RuntimeError."""
    if num not in LABELS:
        raise RuntimeError(f"groups.py: нет метки стола {num} в {LABELS_CONF}")
    return LABELS[num]


groups = [
    Group(label(1)),
    Group(label(2)),
    Group(label(3)),
    Group(label(4)),
    Group(label(5), matches=Match(wm_class=re.compile(r"^(firefox)$")), layout="max"),
    Group(
        label(6),
        matches=Match(wm_class=re.compile(r"^(md[.]obsidian[.]Obsidian|Obsidian|[Pp]cmanfm)$")),
        layout="max",
    ),
    Group(label(7), matches=Match(wm_class=re.compile(r"^(vlc)$")), layout="max"),
    Group(
        label(8),
        matches=Match(
            wm_class=re.compile(r"^(transmission\-gtk|com\.transmissionbt\.transmission)$")
        ),
        layout="max",
    ),
    Group(
        label(9),
        matches=Match(
            wm_class=re.compile(
                r"^(VirtualBox\ Manager|VirtualBox\ Machine|Gnome\-boxes|TelegramDesktop|org\.telegram\.desktop)$"
            )
        ),
        layout="max",
    ),
    Group(
        label(10),
        matches=Match(
            wm_class=re.compile(
                r"^(org\.remmina\.Remmina|xfreerdp|gvncviewer|Google\-chrome|google-chrome)$"
            )
        ),
        layout="max",
    ),
    ScratchPad(
        "scratchpad",
        [
            DropDown("terminal", "alacritty", opacity=0.95, height=0.45),
        ],
    ),
]

######### Раскладки #########

layouts = [
    layout.Columns(
        # stacked-колонка (W-e toggle_split) — аналог группы; цвета как
        # group.col border_active/inactive в Hyprland (#ffff00/#ffff0080).
        # Обычные split/focus рамки не меняем (border_focus gray, border_normal dark_gray).
        border_focus=[colors["gray"], colors["gray"]],
        border_focus_stack=["#ffff00", "#ffff00"],
        border_normal=[colors["dark_gray"], colors["dark_gray"]],
        border_normal_stack=["#ffff0080", "#ffff0080"],
        border_width=1,
        margin=3,
        grow_amount=5,
    ),
    layout.Max(margin=1),
]

floating_layout = layout.Floating(
    float_rules=[
        # Класс и имя X-клиента можно посмотреть через `xprop`.
        *layout.Floating.default_float_rules,
        Match(wm_class=re.compile(r"^(Terminator|terminator)$")),
        Match(wm_class=r"^(Gnome\-screenshot)$"),
        Match(wm_class=re.compile(r"^(gnome\-calculator|org\.gnome\.Calculator)$")),
        Match(wm_class=re.compile(r"^(pinentry\-gtk|Pinentry\-gtk)$")),
        # Match(wm_class=r"^(Gvim)$"),
        # Match(wm_class=r"^(torbrowser\-launcher)$"),
        # Match(wm_class=r"^(isaac\-ng\.exe)$"),
    ],
    border_focus=[colors["gray"], colors["gray"]],
    border_normal=[colors["dark_gray"], colors["dark_gray"]],
    border_width=1,
)
