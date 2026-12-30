"""Локализация подписей и заголовков секций для шпаргалки WM."""

from __future__ import annotations

import re

from wm_cheatsheet_labels import Entry, clean

PUA_RE = re.compile(r"[\ue000-\uf8ff]")


def tidy(text: str) -> str:
    """Убрать приватные глифы Nerd Font и мусорные разделители по краям."""
    text = PUA_RE.sub(" ", text)
    text = re.sub(r"\s+", " ", text).strip()
    return re.sub(r"^[\s:–—-]+|[\s:–—-]+$", "", text).strip()


SECTION_TRANSLATIONS = {
    "Main": "Основное",
    "Menu": "Меню",
    "Control Menu": "Меню управления",
    "Layouts": "Раскладки",
    "Window": "Окна",
    "Workspaces": "Столы",
    "Apps": "Приложения",
    "System": "Система",
    "Mouse on the keyboard": "Мышь с клавиатуры",
    "Workspaces Direct": "Столы напрямую",
    "Brightness": "Яркость",
    "Browser": "Браузер",
    "Clipboard": "Буфер обмена",
    "Fn keys": "Fn-клавиши",
    "Volume": "Громкость",
    "Volume control": "Управление громкостью",
    "Vpn": "VPN",
    "Screenshot": "Скриншот",
    "Notifications": "Уведомления",
    "Password": "Пароли",
    "Terminal": "Терминал",
    "System updates": "Обновление системы",
    "Run htop": "htop",
    "Keybindings cheatsheet": "Шпаргалка клавиш",
    "Keybindings Koljasha /": "Пользовательские клавиши",
    "Keybindings for windows": "Окна",
    "Keybindings for window switching": "Переключение окон",
    "Основное (канон §2.1)": "Основное",
    "Столы 1..10 (метки дословно из settings.sh)": "Столы 1..10",
    "Система: XF86, работают при блокировке": "Система: XF86 (при блокировке)",
}

