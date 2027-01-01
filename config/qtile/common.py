"""Общие настройки Qtile: модификаторы, бэкенд X11/Wayland, палитра, пути скриптов, обои и lazy-хелперы."""

import configparser
import functools
import os
import random
import re
import stat
import sys
import time
from pathlib import Path

from libqtile import hook, qtile
from libqtile.lazy import lazy

_scripts_dir = os.path.expanduser("~/.config/scripts")
if _scripts_dir not in sys.path:
    sys.path.insert(0, _scripts_dir)
import wm_cascade.state as cs  # ty: ignore[import-not-found]
from wm_floating.common import (  # ty: ignore[import-not-found]
    EXCLUDE_PATTERNS,
    FLOAT_SCALE,
    ToggleError,
    cascade_geometry,
)

# Токен привязывает состояние каскада к запуску конфига (Qtile не даёт fingerprint
# сессии); reload_config меняет токен, и старые state-файлы игнорируются.
_QTILE_SESSION = f"qtile-{os.getpid()}-{time.time_ns()}"
_CASCADE_WM = "qtile"
_WINDOW_ID_RE = re.compile(r"[a-zA-Z0-9_-]{1,64}")
_CASCADE_ERRORS = (AttributeError, TypeError, ValueError, RuntimeError, OSError, ToggleError)


def _safe_qtile_hook(func):
    """Ошибка в хуке не должна ломать цикл событий Qtile."""

    @functools.wraps(func)
    def wrapper(*args, **kwargs):
        try:
            return func(*args, **kwargs)
        except Exception:  # noqa: BLE001 — хуки не должны ронять WM
            return None

    return wrapper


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
    "mouse_right_left": os.path.expanduser("~/.config/scripts/mouse-utils.sh left_right"),
    "mouse_scrolling_button": os.path.expanduser("~/.config/scripts/mouse-utils.sh scroll_button"),
    "screenshot": os.path.expanduser("~/.config/scripts/screenshot.sh"),
    "updates": os.path.expanduser("~/.config/scripts/updates.sh"),
    "singbox": os.path.expanduser("~/.config/scripts/vpn-singbox.sh"),
    # "wireguard": os.path.expanduser("~/.config/scripts/vpn_wireguard.sh"),
    # "openvpn": os.path.expanduser("~/.config/scripts/vpn_openvpn.sh"),
}

#
# Обои Wayland: выбор на этапе оценки конфига (до IPC-сокета qtile).
# Чистая pick_wallpaper() тестируется без записи кэша; startup_wallpaper()
# дополнительно пишет ~/.cache/last-wallpaper — его читает utils.sh lock.
#

_SETTINGS = Path.home() / ".config/scripts/settings.sh"
_WALLPAPER_EXT = {".jpg", ".jpeg", ".png", ".webp"}


def _settings_value(text, name):
    """Значение `set $NAME "value"` из settings.sh (парсер, не source)."""
    match = re.search(rf'^set \${re.escape(name)} "(.*)"$', text, re.MULTILINE)
    return match.group(1) if match else ""


def pick_wallpaper():
    """Случайный файл из WALLPAPER_DIR, фолбэк — WALLPAPER_DEFAULT. Без побочек."""
    try:
        text = _SETTINGS.read_text()
    except OSError:
        text = ""
    directory = _settings_value(text, "WALLPAPER_DIR")
    default = _settings_value(text, "WALLPAPER_DEFAULT")
    images = []
    if directory:
        try:
            images = [
                f
                for f in Path(directory).expanduser().iterdir()
                if not f.is_symlink() and f.is_file() and f.suffix.lower() in _WALLPAPER_EXT
            ]
        except OSError:
            pass
    if images:
        return str(random.choice(images))
    if default and Path(default).expanduser().is_file():
        return default
    return None


