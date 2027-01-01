"""Общие данные и нормализация подписей/комбинаций для шпаргалки WM.

Модификаторы: W=Super, C=Ctrl, S=Shift, A=Alt; порядок W-C-S-A.
"""

from __future__ import annotations

import re
import shlex
from dataclasses import dataclass

WMS = ("i3", "sway", "hyprland", "qtile", "niri", "openbox")
MOD_ORDER = ("W", "C", "S", "A")
DEFAULT_SECTION = "Клавиши"
MOUSE_SECTION = "Мышь"

MOD_MAP = {
    "mod4": "W",
    "super": "W",
    "win": "W",
    "w": "W",
    "mod1": "A",
    "alt": "A",
    "a": "A",
    "control": "C",
    "ctrl": "C",
    "c": "C",
    "shift": "S",
    "s": "S",
}

KEY_MAP = {
    "return": "Return",
    "enter": "Return",
    "space": "Space",
    "escape": "Escape",
    "esc": "Escape",
    "backspace": "BackSpace",
    "tab": "Tab",
    "grave": "Grave",
    "minus": "Minus",
    "equal": "Equal",
    "bracketleft": "[",
    "bracketright": "]",
    "backslash": "\\",
    "semicolon": ";",
    "apostrophe": "'",
    "comma": ",",
    "period": ".",
    "slash": "/",
    "prior": "Page_Up",
    "next": "Page_Down",
    "page_up": "Page_Up",
    "page_down": "Page_Down",
    "pause": "Pause",
    "print": "Print",
    "insert": "Insert",
    "delete": "Delete",
    "home": "Home",
    "end": "End",
    "caps_lock": "Caps_Lock",
    "scroll_lock": "Scroll_Lock",
    "num_lock": "Num_Lock",
    "menu": "Menu",
    "left": "Left",
    "right": "Right",
    "up": "Up",
    "down": "Down",
}

MOUSE_MAP = {
    "mouse:272": "Mouse1",
    "mouse:273": "Mouse2",
    "mouse:274": "Mouse3",
    "mouse:275": "Mouse4",
    "mouse:276": "Mouse5",
    "button1": "Mouse1",
    "button2": "Mouse2",
    "button3": "Mouse3",
    "button4": "Mouse4",
    "button5": "Mouse5",
    "button6": "Mouse6",
    "button7": "Mouse7",
    "button8": "Mouse8",
    "button9": "Mouse9",
}

OPENBOX_MOUSE_BUTTONS = {
    "left": "Mouse1",
    "middle": "Mouse2",
    "right": "Mouse3",
    "up": "Mouse4",
    "down": "Mouse5",
}

SCRIPT_LABELS = {
    "menu.sh": "Меню",
    "calendar.sh": "Календарь",
    "volume.sh": "Громкость",
    "brightness.sh": "Яркость",
    "screenshot.sh": "Скриншот",
    "power.sh": "Меню питания",
    "updates.sh": "Обновление системы",
    "vpn-singbox.sh": "VPN",
    "vpn_openvpn.sh": "VPN (OpenVPN)",
    "vpn_wireguard.sh": "VPN (WireGuard)",
    "wm-floating.sh": "Плавающее окно",
    "setbg.sh": "Обои",
    "keyboard.sh": "Раскладка",
    "shell.sh": "Терминал",
    "workspaces.sh": "Рабочие столы",
    "clipboard.sh": "Буфер обмена",
    "password.sh": "Пароли",
    "wm-cheatsheet.sh": "Шпаргалка клавиш",
    "vnc-session.sh": "VNC",
    "bar-restart.sh": "Перезапуск панели",
    "kblock.py": "Блокировка клавиатуры",
    "layout.sh": "Раскладка",
    "mouse-utils.sh": "Мышь",
    "move-window.sh": "Переместить стол",
    "overview-zoom.sh": "Масштаб обзора",
    "cycle-window.sh": "Переключение окон",
    "focus-workspace.sh": "Переключение столов",
    "utils.sh": "Система",
    "dictate": "Голосовой ввод",
}

