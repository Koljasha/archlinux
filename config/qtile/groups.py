import re

from common import colors
from libqtile import layout
from libqtile.config import DropDown, Group, Match, ScratchPad

######### Группы #########

groups = [
    Group("1: "),
    Group("2: "),
    Group("3: "),
    Group("4: ", matches=Match(wm_class=re.compile(r"^(md\.obsidian\.Obsidian)$")), layout="max"),
    Group("5: ", matches=Match(wm_class=re.compile(r"^(firefox)$")), layout="max"),
    Group("6: ", layout="max"),
    Group("7: ", matches=Match(wm_class=re.compile(r"^(vlc)$")), layout="max"),
    Group(
        "8: ",
        matches=Match(
            wm_class=re.compile(r"^(transmission\-gtk|com\.transmissionbt\.transmission)$")
        ),
        layout="max",
    ),
    Group(
        "9: ",
        matches=Match(
            wm_class=re.compile(
                r"^(VirtualBox\ Manager|VirtualBox\ Machine|Gnome\-boxes|TelegramDesktop|org\.telegram\.desktop)$"
            )
        ),
        layout="max",
    ),
    Group(
        "10: ",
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
        border_focus=[colors["gray"], colors["gray"]],
        border_focus_stack=[colors["light_gray"], colors["light_gray"]],
        border_normal=[colors["dark_gray"], colors["dark_gray"]],
        border_normal_stack=[colors["dark_gray"], colors["dark_gray"]],
        border_width=1,
        margin=3,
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


