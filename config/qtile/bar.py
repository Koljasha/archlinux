import os
import subprocess
from typing import ClassVar

import psutil
from common import colors, scripts
from libqtile import bar, qtile, widget

######### Панели #########

widget_defaults = {
    "font": "sans",
    "fontsize": 12,
    "padding": 3,
    "foreground": colors["light_blue"],
}
extension_defaults = widget_defaults.copy()

#
# Обёртки над виджетами
#


class MyGenPollText(widget.GenPollText):
    """
    widget.GenPollText с обновлением после клика (execute)
    """

    defaults: ClassVar = [
        ("execute", None, "Command to execute on click"),
    ]

    def __init__(self, **config):
        super().__init__(**config)
        self.add_defaults(MyGenPollText.defaults)

        # Удобно вынести в переменную — так проще подменять при тестах
        self.execute_polling_interval = 0.1

        if self.execute:
            self.add_callbacks({"Button1": self.do_execute})

    def do_execute(self):
        self._process = subprocess.Popen(self.execute, shell=True)
        self.timeout_add(self.execute_polling_interval, self._refresh_count)

    def _refresh_count(self):
        if self._process.poll() is None:
            self.timeout_add(self.execute_polling_interval, self._refresh_count)
        else:
            self.timer_setup()


class MyVolume(widget.GenPollText):
    # """
    # widget.GenPollText для громкости; слово Muted выводится серым
    # """
    def update(self, text):
        super().update(text)
        if self.text == "Muted":
            self.text = f"<span color='{colors['gray']}'>Mute</span>"


class MyMemory(widget.Memory):
    """
    widget.Memory с {UsedShared} — это MemUsed + Shmem
    """

    def poll(self):
        mem = psutil.virtual_memory()
        swap = psutil.swap_memory()
        val = {}
        val["MemUsed"] = mem.used / self.calc_mem
        val["MemTotal"] = mem.total / self.calc_mem
        val["MemFree"] = mem.free / self.calc_mem
        val["MemPercent"] = mem.percent
        val["Buffers"] = mem.buffers / self.calc_mem
        val["Active"] = mem.active / self.calc_mem
        val["Inactive"] = mem.inactive / self.calc_mem
        val["Shmem"] = mem.shared / self.calc_mem
        val["Slab"] = mem.slab / self.calc_mem
        val["SwapTotal"] = swap.total / self.calc_swap
        val["SwapFree"] = swap.free / self.calc_swap
        val["SwapUsed"] = swap.used / self.calc_swap
        val["SwapPercent"] = swap.percent
        val["mm"] = self.measure_mem
        val["ms"] = self.measure_swap

        val["UsedShared"] = val["MemUsed"] + val["Shmem"]
        return self.format.format(**val)


class MyDF(widget.DF):
    """
    widget.DF с {us} — место, занятое пользователем
    """

    def poll(self):
        statvfs = os.statvfs(self.partition)

        size = statvfs.f_frsize * statvfs.f_blocks // self.calc
        free = statvfs.f_frsize * statvfs.f_bfree // self.calc
        self.user_free = statvfs.f_frsize * statvfs.f_bavail // self.calc

        if self.visible_on_warn and self.user_free >= self.warn_space:
            text = ""
        else:
            text = self.format.format(
                p=self.partition,
                s=size,
                f=free,
                uf=self.user_free,
                m=self.measure,
                r=(size - self.user_free) / size * 100,
                us=size - free,
            )
        return text