def startup_wallpaper():
    """Выбор обоев для Screen Wayland + кэш пути для блокировки экрана."""
    wallpaper = pick_wallpaper()
    if not wallpaper:
        return None
    cache = Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache") / "last-wallpaper"
    cache.parent.mkdir(parents=True, exist_ok=True)
    cache.write_text(f"{wallpaper}\n")
    return wallpaper


@lazy.function
def increase_gaps(qtile):
    """Увеличить margin текущей раскладки на 5 и переложить окна."""
    qtile.current_layout.margin += 5
    qtile.current_group.layout_all()


@lazy.function
def decrease_gaps(qtile):
    """Уменьшить margin текущей раскладки на 5 (не ниже 0) и переложить окна."""
    qtile.current_layout.margin = max(0, qtile.current_layout.margin - 5)
    qtile.current_group.layout_all()


#
# Ресайз ровно на 5 логических пикселей (и в X11, и в Wayland).
# Columns.grow_* меняет width/heights в относительных единицах: 1 ед. = 1% экрана,
# делённый на число колонок (окон в стеке). Поэтому grow_amount=5 даёт
# 5 * 1920 * 0.01 / 2 = 48 px. Пересчитываем дельту из пикселей по той же
# формуле, что и Columns.configure (columns.py:309,318).
#

_RESIZE_PX = 5


def _resize_delta(qtile, vertical=False):
    """Дельта в единицах Columns, равная 5 логическим пикселям. None — no-op."""
    layout = qtile.current_layout
    columns = getattr(layout, "columns", None)
    if not columns:
        return None  # Max и другие раскладки без колонок
    try:
        rect = qtile.current_group.screen.get_rect()
        if vertical:
            count = len(layout.cc)  # число окон в текущем стеке
            size = rect.height
        else:
            count = len(columns)
            size = rect.width
    except (AttributeError, IndexError, TypeError, ZeroDivisionError):
        return None
    if count <= 0:
        return None
    return _RESIZE_PX * 100.0 * count / max(1, size)


@lazy.function
def grow_left_5(qtile):
    """Расширить окно влево на 5 px (у края — сузить)."""
    delta = _resize_delta(qtile)
    if delta is None:
        return
    layout = qtile.current_layout
    columns = layout.columns
    if layout.current > 0:  # вложенность задаёт upstream if/elif
        if columns[layout.current - 1].width > delta:
            columns[layout.current - 1].width -= delta
            layout.cc.width += delta
            layout.group.layout_all()
    elif len(columns) > 1:  # noqa: SIM102 — guard upstream, без слияния
        if columns[0].width > delta:
            columns[1].width += delta
            layout.cc.width -= delta
            layout.group.layout_all()


@lazy.function
def grow_right_5(qtile):
    """Расширить окно вправо на 5 px (у края — сузить)."""
    delta = _resize_delta(qtile)
    if delta is None:
        return
    layout = qtile.current_layout
    columns = layout.columns
    if layout.current + 1 < len(columns):  # upstream if/elif
        if columns[layout.current + 1].width > delta:
            columns[layout.current + 1].width -= delta
            layout.cc.width += delta
            layout.group.layout_all()
    elif len(columns) > 1:  # noqa: SIM102 — guard upstream, без слияния
        if layout.cc.width > delta:
            layout.cc.width -= delta
            columns[layout.current - 1].width += delta
            layout.group.layout_all()


@lazy.function
def grow_up_5(qtile):
    """Расширить окно вверх на 5 px (у края — сузить)."""
    delta = _resize_delta(qtile, vertical=True)
    if delta is None:
        return
    layout = qtile.current_layout
    col = layout.cc
    if col.current > 0:  # upstream if/elif
        if col.heights[col[col.current - 1]] > delta:
            col.heights[col[col.current - 1]] -= delta
            col.heights[col.cw] += delta
            layout.group.layout_all()
    elif len(col) > 1:  # noqa: SIM102 — guard upstream, без слияния
        if col.heights[col.cw] > delta:
            col.heights[col[1]] += delta
            col.heights[col.cw] -= delta
            layout.group.layout_all()


