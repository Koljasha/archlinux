import subprocess

from bar import extension_defaults, my_bar, widget_defaults  # noqa: F401
from common import scripts
from groups import floating_layout, groups, layouts  # noqa: F401
from keys import keys, mouse  # noqa: F401
from libqtile import hook, qtile
from libqtile.config import Screen

######### Общее #########


@hook.subscribe.startup_once
def autostart():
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
            if window.defunct or qtile.current_window is window:  # ty: ignore[missing-union-attribute]
                return
            window.urgent = True
            hook.fire("client_urgent_hint_changed", window)

        qtile.call_later(0.2, mark)  # ty: ignore[missing-union-attribute]
    else:
        if qtile.current_window is None or qtile.current_window.wid != window.wid:
            atom = {qtile.core.conn.atoms["_NET_WM_STATE_DEMANDS_ATTENTION"]}
            prev_state = set(window.window.get_property("_NET_WM_STATE", "ATOM", unpack=int))
            new_state = prev_state | atom
            window.window.set_property("_NET_WM_STATE", list(new_state))


######### Wayland #########
# Специфика Wayland-бэкенда: gsimplecal под часами и настройки устройств.
# Документация: https://docs.qtile.org/en/latest/manual/wayland.html
if qtile.core.name == "wayland":
    from libqtile.backend.wayland import InputConfig
    from libqtile.log_utils import logger

    @hook.subscribe.client_managed
    def place_gsimplecal(window):
        """Поставить gsimplecal под виджетом часов.

        gsimplecal (XWayland) просит позицию по X11, qtile её игнорирует и
        центрирует окно. Ждём появления окна и ставим его сами.
        """

        def move():
            try:
                wm_class = str(getattr(window, "wm_class", "") or "").lower()
                name = str(getattr(window, "name", "") or "").lower()
                if "gsimplecal" not in wm_class and "gsimplecal" not in name:
                    return
                if not window.floating:
                    window.toggle_floating()
                screen = qtile.current_screen
                bar = screen.top
                clock = next((w for w in bar.widgets if w.__class__.__name__ == "Clock"), None)
                width = window.width or 180
                if clock is not None:
                    x = clock.offsetx + (clock.width - width) // 2
                else:
                    x = screen.width - width - 40
                x = max(0, min(x, screen.width - width))
                window.set_position_floating(x, bar.height + 15)
            except Exception:  # noqa: BLE001 — хук не должен ломать WM
                logger.exception("Не удалось позиционировать gsimplecal")

        qtile.call_later(0.2, move)

    # Устройства и раскладка. Список устройств: qtile cmd-obj -o core -f get_inputs
    wl_input_rules = {
        # Мышь
        "1149:4128:Kensington Expert Mouse": InputConfig(
            pointer_accel=0.10,
            scroll_method="on_button_down",
            scroll_button=0x111,  # BTN_RIGHT = 273 в linux/input-event-codes.h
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
screens = [
    Screen(top=my_bar)
    if qtile.core.name == "x11"
    else Screen(
        top=my_bar, wallpaper="/usr/share/backgrounds/archlinux/simple.png", wallpaper_mode="fill"
    )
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