my_bar = bar.Bar(
    [
        # Слева
        widget.Spacer(length=5),
        widget.TextBox(
            fmt=f"<span color='{colors['red']}'></span> {{}}",
            mouse_callbacks={"Button1": lambda: qtile.spawn("jgmenu_run")},
            padding=1,
        ),
        widget.Sep(padding=3),
        widget.CurrentLayout(mode="icon", scale=0.55, padding=5),
        widget.Sep(padding=3),
        widget.Spacer(length=5),
        widget.TextBox(
            fmt=f"<span color='{colors['yellow']}'></span> {{}}",
            mouse_callbacks={
                "Button1": lambda: qtile.spawn(f"{scripts['workspaces']} change"),
                "Button3": lambda: qtile.spawn(f"{scripts['workspaces']} move"),
            },
            padding=1,
        ),
        widget.Sep(padding=1),
        widget.Spacer(length=5),
        widget.GroupBox(
            hide_unused=True,
            disable_drag=True,
            borderwidth=1,
            this_current_screen_border=colors["gray"],
            padding=1,
        ),
        widget.Sep(padding=5),
        widget.Spacer(length=3),
        # По центру
        widget.TaskList(
            title_width_method="uniform",
            foreground=colors["white"],
            borderwidth=1,
            border=colors["gray"],
            padding=3,
        ),
        # Справа
        # клавиатурный аккорд: Мышь на клавиатуре
        widget.Chord(foreground=colors["light_blue"], background=colors["red"], padding=1),
        MyGenPollText(
            func=lambda: subprocess.check_output(scripts["keyboard"]).decode("utf-8").strip(),
            execute=f"{scripts['keyboard']} change",
            update_interval=1,
            fmt=f"<span color='{colors['red']}'></span> {{}}",
            padding=1,
        ),
        # widget.KeyboardLayout(configured_keyboards=['us','ru'],
        # display_map={'us':'us', 'ru':'ru'},
        # fmt="<span color='#bd2c40'></span> {}",
        # padding=1),
        widget.Sep(padding=5),
        MyVolume(
            func=lambda: subprocess.check_output(scripts["volume"]).decode("utf-8").strip(),
            update_interval=0.1,
            mouse_callbacks={
                "Button1": lambda: qtile.spawn("pactl set-sink-mute 0 toggle"),
                "Button3": lambda: qtile.spawn(f"{scripts['volume']} change"),
                "Button4": lambda: qtile.spawn("pactl set-sink-volume 0 +2%"),
                "Button5": lambda: qtile.spawn("pactl set-sink-volume 0 -2%"),
            },
            fmt=f"<span color='{colors['yellow']}'></span> {{}}",
            padding=3,
        ),
        widget.Sep(padding=5),
        MyGenPollText(
            func=lambda: subprocess.check_output(scripts["brightness"]).decode("utf-8").strip(),
            execute=f"{scripts['brightness']} change",
            update_interval=5,
            fmt=f"<span color='{colors['yellow']}'></span> {{}}",
            padding=1,
        ),
        widget.Sep(padding=5),
        widget.ThermalSensor(
            foreground=colors["light_blue"],
            tag_sensor="Package id 0",
            # format='{tag}: {temp:.1f}{unit}',
            fmt=f"<span color='{colors['yellow']}'></span> {{}}",
            padding=1,
        ),
        # widget.Sep(padding=5),
        # widget.CPU(format="{load_percent}%",
        # fmt="<span color='#ffb52a'></span> {}",
        # padding=1),
        widget.Sep(padding=5),
        MyMemory(
            format="{MemUsed: .2f}{mm} |{MemTotal: .2f}{mm}",
            measure_mem="G",
            mouse_callbacks={"Button1": lambda: qtile.spawn("terminator -x htop")},
            fmt=f"<span color='{colors['yellow']}'></span>{{}}",
            padding=1,
        ),
        widget.Sep(padding=5),
        MyDF(
            format="{us}{m} | {s}{m}",
            visible_on_warn=False,
            warn_space=10,
            update_interval=10,
            mouse_callbacks={"Button1": lambda: qtile.spawn("terminator -x ncdu")},
            fmt=f"<span color='{colors['yellow']}'></span> {{}}",
            padding=1,
        ),
        widget.Sep(padding=5),
        MyGenPollText(
            func=lambda: subprocess.check_output(scripts["singbox"]).decode("utf-8").strip(),
            execute=f"{scripts['singbox']} change",
            update_interval=5,
            padding=1,
        ),
        # MyGenPollText(func=lambda: subprocess.check_output(scripts["wireguard"]).decode("utf-8").strip(),
        # execute=f"{scripts['wireguard']} change",
        # update_interval=5,
        # padding=1),
        # MyGenPollText(func=lambda: subprocess.check_output(scripts["openvpn"]).decode("utf-8").strip(),
        # execute=f"{scripts['openvpn']} change",
        # update_interval=5,
        # padding=1),
        widget.Sep(padding=5),
        widget.CheckUpdates(
            distro="Arch_yay",
            execute="terminator -x yay -Su --removemake --cleanafter",
            update_interval=600,
            display_format="{updates} Updates",
            no_update_string="No Updates",
            colour_have_updates=colors["yellow"],
            colour_no_updates=colors["light_blue"],
            fmt=" {}",
            padding=1,
        ),
        widget.Sep(padding=5),
        widget.Clock(
            format="%A %Y-%m-%d %H:%M:%S",
            mouse_callbacks={"Button1": lambda: qtile.spawn("gsimplecal")},
            fmt=" {}",
            padding=1,
        ),
        widget.Sep(padding=5),
        widget.StatusNotifier() if qtile.core.name == "wayland" else widget.Systray(padding=1),
        widget.Spacer(length=5),
        # systray для X11 и StatusNotifier для Wayland
        # https://qtile-extras.readthedocs.io/en/stable/manual/ref/widgets.html#statusnotifier
        # yay -S qtile-extras python-dbus-fast
        # widget.Systray() \
        # if qtile.core.name == "x11" \
        # else widget.StatusNotifier(),
    ],
    background=colors["dark_gray"],
    size=25,
    margin=(1, 1, 1, 1),  # [С В Ю З]
    opacity=0.95,
)