SCRIPT_ARGS = {
    ("wm-floating.sh", "toggle-active"): "Плавающее окно",
    ("wm-floating.sh", "toggle-all"): "Каскад всех окон",
    ("wm-floating.sh", "layout"): "Раскладка",
    ("wm-cascade.sh", "listen"): "Слушатель каскада",
    ("screenshot.sh", "full"): "Скриншот экрана",
    ("screenshot.sh", "region"): "Скриншот области",
    ("screenshot.sh", "edit"): "Скриншот в редакторе",
    ("password.sh", "generate"): "Генерация пароля",
    ("power.sh", "exit"): "Выход",
    ("power.sh", "reboot"): "Перезагрузка",
    ("power.sh", "poweroff"): "Выключение",
    ("brightness.sh", "temperature"): "Цветовая температура",
    ("workspaces.sh", "change"): "Выбор стола",
    ("workspaces.sh", "move"): "Перенести на стол",
    ("workspaces.sh", "move-next"): "Следующий стол",
    ("workspaces.sh", "move-prev"): "Предыдущий стол",
    ("utils.sh", "lock"): "Блокировка экрана",
    ("utils.sh", "picom"): "Picom",
    ("mouse-utils.sh", "left_right"): "Рука мыши",
    ("mouse-utils.sh", "scroll_button"): "Кнопка прокрутки",
    ("overview-zoom.sh", "out"): "Масштаб обзора −",
    ("overview-zoom.sh", "in"): "Масштаб обзора +",
    ("cycle-window.sh", "next"): "Следующее окно",
    ("cycle-window.sh", "prev"): "Предыдущее окно",
    ("focus-workspace.sh", "prev"): "Предыдущий стол",
    ("focus-workspace.sh", "next"): "Следующий стол",
    ("move-window.sh", "left"): "Стол влево",
    ("move-window.sh", "right"): "Стол вправо",
    ("dictate", "toggle"): "Голосовой ввод (переключить)",
}

COMMAND_LABELS = {
    "rofi -show drun": "Запуск приложений",
    "rofi -show run": "Запуск команды",
    "rofi -show window": "Список окон",
    "dmenu_run": "Запуск команды (dmenu)",
    "alacritty": "Терминал Alacritty",
    "alacritty --command ranger": "Файловый менеджер Ranger",
    "terminator": "Терминал Terminator",
    "firefox": "Браузер Firefox",
    "pcmanfm": "Файловый менеджер PcmanFm",
    "google-chrome-stable": "Браузер Chrome",
    "obsidian": "Заметки Obsidian",
    "telegram": "Мессенджер Telegram",
    "gnome-calculator": "Калькулятор",
    "gnome-screenshot --interactive": "Скриншот (выбор)",
    "xkill": "Закрыть окно (выбор)",
    "clipmenu": "Буфер обмена",
    "openbox --exit": "Выход из Openbox",
    "systemctl -i reboot": "Перезагрузка системы",
    "niri msg action load-config-file": "Перезагрузить конфиг",
    "dictate toggle": "Голосовой ввод",
    "dunstctl close-all": "Закрыть уведомления",
    "dunstctl history-pop": "История уведомлений",
}

# Порядок важен: ranger/htop проверяются раньше терминалов, в которых запущены.
APP_COMMAND_LABELS = (
    ("ranger", "Файловый менеджер Ranger"),
    ("htop", "Монитор процессов Htop"),
    ("pcmanfm", "Файловый менеджер PcmanFm"),
    ("google-chrome-stable", "Браузер Chrome"),
    ("firefox", "Браузер Firefox"),
    ("obsidian", "Заметки Obsidian"),
    ("telegram", "Мессенджер Telegram"),
    ("gnome-calculator", "Калькулятор"),
    ("alacritty", "Терминал Alacritty"),
    ("terminator", "Терминал Terminator"),
)

