import configparser
import os

from libqtile import qtile
from libqtile.lazy import lazy

mod = "mod4"
alt = "mod1"

# Backend текущего процесса qtile — единый источник для config/keys/bar.
IS_WAYLAND = qtile.core.name == "wayland"
IS_X11 = not IS_WAYLAND


def x11_only(*bindings):
    """Оставить биндинги только в X11-сессии (в Wayland они не объявляются)."""
    return [] if IS_WAYLAND else list(bindings)


#
# Палитра — единый источник: ~/.config/colorschemes/palette.ini
#
palette_path = os.path.expanduser("~/.config/colorschemes/palette.ini")
palette = configparser.ConfigParser(interpolation=None)
if not palette.read(palette_path):
    raise SystemExit(f"qtile: не найдена палитра {palette_path}")

colors = dict(palette["colors"])

scripts = {
    "autostart": os.path.expanduser("~/.config/qtile/autostart.sh"),
    "shell": os.path.expanduser("~/.config/scripts/shell.sh"),
    "power": os.path.expanduser("~/.config/scripts/power.sh"),
    "menu": os.path.expanduser("~/.config/scripts/menu.sh"),
    "calendar": os.path.expanduser("~/.config/scripts/calendar.sh"),
    "picom_restart": os.path.expanduser("~/.config/scripts/utils.sh picom"),
    "voice_dictation": os.path.expanduser("~/.local/opt/gigaam/dictate toggle"),
    "lock": os.path.expanduser("~/.config/scripts/utils.sh lock"),
    "kblock": os.path.expanduser("~/.config/scripts/kblock.py"),
    "brightness": os.path.expanduser("~/.config/scripts/brightness.sh"),
    "brightness_temperature": os.path.expanduser("~/.config/scripts/brightness.sh temperature"),
    "password": os.path.expanduser("~/.config/scripts/password.sh"),
    "password_generate": os.path.expanduser("~/.config/scripts/password.sh generate"),
    "volume": os.path.expanduser("~/.config/scripts/volume.sh"),
    "memory": os.path.expanduser("~/.config/scripts/memory.sh"),
    "workspaces": os.path.expanduser("~/.config/scripts/workspaces.sh"),
    "keyboard": os.path.expanduser("~/.config/scripts/keyboard.sh"),
    "clipboard": os.path.expanduser("~/.config/scripts/clipboard.sh"),
    "setbg": os.path.expanduser("~/.config/scripts/setbg.sh"),
    "mouse_right_left": os.path.expanduser("~/.config/scripts/mouse_utils.sh left_right"),
    "mouse_scrolling_button": os.path.expanduser("~/.config/scripts/mouse_utils.sh scroll_button"),
    "screenshot": os.path.expanduser("~/.config/scripts/screenshot.sh"),
    "updates": os.path.expanduser("~/.config/scripts/updates.sh"),
    "singbox": os.path.expanduser("~/.config/scripts/vpn_singbox.sh"),
    # "wireguard": os.path.expanduser("~/.config/scripts/vpn_wireguard.sh"),
    # "openvpn": os.path.expanduser("~/.config/scripts/vpn_openvpn.sh"),
}


@lazy.function
def increase_gaps(qtile):
    qtile.current_layout.margin += 5
    qtile.current_group.layout_all()


@lazy.function
def decrease_gaps(qtile):
    qtile.current_layout.margin = max(0, qtile.current_layout.margin - 5)
    qtile.current_group.layout_all()


@lazy.function
def move_prev_group(qtile):
    groups = qtile.groups[:-1]  # без ScratchPad
    index = groups.index(qtile.current_group)
    index = len(groups) - 1 if index == 0 else index - 1
    qtile.current_window.togroup(groups[index].name, switch_group=True)


@lazy.function
def move_next_group(qtile):
    groups = qtile.groups[:-1]  # без ScratchPad
    index = groups.index(qtile.current_group)
    index = 0 if index == len(groups) - 1 else index + 1
    qtile.current_window.togroup(groups[index].name, switch_group=True)


@lazy.function
def toggle_minimize(qtile):
    for window in qtile.current_group.windows:
        if hasattr(window, "toggle_minimize"):
            window.toggle_minimize()