@lazy.function
def grow_down_5(qtile):
    """Расширить окно вниз на 5 px (у края — сузить)."""
    delta = _resize_delta(qtile, vertical=True)
    if delta is None:
        return
    layout = qtile.current_layout
    col = layout.cc
    if col.current + 1 < len(col):  # upstream if/elif
        if col.heights[col[col.current + 1]] > delta:
            col.heights[col[col.current + 1]] -= delta
            col.heights[col.cw] += delta
            layout.group.layout_all()
    elif len(col) > 1:  # noqa: SIM102 — guard upstream, без слияния
        if col.heights[col.cw] > delta:
            col.heights[col[col.current - 1]] += delta
            col.heights[col.cw] -= delta
            layout.group.layout_all()


@lazy.function
def move_prev_group(qtile):
    """Переместить активное окно в предыдущую группу (без ScratchPad)."""
    groups = qtile.groups[:-1]  # без ScratchPad
    index = groups.index(qtile.current_group)
    index = len(groups) - 1 if index == 0 else index - 1
    qtile.current_window.togroup(groups[index].name, switch_group=True)


@lazy.function
def move_next_group(qtile):
    """Переместить активное окно в следующую группу (без ScratchPad)."""
    groups = qtile.groups[:-1]  # без ScratchPad
    index = groups.index(qtile.current_group)
    index = 0 if index == len(groups) - 1 else index + 1
    qtile.current_window.togroup(groups[index].name, switch_group=True)


@lazy.function
def toggle_minimize(qtile):
    """Свернуть/развернуть окна группы, поддерживающие toggle_minimize."""
    for window in qtile.current_group.windows:
        if hasattr(window, "toggle_minimize"):
            window.toggle_minimize()


#
# Плавающие окна: 75% полного монитора по центру (аналог wm-floating.sh toggle-active).
#

_TERMINATOR_CLASS = re.compile(r"^(Terminator|terminator)$", re.IGNORECASE)


def _is_excluded(identifiers):
    """True, если окно попадает под список исключений нативного размера."""
    return any(pattern.search(value) for value in identifiers for pattern in EXCLUDE_PATTERNS)


def _window_identifiers(window):
    """Собрать идентификаторы окна (class/instance/title) для фильтров."""
    result = []
    try:
        wm_class = window.get_wm_class()
    except (AttributeError, TypeError):
        wm_class = None
    if isinstance(wm_class, (list, tuple)):
        result.extend(item for item in wm_class if isinstance(item, str))
    try:
        info = window.info()
    except (AttributeError, TypeError):
        info = {}
    if isinstance(info, dict) and isinstance(info.get("name"), str):
        result.append(info["name"])
    return result


def _window_screen(window, qtile_obj):
    """Экран окна (или текущий), на котором центрировать плавающее окно."""
    group = getattr(window, "group", None)
    screen = getattr(group, "screen", None) if group is not None else None
    return screen if screen is not None else qtile_obj.current_screen


def _border_width(window, qtile_obj):
    """Толщина рамки плавающего окна (в X11 задаётся floating_layout)."""
    border = getattr(window, "borderwidth", None)
    if isinstance(border, int):
        return border
    try:
        return int(qtile_obj.config.floating_layout.border_width)
    except (AttributeError, TypeError, ValueError):
        return 0


def _float_uniform(window, qtile_obj):
    """Развернуть плавающее окно до 75% полного монитора по центру."""
    screen = _window_screen(window, qtile_obj)
    if screen is None:
        return
    border = _border_width(window, qtile_obj)
    outer_w = round(FLOAT_SCALE * screen.width)
    outer_h = round(FLOAT_SCALE * screen.height)
    inner_w = max(1, outer_w - 2 * border)
    inner_h = max(1, outer_h - 2 * border)
    window.set_size_floating(inner_w, inner_h)
    window.set_position_floating(
        screen.x + (screen.width - outer_w) // 2,
        screen.y + (screen.height - outer_h) // 2,
    )