ACTION_LABELS = {
    "kill": "Закрыть окно",
    "reload": "Перезагрузить конфиг",
    "reload_config": "Перезагрузить конфиг",
    "restart": "Перезапустить WM",
    "quit": "Выход",
    "exit": "Выход",
    "close": "Закрыть окно",
    "toggleomnipresent": "Показывать на всех столах",
    "toggleshade": "Свернуть в заголовок / развернуть",
    "moveresizeto": "Переместить и изменить размер",
    "ungrab_chord": "Выйти из режима",
    "fullscreen toggle": "Полный экран",
    "focus next": "Следующее окно",
    "focus prev": "Предыдущее окно",
    "split v": "Разделение вертикально",
    "split h": "Разделение горизонтально",
    "workspace prev_on_output": "Предыдущий стол",
    "workspace next_on_output": "Следующий стол",
    "move container to scratchpad": "В скрэтчпад",
    "scratchpad show": "Показать скрэтчпад",
    "close-window": "Закрыть окно",
    "killactive": "Закрыть окно",
    "closewindow": "Закрыть окно",
    "fullscreen-window": "Полный экран",
    "toggle-windowed-fullscreen": "Полный экран окна",
    "toggle-overview": "Обзор окон",
    "toggle-column-tabbed-display": "Вкладки колонки",
    "toggle-window-floating": "Плавающее окно",
    "togglefloating": "Плавающее окно",
    "maximize-column": "Развернуть колонку",
    "focus-window-previous": "Предыдущее окно",
    "focus-workspace-up": "Предыдущий стол",
    "focus-workspace-down": "Следующий стол",
    "focus-monitor-left": "Монитор слева",
    "focus-monitor-right": "Монитор справа",
    "focus-monitor-up": "Монитор сверху",
    "focus-monitor-down": "Монитор снизу",
    "focus-column-first": "Первая колонка",
    "focus-column-last": "Последняя колонка",
    "consume-window-into-column": "В колонку",
    "expel-window-from-column": "Из колонки",
    "consume-or-expel-window-left": "Объединить/разделить влево",
    "consume-or-expel-window-right": "Объединить/разделить вправо",
    "swap-column": "Поменять колонки",
    "screenshot": "Скриншот",
    "power-off-monitors": "Выключить мониторы",
    "show-hotkey-overlay": "Список клавиш",
    "raise": "На передний план",
    "lower": "На задний план",
    "iconify": "Свернуть",
    "maximize": "Развернуть",
    "unmaximize": "Восстановить",
    "togglemaximize": "Развернуть/восстановить",
    "unmaximizefull": "Восстановить",
    "togglemaximizefull": "Развернуть/восстановить",
    "move": "Переместить окно",
    "resize": "Изменить размер окна",
    "nextdesktop": "Следующий стол",
    "previousdesktop": "Предыдущий стол",
    "toggleshowdesktop": "Показать рабочий стол",
    "showmenu": "Показать меню",
    "reconfigure": "Перезагрузить конфиг",
    "focus": "Фокус окна",
    "unfocus": "Снять фокус",
    "focustobottom": "Фокус на задний план",
    "unshade": "Развернуть заголовок",
    "shade": "Свернуть в заголовок",
    "nextwindow": "Следующее окно",
    "previouswindow": "Предыдущее окно",
    "set_position_floating": "Переместить окно",
    "set_size_floating": "Изменить размер окна",
    "bring_to_front": "На передний план",
}

