"""Панель Qtile: виджеты, кастомные обёртки (громкость, диск, polling) и конфигурация my_bar."""

import atexit
import os
import subprocess
import threading
import time
from typing import ClassVar

from libqtile import bar, qtile, widget

from common import IS_WAYLAND, cascade_active_now, colors, scripts, toggle_floating_all_now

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
        """Инициализация: дефолты, интервал polling'а и клик Button1 -> execute."""
        super().__init__(**config)
        self.add_defaults(MyGenPollText.defaults)

        # Удобно вынести в переменную — так проще подменять при тестах
        self.execute_polling_interval = 0.1

        if self.execute:
            self.add_callbacks({"Button1": self.do_execute})

    def do_execute(self):
        """Запустить команду execute по клику и обновить виджет после завершения."""
        self._process = subprocess.Popen(self.execute, shell=True)
        self.timeout_add(self.execute_polling_interval, self._refresh_count)

    def _refresh_count(self):
        """Дождаться завершения процесса и перезапустить timer виджета."""
        if self._process.poll() is None:
            self.timeout_add(self.execute_polling_interval, self._refresh_count)
        else:
            self.timer_setup()


class _VolumeState:
    """Разделяемое состояние: один watcher и один кэш на все MyVolume."""

    def __init__(self):
        """Создать разделяемое состояние: локи, кэш, watcher и флаг dirty."""
        self.lock = threading.Lock()  # защита флага dirty
        self.refresh_lock = threading.Lock()  # защита от двойного fork'а
        self.dirty = True  # первая отрисовка — сразу прочитать громкость
        self.cache = ""
        self.last_refresh = 0.0
        self.watcher = None
        self.fallback_interval = 2.0  # страховка, если событие потеряно/умер watcher


class _VolumeWatcher(threading.Thread):
    """Один daemon-поток: слушает `pactl subscribe`, выставляет state.dirty.

    Не блокирует event loop Qtile: чтение строк идёт в отдельном потоке,
    единственное действие — выставление флага под локом. Исключения
    (pactl отсутствует, соединение оборвалось) обрабатываются в run().
    """

    def __init__(self, state):
        """Создать daemon-поток pactl subscribe и зарегистрировать stop в atexit."""
        super().__init__(daemon=True, name="qtile-volume-watcher")
        self.state = state
        self.stop_event = threading.Event()
        self.proc = None
        self.proc_lock = threading.Lock()
        # При check/обычном выходе daemon-поток умрёт вместе с процессом, но его
        # дочерний pactl мог бы остаться сиротой — закрываем его явно.
        atexit.register(self.stop)

    def stop(self):
        """Остановить поток: выставить флаг и завершить дочерний pactl."""
        self.stop_event.set()
        self._kill_proc()

    def run(self):
        """Слушать события pactl subscribe и помечать состояние грязным под локом."""
        while not self.stop_event.is_set():
            try:
                with self.proc_lock:
                    if self.stop_event.is_set():
                        break
                    self.proc = subprocess.Popen(
                        ["pactl", "subscribe"],
                        stdout=subprocess.PIPE,
                        stderr=subprocess.DEVNULL,
                        text=True,
                    )
                stdout = self.proc.stdout
                if stdout is None:
                    raise ValueError("pactl subscribe: нет stdout")
                for line in stdout:
                    if self.stop_event.is_set():
                        break
                    # "Event 'change' on sink #0", new/remove, on server — всё сюда.
                    if line.startswith("Event ") and (" on sink" in line or " on server" in line):
                        with self.state.lock:
                            self.state.dirty = True
            except (OSError, ValueError):
                # pactl отсутствует или поток вывода закрылся.
                pass
            finally:
                self._kill_proc()
            if not self.stop_event.is_set():
                # Не крутиться в горячем цикле, если pactl постоянно падает.
                self.stop_event.wait(1.0)

    def _kill_proc(self):
        """Завершить дочерний pactl: terminate, затем kill по таймауту."""
        with self.proc_lock:
            proc = self.proc
            self.proc = None
        if proc is None:
            return
        if proc.poll() is None:
            proc.terminate()
        try:
            proc.wait(timeout=1)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait()