def _float_cascade(window, qtile_obj, width, height, x, y):
    """Развернуть плавающее окно в кадр каскада (внешняя рамка остаётся заданной)."""
    border = _border_width(window, qtile_obj)
    window.set_size_floating(max(1, width - 2 * border), max(1, height - 2 * border))
    window.set_position_floating(x, y)


def _cascade_state(group):
    """Активная запись каскада группы для текущего процесса Qtile."""
    try:
        state = cs.load_state(_CASCADE_WM, group.name)
    except (ValueError, ToggleError, OSError):
        return None
    if state is None or state["session"] != _QTILE_SESSION or not state["ids"]:
        return None
    live = {str(getattr(win, "wid", "")) for win in group.windows}
    return state if live.intersection(state["ids"]) else None


def cascade_active_now(qtile_obj=None):
    """Активен ли каскад на текущем столе для этого процесса Qtile."""
    group = getattr(qtile_obj or qtile, "current_group", None)
    return group is not None and _cascade_state(group) is not None


def _clear_cascade_state(group):
    """Удалить state-файл каскада группы (best-effort)."""
    try:
        cs.clear(_CASCADE_WM, group.name)
    except (ValueError, ToggleError, OSError):
        pass


def _cascade_write_state(group, ids):
    """Записать актуальные id окон в состояние каскада (best-effort)."""
    try:
        cs.commit(_CASCADE_WM, group.name, ids, session=_QTILE_SESSION)
    except (ValueError, ToggleError, OSError):
        pass


def _cascade_state_identity(group):
    """Идентификатор активного state-файла (сессия, ts, inode) для отложенных хуков."""
    state = _cascade_state(group)
    if state is None:
        return None
    try:
        info = os.lstat(cs.state_path(_CASCADE_WM, group.name))
        if (
            not stat.S_ISREG(info.st_mode)
            or info.st_uid != os.getuid()
            or stat.S_IMODE(info.st_mode) & 0o077
        ):
            return None
        return (state["session"], state["ts"], info.st_dev, info.st_ino)
    except (ValueError, ToggleError, OSError):
        return None


def _cascade_focus(window, qtile_obj, group):
    """Сфокусировать окно в его группе, не переключая текущий рабочий стол."""
    if getattr(window, "defunct", False) or getattr(qtile_obj, "current_group", None) is not group:
        return
    focus = getattr(group, "focus", None)
    if callable(focus):
        focus(window, warp=False)
    else:
        window.focus(warp=False)


def _cascade_defer_configure(window, qtile_obj, group, win_id=None):
    """Wayland: повторить геометрию и фокус после configure, если каскад не менялся."""
    identity = _cascade_state_identity(group)
    if identity is None:
        return

    @_safe_qtile_hook
    def _after_configure():
        """Отложенный вызов не должен трогать окно после смены/снятия каскада."""
        if getattr(window, "defunct", False) or getattr(window, "group", None) is not group:
            return
        state = _cascade_state(group)
        if (
            state is None
            or _cascade_state_identity(group) != identity
            or (win_id is not None and win_id not in state["ids"])
        ):
            return
        try:
            _float_uniform(window, qtile_obj)
            _cascade_focus(window, qtile_obj, group)
        except _CASCADE_ERRORS:
            pass

    try:
        qtile_obj.call_later(0.2, _after_configure)
    except (AttributeError, TypeError, RuntimeError):
        _after_configure()


def _cascade_raise_and_focus(window, qtile_obj, group, win_id=None):
    """Поднять окно каскада сверху и сфокусировать (Wayland — после configure)."""
    window.bring_to_front()
    if IS_WAYLAND:
        _cascade_defer_configure(window, qtile_obj, group, win_id)
    else:
        _cascade_focus(window, qtile_obj, group)