HYPR_DISPATCHERS = {
    "window.close": "Закрыть окно",
    "window.drag": "Перетащить окно",
    "window.resize": "Изменить размер окна",
    "window.fullscreen": "Полный экран",
    "window.float": "Плавающее окно",
    "window.move": "Переместить окно",
    "window.cycle_next": "Следующее окно",
    "window.cycle_prev": "Предыдущее окно",
    "workspace.toggle_special": "Специальный стол",
    "group.toggle": "Группа окон",
    "group.next": "Следующая группа",
    "group.prev": "Предыдущая группа",
    "focus": "Фокус окна",
    "movefocus": "Фокус окна",
    "workspace": "Стол",
    "movetoworkspace": "На стол",
    "resizeactive": "Изменить размер окна",
    "moveactive": "Переместить окно",
    "movewindow": "Переместить окно",
    "focusmonitor": "Фокус на монитор",
    "exec": "Запуск",
    "exec_cmd": "Запуск",
    "submap": "Режим",
}

# Голые имена из `hyprctl binds -j` 0.57.2 для hl.dsp.* из Lua-конфига.
# Отдельный словарь: в i3/sway те же слова (`move`, `resize`, `exec`) значат
# другое и разбираются своими ветками label_from_action.
HYPRCTL_DISPATCHERS = {
    "close": "Закрыть окно",
    "reload_config": "Перезагрузить конфиг",
    "move": "Переместить окно",
    "resize": "Изменить размер окна",
    "fullscreen": "Полный экран",
    "toggle": "Переключить",
    "toggle_special": "Показать скрэтчпад",
    "cycle_next": "Следующее окно",
    "cycle_prev": "Предыдущее окно",
    "drag": "Перетащить окно",
}

GENERIC_ARGS = {
    "up": "вверх",
    "down": "вниз",
    "left": "влево",
    "right": "вправо",
    "next": "следующий",
    "prev": "предыдущий",
    "previous": "предыдущий",
    "toggle": "переключить",
    "mute": "без звука",
    "show": "показать",
    "hide": "скрыть",
    "exit": "выход",
    "lock": "блокировка",
    "out": "уменьшить",
    "in": "увеличить",
    "change": "изменить",
}

IGNORED_COMMENTS = re.compile(r"(\$>|vim:|copyright|xev|https?://)", re.IGNORECASE)
COMBO_IN_COMMENT = re.compile(r"\b[WCAS][-+][A-Za-z0-9]|Super\+|Alt\+|Ctrl\+")


class CheatsheetError(Exception):
    """Ошибка чтения конфига или рантайма WM."""


@dataclass(frozen=True)
class Entry:
    section: str
    combo: str
    label: str
    action: str
    source: str


def clean(text: str, limit: int = 120) -> str:
    """Убрать лишние пробелы/управляющие символы и ограничить длину."""
    text = re.sub(r"[\x00-\x1f\x7f]", " ", text)
    text = " ".join(text.split()).strip()
    if len(text) > limit:
        text = text[: limit - 1].rstrip() + "…"
    return text


CODE_LIKE = re.compile(
    r"(HL\.|function:|0x[0-9a-fA-F]{4,}|[A-Za-z]+_[A-Za-z]+|"
    r"\bwindow\.|\bexec_cmd\b|\btoggle_special\b|^\d+$|(?<=[A-Za-z\)])\s+\d{2,}$)"
)


def is_human_label(text: str) -> bool:
    """Отсечь служебные подписи hyprctl (диспетчеры, адреса функций, ref id)."""
    text = clean(text)
    return bool(text) and not CODE_LIKE.search(text)


def normalize_key(raw: str) -> str:
    """Привести keysym/кнопку мыши к короткому читаемому виду."""
    token = raw.strip()
    low = token.lower()
    if low in MOUSE_MAP:
        return MOUSE_MAP[low]
    if low in KEY_MAP:
        return KEY_MAP[low]
    if len(token) == 1 and token.isalnum():
        return token.lower() if token.isalpha() else token
    if re.fullmatch(r"f([1-9]|[12][0-9]|3[0-5])", low):
        return "F" + low[1:]
    if low.startswith(("xf86", "x86")):
        return token
    return token or "?"