LABEL_TRANSLATIONS = {
    # i3/English config comments
    "Kill focused window": "Закрыть активное окно",
    "Reload the configuration file": "Перезагрузить конфиг",
    "Restart the panel (polybar)": "Перезапустить панель (polybar)",
    "Exit, Reboot, Poweroff": "Меню питания / выход",
    "Exit i3 (logs you out of your X session)": "Выход из i3",
    "Picom restart": "Перезапуск picom",
    "Voice dictation": "Голосовой ввод",
    "Lock screen": "Блокировка экрана",
    "Keyboard lock (X11)": "Блокировка клавиатуры (X11)",
    "Change background": "Сменить обои",
    "Kill window": "Закрыть окно (выбор)",
    "Reboot system": "Перезагрузка системы",
    "Change mouse hand": "Рука мыши",
    "Change mouse scrolling button": "Кнопка прокрутки мыши",
    "dmenu": "Запуск команды (dmenu)",
    "menu": "Меню",
    "rofi": "Запуск приложений",
    "Keybindings cheatsheet": "Шпаргалка клавиш",
    "Brightness": "Яркость",
    "Clipboard": "Буфер обмена",
    "Password": "Пароли",
    "Volume": "Громкость",
    "Volume control": "Громкость +5%",
    "Workspaces": "Выбор стола",
    "Screenshot": "Скриншот экрана",
    "Notifications": "Уведомления",
    "Vpn": "VPN",
    "System updates": "Обновление системы",
    "Terminal": "Терминал",
    "Browser": "Браузер",
    "Run htop": "Запуск htop",
    "Fn keys": "Файловый менеджер",
    "change focus": "Фокус окна",
    "move focused window": "Переместить окно",
    "move left": "Переместить окно: влево",
    "move down": "Переместить окно: вниз",
    "move up": "Переместить окно: вверх",
    "move right": "Переместить окно: вправо",
    "resize window (you can also use the mouse for that)": "Изменить размер окна",
    "split in vertical orientation": "Разделение вертикально",
    "split in horizontal orientation": "Разделение горизонтально",
    "enter fullscreen mode for the focused container": "Полный экран",
    "gaps": "Отступы",
    "switch to workspace": "Выбор стола",
    "move focused container to workspace": "Перенести на стол",
    "scratchpad": "В скрэтчпад",
    "Режим: ": "Изменение размера",
    "Режим: ": "Отступы",
    "Режим: ": "Мышь с клавиатуры",
    # Sway verbose comments / Openbox / Qtile
    "Перезагрузить конфиг (restart в Wayland не поддерживается)": "Перезагрузить конфиг",
    "Перезапустить панель: если waybar не запущена — стартовать": "Перезапустить панель",
    "Блокировка экрана: utils.sh выбирает i3lock/swaylock по типу сессии": "Блокировка экрана",
    "rofi-dmenu (dmenu — только X11)": "Запуск команды (dmenu)",
    "Буфер обмена (Wayland: cliphist + wl-copy)": "Буфер обмена",
    "Громкость XF86: как в i3/keys.conf, через pactl": "Громкость +5%",
    "Скриншоты (screenshot.sh сам выбирает grim/slurp в Wayland)": "Скриншот экрана",
    "VPN / обновления": "VPN",
    "Режим изменения размера (иконка видна в sway/mode)": "Изменение размера",
    "Режим отступов (иконка видна в sway/mode)": "Отступы",
    "Фокус": "Фокус окна",
    "Перенос окна": "Переместить окно",
    "Размер окна": "Изменить размер окна",
    "Соседний существующий стол на этом мониторе (как в i3)": "Предыдущий стол на мониторе",
    "Скретчпад: в sway scratchpad show показывает окно и переключает его": "В скрэтчпад",
    "Close": "Закрыть окно",
    "ToggleOmnipresent": "Показывать на всех столах",
    "ToggleShade": "Свернуть в заголовок / развернуть",
    "PcManFm": "Файловый менеджер PcmanFm",
    "ungrab_chord": "Выйти из режима",
    "Запустить dmenu": "Запуск команды (dmenu)",
    "Запустить rofi drun": "Запуск приложений",
    "Запустить rofi run": "Запуск команды",
    "Запустить rofi window": "Список окон",
    "Google Chrome": "Браузер Chrome",
    "Переключить split/unsplit стека": "Разделение стека: вкл/выкл",
    "Fn-клавиши": "Файловый менеджер PcmanFm",
}

GROUP_REPLACEMENTS = (
    ("Переключиться на группу ", "Переключиться на стол "),
    ("Переместить активное окно в группу ", "Переместить активное окно на стол "),
    ("Переместить окно в предыдущую группу", "Переместить окно на предыдущий стол"),
    ("Переместить окно в следующую группу", "Переместить окно на следующий стол"),
    ("Сменить группу", "Сменить стол"),
)


def polish_label(label: str, combo: str = "", action: str = "") -> str:
    """Итоговая человекочитаемая подпись для JSON и rofi."""
    if combo == "W-S-/":
        return "Шпаргалка клавиш"
    label = clean(label)
    if ";" in label and "workspace " in label:
        label = label.split(";", 1)[0]
    if label.startswith("dictate:"):
        label = "Голосовой ввод (переключить)"
    elif label.startswith("Восстановить / "):
        label = label.split(" / ", 1)[1]
    elif label in LABEL_TRANSLATIONS:
        label = LABEL_TRANSLATIONS[label]
    elif label == "Громкость" and "set-sink-mute" in action:
        label = "Звук: вкл/выкл"
    label = tidy(label)
    if label.startswith("Громкость -"):
        label = label.replace("Громкость -", "Громкость −", 1)
    for old, new in GROUP_REPLACEMENTS:
        label = label.replace(old, new)
    return tidy(label)


def polish_section(section: str) -> str:
    return tidy(SECTION_TRANSLATIONS.get(section, section))


def polish_entries(entries: list[Entry]) -> list[Entry]:
    return [
        Entry(
            section=polish_section(e.section),
            combo=e.combo,
            label=polish_label(e.label, e.combo, e.action),
            action=e.action,
            source=e.source,
        )
        for e in entries
    ]