def toggle_floating_all_now(qtile):
    """Каскад всех обычных окон текущей группы; второй клик возвращает их в тайлинг."""
    group = qtile.current_group
    if group is None:
        return
    active = qtile.current_window
    windows = [
        win
        for win in list(group.windows)
        if not getattr(win, "fullscreen", False) and not _is_excluded(_window_identifiers(win))
    ]
    if not windows:
        # Все окна исключены/fullscreen или группа пуста: снять активное состояние
        # текущей сессии, чтобы второй клик не оставил stale-файл.
        try:
            state = cs.load_state(_CASCADE_WM, group.name)
        except (ValueError, ToggleError, OSError):
            state = None
        if state is not None and state["session"] == _QTILE_SESSION:
            _clear_cascade_state(group)
        return
    ordered = sorted(windows, key=lambda win: getattr(win, "wid", 0))
    if active in ordered:
        ordered = [win for win in ordered if win is not active] + [active]
    state = _cascade_state(group)
    if state is None:
        # Прошлый запуск / все окна закрылись — убрать недействительный файл.
        _clear_cascade_state(group)
    # При активном состоянии всегда разворачиваем обратно, даже если все окна уже
    # плавают (включая открытые во время каскада); иначе — прежнее правило.
    cascading = state is None and any(not win.floating for win in ordered)
    if cascading:
        ids = [win.wid for win in ordered if getattr(win, "wid", None) is not None]
        _cascade_write_state(group, ids)
        initial_floating = {win: win.floating for win in ordered}
        try:
            screen = qtile.current_screen
            rect = {
                "x": screen.x,
                "y": screen.y,
                "width": screen.width,
                "height": screen.height,
            }
            for win, (width, height, x, y) in zip(ordered, cascade_geometry(rect, len(ordered))):
                if not win.floating:
                    win.enable_floating()
                _float_cascade(win, qtile, width, height, x, y)
            if active in ordered:
                active.bring_to_front()
        except Exception:
            for win, was_floating in initial_floating.items():
                if win.floating != was_floating:
                    try:
                        (win.enable_floating if was_floating else win.disable_floating)()
                    except _CASCADE_ERRORS:
                        pass
            _clear_cascade_state(group)
            raise
    else:
        try:
            for win in ordered:
                win.disable_floating()
        finally:
            _clear_cascade_state(group)


def toggle_floating_uniform_now(qtile):
    """Переключить плавающий режим с центрированием 75% монитора (кроме исключений)."""
    window = qtile.current_window
    if window is None:
        return
    if window.floating:
        window.disable_floating()
        return
    window.toggle_floating()
    if not _is_excluded(_window_identifiers(window)):
        _float_uniform(window, qtile)


@lazy.function
def toggle_floating_uniform(qtile):
    """Lazy-обёртка для биндинга клавиши."""
    toggle_floating_uniform_now(qtile)


def alt_tab_next(qtile):
    """A-Tab: в каскаде обойти окна каскада с подъёмом; иначе — layout.next()."""
    group = getattr(qtile, "current_group", None)
    state = _cascade_state(group) if group is not None else None
    if group is None or state is None:
        layout = getattr(qtile, "current_layout", None)
        if layout is not None:
            layout.next()
        return
    by_id = {str(getattr(win, "wid", "")): win for win in list(group.windows)}
    ordered = [by_id[win_id] for win_id in state["ids"] if win_id in by_id]
    if not ordered:
        return
    current = getattr(qtile, "current_window", None)
    index = next((i for i, win in enumerate(ordered) if win is current), -1)
    target = ordered[(index + 1) % len(ordered)]
    try:
        group.focus(target, warp=False)
        target.bring_to_front()
    except _CASCADE_ERRORS:
        pass