def _volume_state() -> _VolumeState:
    """Состояние живёт на ядре qtile: оно переживает reload конфига.

    Классы и глобалы bar.py при reload пересоздаются importlib.reload(),
    поэтому держать watcher там нельзя — копили бы process'ы pactl subscribe.
    """
    state = getattr(qtile, "_myvolume_state", None)
    if state is None:
        state = _VolumeState()
        qtile._myvolume_state = state  # ty: ignore[invalid-assignment]
    return state


class MyVolume(widget.GenPollText):
    """
    widget.GenPollText для громкости; слово Muted выводится серым.

    Вместо 10 форков volume.sh в секунду: один `pactl subscribe` помечает
    состояние «грязным», а poll() читает кэш и запускает volume.sh только
    при реальном изменении (или раз в 2 с как страховка). Тики дешёвые.
    """

    def __init__(self, **config):
        """Подключиться к общему состоянию и запустить watcher при необходимости."""
        super().__init__(**config)
        self._state = _volume_state()
        with self._state.lock:
            watcher = self._state.watcher
            if watcher is None or not watcher.is_alive():
                self._state.watcher = _VolumeWatcher(self._state)
                self._state.watcher.start()

    def poll(self):
        """Вернуть кэш громкости, обновив его по событию или раз в fallback_interval."""
        state = self._state
        with state.refresh_lock:  # два экземпляра не форкат одновременно
            with state.lock:
                need_refresh = (
                    state.dirty or time.monotonic() - state.last_refresh > state.fallback_interval
                )
                if need_refresh:
                    # Сбрасываем до вызова volume.sh: событие, пришедшее во время
                    # команды, выставит dirty заново и не потеряется до фолбэка.
                    state.dirty = False
            cache = None
            if need_refresh:
                try:
                    cache = subprocess.check_output([scripts["volume"]]).decode("utf-8").strip()
                except (OSError, subprocess.SubprocessError):
                    pass  # оставляем последнее удачно прочитанное значение
            with state.lock:
                if cache is not None:
                    state.cache = cache
                if need_refresh:
                    state.last_refresh = time.monotonic()
                return state.cache

    def update(self, text):
        """Обновить текст виджета: 'Muted' вывести серым цветом."""
        super().update(text)
        if self.text == "Muted":
            self.text = f"<span color='{colors['gray']}'>Mute</span>"


class MyDF(widget.DF):
    """
    widget.DF с {us} — место, занятое пользователем
    """

    def poll(self):
        """Переопределить poll: добавить {us} (занято пользователем) в формат."""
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


class MyLayout(widget.GenPollText):
    """Жёлтый глиф раскладки окон вместо нативного белого PNG CurrentLayout."""

    def poll(self):
        """Вернуть  (U+F2D0) для max, иначе  (U+F0DB)."""
        # ty: ignore[missing-union-attribute]
        return "" if qtile.current_layout.name == "max" else ""


def _cascade_indicator():
    """ красный при активном каскаде, иначе жёлтый (как остальные виджеты)."""
    color = colors["red"] if cascade_active_now() else colors["yellow"]
    return f"<span color='{color}'></span>"


