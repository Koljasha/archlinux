"""Таблица горячих клавиш и мыши Qtile: Key/KeyChord/Drag/Click и биндинги по группам."""

import os

from common import (
    IS_WAYLAND,
    alt,
    alt_tab_next,
    decrease_gaps,
    grow_down_5,
    grow_left_5,
    grow_right_5,
    grow_up_5,
    increase_gaps,
    mod,
    move_next_group,
    move_prev_group,
    scripts,
    toggle_floating_all_now,
    toggle_floating_uniform,
    toggle_minimize,
    x11_only,
)
from groups import groups
from libqtile.config import Click, Drag, Key, KeyChord
from libqtile.lazy import lazy

######### Горячие клавиши #########

keys = [
    ######### Основное #########
    # Закрыть активное окно
    Key([mod, "shift"], "q", lazy.window.kill(), desc="Закрыть активное окно"),
    # Перезагрузить | Перезапустить Qtile
    Key([mod, "shift"], "r", lazy.reload_config(), desc="Перезагрузить конфигурацию Qtile"),
    # Перезапустить Qtile (Wayland: restart не поддерживается бэкендом)
    *x11_only(Key([mod, "control"], "r", lazy.restart(), desc="Перезапустить Qtile")),
    # Меню выхода
    Key(
        [mod, "shift"], "p", lazy.spawn(scripts["power"]), desc="Выход | Перезагрузка | Выключение"
    ),
    Key([mod, "control"], "p", lazy.shutdown(), desc="Завершить Qtile"),
    # Перезапуск Picom
    *x11_only(Key([mod], "p", lazy.spawn(scripts["picom_restart"]), desc="Перезапустить Picom")),
    # Голосовой ввод
    Key([mod], "Insert", lazy.spawn(scripts["voice_dictation"]), desc="Голосовой ввод"),
    Key([mod], "F1", lazy.spawn(scripts["voice_dictation"]), desc="Голосовой ввод"),
    # Блокировка экрана (Wayland — swaylock, X11 — i3lock)
    Key([mod], "Pause", lazy.spawn(scripts["lock"]), desc="Блокировка экрана"),
    # Блокировка клавиатуры (только X11)
    *x11_only(
        Key([mod, "shift"], "Pause", lazy.spawn(scripts["kblock"]), desc="Блокировка клавиатуры")
    ),
    # Сменить обои
    Key(
        [mod, "control"],
        "b",
        lazy.spawn(scripts["setbg"]),
        desc="Сменить обои",
    ),
    # Убить окно
    *x11_only(Key([alt, "control"], "Delete", lazy.spawn("xkill"), desc="Закрыть окно")),
    # Перезагрузка системы
    Key(
        [mod, alt, "control"],
        "Delete",
        lazy.spawn("systemctl -i reboot"),
        desc="Перезагрузить систему",
    ),
    # Сменить руку мыши
    *x11_only(
        Key(
            [mod, "control"],
            "m",
            lazy.spawn(scripts["mouse_right_left"]),
            desc="Сменить руку мыши",
        )
    ),
    # Сменить кнопку прокрутки мыши
    *x11_only(
        Key(
            [mod, "shift"],
            "m",
            lazy.spawn(scripts["mouse_scrolling_button"]),
            desc="Сменить кнопку прокрутки мыши",
        )
    ),
    ######### Меню #########
    Key([mod], "d", lazy.spawn("dmenu_run -b -i"), desc="Запустить dmenu"),
    Key([mod], "grave", lazy.spawn(scripts["menu"]), desc="Меню"),
    Key(
        [mod, "shift"],
        "slash",
        lazy.spawn(os.path.expanduser("~/.config/scripts/wm-cheatsheet.sh")),
        desc="Шпаргалка клавиш",
    ),
    Key([mod], "a", lazy.spawn("rofi -show drun"), desc="Запустить rofi drun"),
    Key([mod, "shift"], "a", lazy.spawn("rofi -show run"), desc="Запустить rofi run"),
    Key([mod], "Tab", lazy.spawn("rofi -show window"), desc="Запустить rofi window"),
    ######### Меню управления #########
    # Яркость
    Key(
        [mod, "shift"], "z", lazy.spawn(f"{scripts['brightness']} change"), desc="Изменить яркость"
    ),
    Key(
        [mod, "control"],
        "t",
        lazy.spawn(f"{scripts['brightness_temperature']}"),
        desc="Изменить цветовую температуру",
    ),
    # Буфер обмена
    # редко затупливает, тогда:
    # systemctl --user restart clipmenud.service
    Key(
        [mod],
        "c",
        lazy.spawn(scripts["clipboard"] if IS_WAYLAND else "clipmenu"),
        desc="История буфера обмена",
    ),
    # Пароли
    Key([mod], "s", lazy.spawn(scripts["password"]), desc="Меню паролей"),
    Key(
        [mod, "shift"], "s", lazy.spawn(scripts["password_generate"]), desc="Меню генерации пароля"
    ),
    # Громкость
    Key([mod], "z", lazy.spawn(f"{scripts['volume']} change"), desc="Изменить громкость"),
    # Рабочие столы
    Key([mod], "x", lazy.spawn(f"{scripts['workspaces']} change"), desc="Сменить рабочий стол"),
    Key(
        [mod, "shift"],
        "x",
        lazy.spawn(f"{scripts['workspaces']} move"),
        desc="Переместить на рабочий стол",
    ),
    ######### Система #########
    # Управление громкостью
    Key(
        [], "XF86AudioRaiseVolume", lazy.spawn("pactl set-sink-volume 0 +5%"), desc="Громкость выше"
    ),
    Key(
        [], "XF86AudioLowerVolume", lazy.spawn("pactl set-sink-volume 0 -5%"), desc="Громкость ниже"
    ),
    Key([], "XF86AudioMute", lazy.spawn("pactl set-sink-mute 0 toggle"), desc="Выключить звук"),
    # Скриншот
    Key([], "Print", lazy.spawn(f"{scripts['screenshot']} full"), desc="Сделать скриншот"),
    Key([mod], "Print", lazy.spawn(f"{scripts['screenshot']} region"), desc="Сделать скриншот"),
    Key(
        [mod, "shift"],
        "Print",
        lazy.spawn(f"{scripts['screenshot']} edit"),
        desc="Сделать скриншот",
    ),
    # Key([], "Print", lazy.spawn("gnome-screenshot --interactive"), desc="Сделать скриншот"),
    # Уведомления
    Key([mod, "shift"], "n", lazy.spawn("dunstctl close-all"), desc="Закрыть уведомления"),
    Key([mod, "control"], "n", lazy.spawn("dunstctl history-pop"), desc="История уведомлений"),
    # VPN
    Key(
        [mod, "shift"],
        "v",
        lazy.spawn(f"{scripts['singbox']} change"),
        desc="Включить|Выключить VPN",
    ),
    # Key([mod, "shift"], "v", lazy.spawn(f"{scripts['wireguard']} change"), desc="Включить|Выключить VPN"),
    # Key([mod, "shift"], "v", lazy.spawn(f"{scripts['openvpn']} change"), desc="Включить|Выключить VPN"),
    # Обновление системы
    Key([mod, "shift"], "u", lazy.spawn(f"{scripts['updates']} change"), desc="Обновление системы"),
    ######### Приложения #########
    # Терминал
    Key([mod], "Return", lazy.spawn(f"{scripts['shell']} alacritty"), desc="Терминал Alacritty"),
    Key(
        [mod, "shift"],
        "Return",
        lazy.spawn(f"{scripts['shell']} terminator"),
        desc="Терминал Terminator",
    ),
    Key(
        [mod, "control"],
        "Return",
        lazy.spawn("alacritty --command ranger"),
        desc="Файловый менеджер Ranger",
    ),
    # Браузер
    Key([mod], "b", lazy.spawn("firefox"), desc="Браузер Firefox"),
    # Монитор процессов Htop
    Key([mod], "t", lazy.spawn("terminator -x htop"), desc="Монитор процессов Htop"),
    # Fn-клавиши
    Key([], "XF86Explorer", lazy.spawn("pcmanfm"), desc="Файловый менеджер PcmanFm"),
    Key([], "XF86HomePage", lazy.spawn("google-chrome-stable"), desc="Браузер Chrome"),
    Key([], "XF86Mail", lazy.spawn("obsidian"), desc="Заметки Obsidian"),
    Key([], "XF86Tools", lazy.spawn("Telegram"), desc="Мессенджер Telegram"),
    Key([], "XF86Calculator", lazy.spawn("gnome-calculator"), desc="Калькулятор"),
    # Key([], "XF86Search", lazy.spawn("google-chrome-stable"), desc="Google Chrome"),
    ######### Окна #########
    # Переключение между окнами
    Key([mod], "Left", lazy.layout.left(), desc="Фокус влево"),
    Key([mod], "h", lazy.layout.left(), desc="Фокус влево"),
    Key([mod], "Down", lazy.layout.down(), desc="Фокус вниз"),
    Key([mod], "j", lazy.layout.down(), desc="Фокус вниз"),
    Key([mod], "Up", lazy.layout.up(), desc="Фокус вверх"),
    Key([mod], "k", lazy.layout.up(), desc="Фокус вверх"),
    Key([mod], "Right", lazy.layout.right(), desc="Фокус вправо"),
    Key([mod], "l", lazy.layout.right(), desc="Фокус вправо"),
    # Перемещение окон между колонками или вверх/вниз в текущем стеке.
    # Перемещение за границу в раскладке Columns создаёт новую колонку.
    Key([mod, "shift"], "Left", lazy.layout.shuffle_left(), desc="Переместить окно влево"),
    Key([mod, "shift"], "h", lazy.layout.shuffle_left(), desc="Переместить окно влево"),
    Key([mod, "shift"], "Down", lazy.layout.shuffle_down(), desc="Переместить окно вниз"),
    Key([mod, "shift"], "j", lazy.layout.shuffle_down(), desc="Переместить окно вниз"),
    Key([mod, "shift"], "Up", lazy.layout.shuffle_up(), desc="Переместить окно вверх"),
    Key([mod, "shift"], "k", lazy.layout.shuffle_up(), desc="Переместить окно вверх"),
    Key([mod, "shift"], "Right", lazy.layout.shuffle_right(), desc="Переместить окно вправо"),
    Key([mod, "shift"], "l", lazy.layout.shuffle_right(), desc="Переместить окно вправо"),
    # Изменение размера окон. Если окно у края экрана, а направление —
    # к краю, окно будет уменьшаться.
    Key([mod, "control"], "Left", grow_left_5(), desc="Расширить окно влево"),
    Key([mod, "control"], "h", grow_left_5(), desc="Расширить окно влево"),
    Key([mod, "control"], "Down", grow_down_5(), desc="Расширить окно вниз"),
    Key([mod, "control"], "j", grow_down_5(), desc="Расширить окно вниз"),
    Key([mod, "control"], "Up", grow_up_5(), desc="Расширить окно вверх"),
    Key([mod, "control"], "k", grow_up_5(), desc="Расширить окно вверх"),
    Key([mod, "control"], "Right", grow_right_5(), desc="Расширить окно вправо"),
    Key([mod, "control"], "l", grow_right_5(), desc="Расширить окно вправо"),
    # или
    KeyChord(
        [mod, "shift"],
        "space",
        [
            Key([], "Left", grow_left_5(), desc="Расширить окно влево"),
            Key([], "h", grow_left_5(), desc="Расширить окно влево"),
            Key([], "Down", grow_down_5(), desc="Расширить окно вниз"),
            Key([], "j", grow_down_5(), desc="Расширить окно вниз"),
            Key([], "Up", grow_up_5(), desc="Расширить окно вверх"),
            Key([], "k", grow_up_5(), desc="Расширить окно вверх"),
            Key([], "Right", grow_right_5(), desc="Расширить окно вправо"),
            Key([], "l", grow_right_5(), desc="Расширить окно вправо"),
            Key([], "Return", lazy.ungrab_chord()),  # выход из режима аккорда (Esc)
            Key([mod, "shift"], "space", lazy.ungrab_chord()),  # выход из режима аккорда (Esc)
        ],
        mode=True,
        name="  ",
    ),
    Key([mod], "space", lazy.layout.normalize(), desc="Сбросить размеры всех окон"),
    Key([alt], "Tab", lazy.function(alt_tab_next), desc="Передать фокус другому окну"),
    Key([mod], "m", toggle_minimize(), desc="Свернуть/развернуть окно"),
    ######### Раскладки #########
    Key([mod], "w", lazy.next_layout(), desc="Переключить раскладку"),
    Key([mod], "e", lazy.layout.toggle_split(), desc="Переключить split/unsplit стека"),
    Key([mod, "shift"], "f", toggle_floating_uniform(), desc="Переключить плавающий режим"),
    Key(
        [mod, "control"],
        "o",
        lazy.window.toggle_fullscreen(),
        desc="Переключить полноэкранный режим",
    ),
    Key(
        [mod, "control"],
        "f",
        lazy.function(toggle_floating_all_now),
        desc="Каскад всех окон",
    ),
    KeyChord(
        [mod, "control"],
        "space",
        [
            Key([], "Down", increase_gaps(), desc="Увеличить отступы"),
            Key([], "Right", increase_gaps(), desc="Увеличить отступы"),
            Key([], "Up", decrease_gaps(), desc="Уменьшить отступы"),
            Key([], "Left", decrease_gaps(), desc="Уменьшить отступы"),
            Key([], "Return", lazy.ungrab_chord()),  # выход из режима аккорда (Esc)
            Key([mod, "control"], "space", lazy.ungrab_chord()),  # выход из режима аккорда (Esc)
        ],
        mode=True,
        name="  ",
    ),
    ######### Рабочие столы #########
    Key([alt, "control"], "Left", lazy.screen.prev_group(skip_empty=True), desc="Сменить группу"),
    Key([alt, "control"], "h", lazy.screen.prev_group(skip_empty=True), desc="Сменить группу"),
    Key([alt, "control"], "Right", lazy.screen.next_group(skip_empty=True), desc="Сменить группу"),
    Key([alt, "control"], "l", lazy.screen.next_group(skip_empty=True), desc="Сменить группу"),
    Key([alt, "control"], "Down", move_prev_group(), desc="Переместить окно в предыдущую группу"),
    Key([alt, "control"], "j", move_prev_group(), desc="Переместить окно в предыдущую группу"),
    Key([alt, "control"], "Up", move_next_group(), desc="Переместить окно в следующую группу"),
    Key([alt, "control"], "k", move_next_group(), desc="Переместить окно в следующую группу"),
    Key([mod], "backspace", lazy.group["scratchpad"].dropdown_toggle("terminal"), desc="Скретчпад"),
    ######### Мышь на клавиатуре #########
    *x11_only(
        KeyChord(
            [mod],
            "Home",
            [
                Key(
                    [],
                    "Left",
                    lazy.spawn("xdotool mousemove_relative -- -50 0"),
                    desc="Мышь влево",
                ),
                Key(
                    ["shift"],
                    "Left",
                    lazy.spawn("xdotool mousemove_relative -- -10 0"),
                    desc="Мышь влево",
                ),
                Key(
                    ["control"],
                    "Left",
                    lazy.spawn("xdotool mousemove_relative -- -250 0"),
                    desc="Мышь влево",
                ),
                Key(
                    [],
                    "Right",
                    lazy.spawn("xdotool mousemove_relative -- 50 0"),
                    desc="Мышь вправо",
                ),
                Key(
                    ["shift"],
                    "Right",
                    lazy.spawn("xdotool mousemove_relative -- 10 0"),
                    desc="Мышь вправо",
                ),
                Key(
                    ["control"],
                    "Right",
                    lazy.spawn("xdotool mousemove_relative -- 250 0"),
                    desc="Мышь вправо",
                ),
                Key(
                    [],
                    "Up",
                    lazy.spawn("xdotool mousemove_relative -- 0 -50"),
                    desc="Мышь вверх",
                ),
                Key(
                    ["shift"],
                    "Up",
                    lazy.spawn("xdotool mousemove_relative -- 0 -10"),
                    desc="Мышь вверх",
                ),
                Key(
                    ["control"],
                    "Up",
                    lazy.spawn("xdotool mousemove_relative -- 0 -250"),
                    desc="Мышь вверх",
                ),
                Key(
                    [],
                    "Down",
                    lazy.spawn("xdotool mousemove_relative -- 0 50"),
                    desc="Мышь вниз",
                ),
                Key(
                    ["shift"],
                    "Down",
                    lazy.spawn("xdotool mousemove_relative -- 0 10"),
                    desc="Мышь вниз",
                ),
                Key(
                    ["control"],
                    "Down",
                    lazy.spawn("xdotool mousemove_relative -- 0 250"),
                    desc="Мышь вниз",
                ),
                Key([], "Return", lazy.spawn("xdotool click 1"), desc="Левый клик мыши"),
                Key([], "Page_Up", lazy.spawn("xdotool click 4"), desc="Колесо мыши вверх"),
                Key([], "Page_Down", lazy.spawn("xdotool click 5"), desc="Колесо мыши вниз"),
                Key(
                    [],
                    "Insert",
                    lazy.spawn("xdotool click 9"),
                    desc="Дополнительная кнопка мыши",
                ),
                Key(
                    [],
                    "Delete",
                    lazy.spawn("xdotool click 8"),
                    desc="Дополнительная кнопка мыши",
                ),
                Key([mod], "Home", lazy.ungrab_chord()),  # выход из режима аккорда (Esc)
            ],
            mode=True,
            name="  ",
        )
    ),
]

######### Мышь #########

mouse = [
    Drag([mod], "Button1", lazy.window.set_position_floating(), start=lazy.window.get_position()),
    Drag([mod], "Button3", lazy.window.set_size_floating(), start=lazy.window.get_size()),
    Drag(
        [mod, "control"], "Button3", lazy.window.set_size_floating(), start=lazy.window.get_size()
    ),
    Click([mod], "Button4", lazy.window.bring_to_front()),
]


for i in groups[:-1]:  # без ScratchPad
    key = i.name.split(":")[0]
    key = key if len(key) == 1 else key[-1]
    name = i.name
    keys.extend(
        [
            Key([mod], key, lazy.group[name].toscreen(), desc=f"Переключиться на группу {name}"),
            Key(
                [mod, "shift"],
                key,
                lazy.window.togroup(name, switch_group=True),
                desc=f"Переместить активное окно в группу {name}",
            ),
        ]
    )