@hook.subscribe.client_managed
def float_terminator_uniform(window):
    """Новые окна Terminator: 75% полного монитора по центру; в каскаде — сверху и в фокусе.

    Геометрия та же, что у каскадного окна (_float_uniform / wm_floating.float_geometry).
    Вне каскада правило не меняется: только плавание и центрирование. В активном
    каскаде единственный владелец этого окна — данный хук: он добавляет wid в
    состояние после успешного плавания/геометрии/подъёма.
    """
    try:
        identifiers = _window_identifiers(window)
        if _is_excluded(identifiers) or not any(
            _TERMINATOR_CLASS.fullmatch(value) for value in identifiers if isinstance(value, str)
        ):
            return
        if getattr(window, "fullscreen", False):
            return
        qtile_obj = getattr(window, "qtile", None) or qtile
        group = getattr(window, "group", None)
        state = _cascade_state(group) if group is not None else None
        if not window.floating:
            window.enable_floating()
        _float_uniform(window, qtile_obj)
        if state is None:
            return
        window.bring_to_front()
        if not IS_WAYLAND:
            _cascade_focus(window, qtile_obj, group)
        wid = getattr(window, "wid", None)
        win_id = str(wid) if wid is not None and _WINDOW_ID_RE.fullmatch(str(wid)) else None
        if win_id is not None and win_id not in state["ids"]:
            try:
                cs.append_id(_CASCADE_WM, state["ws_id"], win_id, session=_QTILE_SESSION)
            except (ValueError, ToggleError, OSError):
                pass
        if IS_WAYLAND:
            _cascade_defer_configure(window, qtile_obj, group, win_id)
    except _CASCADE_ERRORS:
        pass


@_safe_qtile_hook
def cascade_client_managed(window):
    """Новое обычное окно при активном каскаде: 75% по центру, сверху и в фокусе.

    Окна из EXCLUDE_PATTERNS, fullscreen и Terminator (обрабатывается отдельным
    хуком) не трогаются. Если окно не на текущей группе — не забираем фокус/стол.
    """
    group = getattr(window, "group", None)
    if group is None or getattr(window, "defunct", False):
        return
    identifiers = _window_identifiers(window)
    if _is_excluded(identifiers) or any(
        _TERMINATOR_CLASS.fullmatch(value) for value in identifiers if isinstance(value, str)
    ):
        return
    if getattr(window, "fullscreen", False):
        return
    state = _cascade_state(group)
    if state is None:
        return
    wid = getattr(window, "wid", None)
    if wid is None or not _WINDOW_ID_RE.fullmatch(str(wid)):
        return
    win_id = str(wid)
    if win_id in state["ids"]:
        return
    qtile_obj = getattr(window, "qtile", None) or qtile
    try:
        cs.append_id(_CASCADE_WM, group.name, win_id, session=_QTILE_SESSION)
    except (ValueError, ToggleError, OSError):
        pass
    was_floating = window.floating
    try:
        if not was_floating:
            window.enable_floating()
        _float_uniform(window, qtile_obj)
        _cascade_raise_and_focus(window, qtile_obj, group, win_id)
    except _CASCADE_ERRORS:
        if not was_floating and window.floating:
            try:
                window.disable_floating()
            except _CASCADE_ERRORS:
                pass
        try:
            cs.prune(_CASCADE_WM, group.name, state["ids"], session=_QTILE_SESSION)
        except (ValueError, ToggleError, OSError):
            pass


@_safe_qtile_hook
def cascade_client_killed(window):
    """Убрать закрытое окно из состояния каскада; очистить файл, если окон не осталось."""
    group = getattr(window, "group", None)
    if group is None:
        return
    state = cs.load_state(_CASCADE_WM, group.name)
    if state is None or state["session"] != _QTILE_SESSION:
        return
    if str(getattr(window, "wid", "")) not in state["ids"]:
        return
    # client_killed приходит до group.remove(window) — исключаем само окно.
    live = {
        str(getattr(win, "wid", ""))
        for win in group.windows
        if win is not window and getattr(win, "wid", None) is not None
    }
    cs.prune(_CASCADE_WM, group.name, live, session=_QTILE_SESSION)