my_bar = bar.Bar(
    [
        # Слева
        widget.Spacer(length=5),
        widget.TextBox(
            fmt=f"<span color='{colors['red']}'></span> {{}}",
            mouse_callbacks={"Button1": lambda: qtile.spawn(f"{scripts['menu']}")},  # ty: ignore[missing-union-attribute]
            padding=1,
        ),
        widget.Sep(padding=3),
        widget.Image(
            filename=os.path.expanduser("~/.config/qtile/icons/wm/qtile_badge-symbolic.svg"),
            scale=True,
            margin=6,
            mouse_callbacks={
                "Button1": lambda: qtile.spawn(  # ty: ignore[missing-union-attribute]
                    os.path.expanduser("~/.config/scripts/wm-cheatsheet.sh")
                )
            },
        ),
        widget.Sep(padding=3),
        MyLayout(
            update_interval=0.5,
            fmt=f"<span color='{colors['yellow']}'>{{}}</span>",
            mouse_callbacks={
                "Button1": lambda: qtile.next_layout(),  # ty: ignore[missing-union-attribute]
                "Button3": lambda: qtile.prev_layout(),  # ty: ignore[missing-union-attribute]
            },
            padding=1,
        ),
        widget.Sep(padding=3),
        widget.Spacer(length=5),
        MyGenPollText(
            func=_cascade_indicator,
            update_interval=0.5,
            mouse_callbacks={"Button1": lambda: toggle_floating_all_now(qtile)},
            padding=1,
        ),
        widget.Sep(padding=1),
        widget.Spacer(length=5),
        widget.TextBox(
            fmt=f"<span color='{colors['yellow']}'></span> {{}}",
            mouse_callbacks={
                "Button1": lambda: qtile.spawn(f"{scripts['workspaces']} change"),  # ty: ignore[missing-union-attribute]
                "Button3": lambda: qtile.spawn(f"{scripts['workspaces']} move"),  # ty: ignore[missing-union-attribute]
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
            fmt=f"<span color='{colors['red']}'></span> {{}}",
            padding=1,
        ),
        # widget.KeyboardLayout(configured_keyboards=['us','ru'],
        # display_map={'us':'us', 'ru':'ru'},
        # fmt="<span color='#bd2c40'></span> {}",
        # padding=1),
        widget.Sep(padding=5),
        MyVolume(
            # 0.25 с: тик — только чтение кэша, изменение видно по событию pactl
            # быстрее 0.5 с (раньше был форк volume.sh каждые 0.1 с).
            update_interval=0.25,
            mouse_callbacks={
                "Button1": lambda: qtile.spawn(f"{scripts['volume']} change"),  # ty: ignore[missing-union-attribute]
                "Button3": lambda: qtile.spawn("pactl set-sink-mute 0 toggle"),  # ty: ignore[missing-union-attribute]
                "Button4": lambda: qtile.spawn("pactl set-sink-volume 0 +2%"),  # ty: ignore[missing-union-attribute]
                "Button5": lambda: qtile.spawn("pactl set-sink-volume 0 -2%"),  # ty: ignore[missing-union-attribute]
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
        MyGenPollText(
            func=lambda: (
                subprocess.check_output([scripts["memory"], "compact"]).decode("utf-8").strip()
            ),
            update_interval=2,
            mouse_callbacks={"Button1": lambda: qtile.spawn("terminator -x htop")},  # ty: ignore[missing-union-attribute]
            fmt=f"<span color='{colors['yellow']}'></span> {{}}",
            padding=1,
        ),
        widget.Sep(padding=5),
        MyDF(
            format="{us}{m}•{s}{m}",
            visible_on_warn=False,
            warn_space=10,
            update_interval=10,
            mouse_callbacks={"Button1": lambda: qtile.spawn("terminator -x ncdu")},  # ty: ignore[missing-union-attribute]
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
            update_interval=1800,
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
            mouse_callbacks={"Button1": lambda: qtile.spawn(scripts["calendar"])},  # ty: ignore[missing-union-attribute]
            fmt=" {}",
            padding=1,
        ),
        widget.Sep(padding=5),
        widget.StatusNotifier() if IS_WAYLAND else widget.Systray(padding=1),
        widget.Spacer(length=5),
        # qtile-extras — сторонний набор дополнительных виджетов (AUR), не используется: https://qtile-extras.readthedocs.io/
    ],
    background=colors["dark_gray"],
    size=25,
    margin=(1, 1, 1, 1),  # [С В Ю З]
    opacity=0.95,
)