def format_combo(modifiers: list[str] | tuple[str, ...], key: str) -> str:
    """Собрать комбинацию в порядке W-C-S-A."""
    mods = {MOD_MAP[m.lower()] for m in modifiers if m.lower() in MOD_MAP}
    ordered = [m for m in MOD_ORDER if m in mods]
    ordered.append(normalize_key(key))
    return "-".join(ordered)


def combo_from_spec(spec: str, sep: str = "+") -> str:
    """Разобрать комбинацию `$mod+Shift+q`, `W-S-q` или одиночную клавишу."""
    parts = [p.strip() for p in spec.strip().split(sep) if p.strip()]
    if not parts:
        return "?"
    mods = [p for p in parts[:-1] if p.lower() in MOD_MAP]
    return format_combo(mods, parts[-1])


def humanize_command(cmd: str) -> str:
    """Короткая подпись из команды: базовые имена и флаги сохраняются."""
    cmd = clean(cmd)
    if not cmd:
        return "Команда"
    try:
        tokens = shlex.split(cmd)
    except ValueError:
        tokens = cmd.split()
    if not tokens:
        return "Команда"
    out = []
    for tok in tokens:
        if "/" in tok or tok.startswith(("$HOME", "~")):
            tok = tok.rstrip("/").rsplit("/", 1)[-1]
        out.append(tok)
        if len(" ".join(out)) > 55:
            break
    return clean(" ".join(out), 60) or "Команда"


def label_from_command(raw: str) -> str:
    """Подпись для shell-команды: словарь скриптов/приложений, иначе команда."""
    cmd = raw.strip()
    for flag in ("--no-startup-id", "--no-warn"):
        cmd = cmd.replace(flag, " ")
    cmd = clean(cmd)
    if not cmd:
        return "Команда"
    low = cmd.lower()
    for key, value in COMMAND_LABELS.items():
        if low == key.lower():
            return value
    for marker, value in APP_COMMAND_LABELS:
        if marker in low:
            return value
    for key, value in COMMAND_LABELS.items():
        if low.startswith(key.lower() + " "):
            return value
    try:
        tokens = shlex.split(cmd)
    except ValueError:
        tokens = cmd.split()
    if not tokens:
        return "Команда"
    base = tokens[0].rstrip("/").rsplit("/", 1)[-1].lower()
    args = [a.strip('"').strip("'") for a in tokens[1:] if not a.startswith("--")]
    if base in SCRIPT_LABELS:
        arg = args[0].lower() if args else ""
        if (base, arg) in SCRIPT_ARGS:
            return SCRIPT_ARGS[(base, arg)]
        return SCRIPT_LABELS[base]
    if base == "pactl" and len(tokens) >= 4:
        direction = "+" if "+" in tokens[-1] else "-" if "-" in tokens[-1] else ""
        if "mute" in tokens:
            return "Звук: вкл/выкл"
        return "Громкость " + (direction + "5%" if direction else "")
    if base == "xdotool":
        if "mousemove_relative" in cmd:
            nums = re.findall(r"-?\d+", cmd)[-2:]
            if len(nums) == 2:
                dx, dy = int(nums[0]), int(nums[1])
                if dx:
                    return f"Мышь: {'влево' if dx < 0 else 'вправо'} на {abs(dx)}"
                if dy:
                    return f"Мышь: {'вверх' if dy < 0 else 'вниз'} на {abs(dy)}"
        if "click" in tokens:
            idx = tokens.index("click")
            if idx + 1 < len(tokens):
                buttons = {
                    "1": "ЛКМ",
                    "2": "СКМ",
                    "3": "ПКМ",
                    "4": "колесо вверх",
                    "5": "колесо вниз",
                }
                return "Клик: " + buttons.get(tokens[idx + 1], f"кнопка {tokens[idx + 1]}")
    if base == "brightnessctl":
        return "Яркость +" if "+" in cmd else "Яркость −"
    if args and args[0].lower() in GENERIC_ARGS and len(args) <= 2:
        return f"{humanize_command(tokens[0])}: {GENERIC_ARGS[args[0].lower()]}"
    return humanize_command(cmd)


