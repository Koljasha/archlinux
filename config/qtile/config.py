"""Точка входа конфигурации Qtile: хуки autostart/urgent, ввод Wayland, экраны и переменные WM."""

import subprocess

from libqtile import hook, qtile
from libqtile.config import Screen

from bar import extension_defaults, my_bar, widget_defaults  # noqa: F401
from common import cascade_client_killed, cascade_client_managed, scripts, startup_wallpaper
from groups import floating_layout, groups, layouts  # noqa: F401
from keys import keys, mouse  # noqa: F401

######### Общее #########


@hook.subscribe.startup_once
def autostart():
    """Запустить autostart.sh один раз при старте Qtile."""
    subprocess.run([scripts["autostart"]], check=False)


@hook.subscribe.client_managed
def make_urgent(window):
    """Пометить окно, требующее внимания.

    X11: выставить EWMH _NET_WM_STATE_DEMANDS_ATTENTION.
    Wayland: EWMH-атомов нет — ставим window.urgent и будим виджеты бара
    (фокус выставляется после client_managed, поэтому с задержкой).
    """
    if qtile.core.name == "wayland":

        def mark():
            """Отложенно пометить окно urgent и уведомить виджеты бара."""
            if window.defunct or qtile.current_window is window:  # ty: ignore[missing-union-attribute]
                return
            window.urgent = True
            hook.fire("client_urgent_hint_changed", window)

        qtile.call_later(0.2, mark)  # ty: ignore[missing-union-attribute]
    else:
        if qtile.current_window is None or qtile.current_window.wid != window.wid:  # ty: ignore[missing-union-attribute]
            atom = {qtile.core.conn.atoms["_NET_WM_STATE_DEMANDS_ATTENTION"]}  # ty: ignore[missing-union-attribute]
            prev_state = set(window.window.get_property("_NET_WM_STATE", "ATOM", unpack=int))
            new_state = prev_state | atom
            window.window.set_property("_NET_WM_STATE", list(new_state))


@hook.subscribe.client_managed
def cascade_new_window(window):
    """Окно при активном каскаде группы: 75% по центру, сверху и в фокусе."""
    cascade_client_managed(window)


@hook.subscribe.client_killed
def cascade_window_killed(window):
    """Убрать закрытое окно из состояния каскада."""
    cascade_client_killed(window)


######### Wayland #########
# Специфика Wayland-бэкенда: настройки устройств.
# Документация: https://docs.qtile.org/en/latest/manual/wayland.html
if qtile.core.name == "wayland":
    from libqtile.backend.wayland import InputConfig

    # Устройства и раскладка. Список устройств: qtile cmd-obj -o core -f get_inputs
    wl_input_rules = {
        # Мышь
        "1149:4128:Kensington Expert Mouse": InputConfig(
            pointer_accel=0.10,
            scroll_method="on_button_down",
            scroll_button=0x111,  # BTN_RIGHT = 273 в linux/input-event-codes.h
            # Скорость скролла в Qtile Wayland 0.37.1 не настраивается:
            # нет поля scroll_factor/ScrollPixelDistance в InputConfig.
            # Эталон X11 — ScrollPixelDistance 25 (70-trackball.conf);
            # в sway — scroll_factor 0.4 (input.conf). Перепроверить при
            # обновлении qtile / патче Wayland-бэкенда.
        ),
        # прочие (пример настройки для Elecom)
        "type:pointer": InputConfig(
            pointer_accel=-0.30,
            scroll_method="on_button_down",
            scroll_button=0x117,
        ),
        # Клавиатура
        "type:keyboard": InputConfig(
            kb_layout="us,ru",
            # переключение по Alt+Shift и лампа для получения раскладки в скрипте
            kb_options="grp:alt_shift_toggle,grp_led:scroll",
        ),
    }

######### Экраны #########

# Экран для X11 и Wayland
# Баг с обоями в X11:
# xcffib.ConnectionException при reload_config()
# Wayland: обои выбираются здесь — startup_once выполняется до IPC-сокета,
# поэтому cmd-obj set_wallpaper на старте ненадёжен (common.startup_wallpaper).
screens = [
    Screen(top=my_bar)
    if qtile.core.name == "x11"
    else Screen(top=my_bar, wallpaper=startup_wallpaper(), wallpaper_mode="fill")
]


######### Переменные конфигурации #########
# Документация: http://docs.qtile.org/en/latest/manual/config/index.html#configuration-variables

auto_fullscreen = True
bring_front_click = "floating_only"
cursor_warp = False
dgroups_app_rules = []
focus_on_window_activation = "urgent"
follow_mouse_focus = True
reconfigure_screens = True
auto_minimize = True
wmname = "Qtile"