HYPRLAND_SUBMAPS = {
    "resize": "изменения размера",
    "gaps": "отступов",
}


def hypr_submap_name(submap: str) -> str:
    """Человекочитаемое имя сабмапа Hyprland; неизвестные имена не подменяем."""
    return HYPRLAND_SUBMAPS.get(submap.strip().lower(), submap)


def label_from_hypr(name: str, arg: str, hyprctl: bool = False) -> str | None:
    """Подпись для диспетчеров Hyprland (включая hl.dsp.* из keys.lua).

    При hyprctl=True разрешаются голые имена 0.57.2 (close, exec_cmd, move,
    resize), которые в конфигах i3/sway означают другие действия.
    """
    norm = clean(name).lower().removeprefix("hl.dsp.")
    wrapped = re.fullmatch(r"hl\.dispatcher\(([^)]*)\)", norm)
    if wrapped:
        norm = clean(wrapped.group(1))
    known = {**HYPRCTL_DISPATCHERS, **HYPR_DISPATCHERS} if hyprctl else HYPR_DISPATCHERS
    if norm not in known:
        return None
    base = known[norm]
    # hyprctl 0.57.2 отдаёт в arg внутренний числовой LuaRef, а не аргумент
    # вызова; такие значения в подписи не попадают.
    arg = clean(arg.strip('"'))
    if re.fullmatch(r"\d+", arg) or (hyprctl and not is_human_label(arg)):
        arg = ""
    if norm in ("exec", "exec_cmd"):
        command_label = label_from_command(arg) if arg else base
        return command_label if is_human_label(command_label) else base
    if norm == "submap":
        if not arg or arg == "reset":
            return "Выйти из режима"
        known = HYPRLAND_SUBMAPS.get(arg.lower())
        if known:
            return f"Режим {known}"
        return f"Режим: {arg}" if is_human_label(arg) else base
    if norm in ("workspace", "movetoworkspace", "window.move"):
        target = re.sub(r"^workspace\s+", "", arg)
        if target and not target.startswith("{") and is_human_label(target):
            return f"На стол {target}" if norm != "workspace" else f"Стол {target}"
        return "Переместить окно" if norm == "window.move" else base
    if norm in (
        "focus",
        "movefocus",
        "focusmonitor",
        "window.resize",
        "resizeactive",
        "moveactive",
        "movewindow",
        "window.drag",
    ):
        if arg:
            suffix = GENERIC_ARGS.get(arg.lower(), clean(arg, 40))
            if is_human_label(suffix):
                return f"{base}: {suffix}"
        return base
    return base


def label_from_action(action: str) -> str:
    """Подпись для декларативного действия (i3/sway/niri/openbox/hyprland)."""
    text = clean(action).split(";", 1)[0].strip()
    if not text:
        return "Действие"
    low = text.lower()
    if low in ACTION_LABELS:
        return ACTION_LABELS[low]
    name, _, arg = text.partition(" ")
    hypr = label_from_hypr(name, arg)
    if hypr is not None:
        return hypr
    if low.startswith(("exec ", "spawn ", "spawn-sh ")):
        return label_from_command(
            re.sub(r"^(exec|spawn|spawn-sh)\s+", "", text, flags=re.IGNORECASE)
        )
    if low.startswith("mode "):
        mode = clean(re.sub(r"^mode\s+", "", text, flags=re.IGNORECASE).strip('"'))
        return (
            "Выйти из режима"
            if mode.lower() == "default"
            else (f"Режим: {mode}" if mode else "Режим")
        )
    if low.startswith(("workspace ", "focus-workspace ", "gotodesktop ")):
        prefix = "Перейти на стол" if low.startswith("gotodesktop ") else "Стол"
        target = clean(
            re.sub(
                r"^(workspace|focus-workspace|gotodesktop)\s+", "", text, flags=re.IGNORECASE
            ).strip('"')
        )
        target = GENERIC_ARGS.get(target.lower(), target)
        return f"{prefix} {target}" if target else "Рабочий стол"
    if low.startswith("sendtodesktop "):
        target = clean(text[len("sendtodesktop ") :].strip().strip('"'))
        return f"Переместить окно на стол {GENERIC_ARGS.get(target.lower(), target)}"
    if low.startswith("move container to workspace "):
        target = clean(text[len("move container to workspace ") :].strip().strip('"'))
        return f"На стол {target}" if target else "На другой стол"
    if low.startswith(("move-column-to-workspace ", "move-window-to-workspace ")):
        target = clean(text.split(" ", 1)[1].strip().strip('"'))
        return f"На стол {target}" if target else "На другой стол"
    if low.startswith("showmenu "):
        return f"Показать меню: {clean(text[len('showmenu ') :])}"
    if low.startswith("directional"):
        direction = clean(text.rsplit(" ", 1)[-1].lower())
        prefix = "Фокус" if "focus" in low else "Переключить окно"
        return f"{prefix}: {GENERIC_ARGS.get(direction, direction)}"
    if low.startswith(("resize ", "resizeactive ")):
        return "Изменить размер"
    if low.startswith("gaps "):
        return "Отступы"
    for prefix, label in (
        ("set-column-width ", "Ширина колонки "),
        ("set-window-height ", "Высота окна "),
        ("set-window-width ", "Ширина окна "),
    ):
        if low.startswith(prefix):
            return label + ("+" if "+" in text else "−")
    if low.startswith(("movefocus ", "moveactive ")):
        direction = clean(text.split(" ", 1)[1])
        return (
            "Фокус" if "focus" in low else "Переместить окно"
        ) + f": {GENERIC_ARGS.get(direction.lower(), direction)}"
    if low.startswith("layout toggle"):
        return "Раскладка"
    if low.startswith("focus-column-"):
        return "Колонка: " + low.rsplit("-", 1)[-1]
    if low.startswith("focus-window-"):
        return "Окно: " + low.rsplit("-", 1)[-1]
    return humanize_command(text)


def meaningful_comment(text: str) -> str | None:
    """Отфильтровать служебные/многострочные пояснения; вернуть короткую подпись."""
    text = clean(text)
    if not text or IGNORED_COMMENTS.search(text) or COMBO_IN_COMMENT.search(text):
        return None
    if len(text) > 70 or text.lower() in ("or", "и", "etc", "todo", "note"):
        return None
    return text


def is_header_comment(text: str) -> bool:
    """Разделитель секций вида `######### Main #########` или `---- Меню ----`."""
    stripped = text.strip()
    if len(stripped) < 3:
        return False
    core = stripped.strip("#-/=*~ ").strip()
    if not core or IGNORED_COMMENTS.search(core):
        return False
    return bool(
        re.match(r"^(#\s*[-=#*~]*|[-=#*~]{2,})", stripped)
    ) and stripped.lstrip().startswith(("##", "----"))


def section_from_header(text: str) -> str:
    return clean(text.strip().strip("#-/=*~ ")) or DEFAULT_SECTION


def mode_section(name: str) -> str:
    """Название режима i3/sway (иконки заменить читаемыми именами)."""
    stripped = clean(name).strip('"')
    icon_names = {"": "размер", "": "отступы", "": "мышь с клавиатуры"}
    for icon, label in icon_names.items():
        if icon in stripped:
            return f"Режим {label}"
    if not stripped or stripped.lower() == "default":
        return DEFAULT_SECTION
    return stripped if stripped.startswith("Режим") else f"Режим {stripped}"
