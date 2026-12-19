"""Снимать превью изображения перед запуском внешнего приложения.

Причина: на Wayland (Hyprland/Sway) ueberzugpp рисует превью отдельным
плавающим окном, которое остаётся поверх только что запущенного приложения
(например VLC) — виден устаревший кадр. Сам ranger 1.9.4 убирает изображение
только при перерисовке/закрытии (Pager.clear_image), но не перед
rifle.execute. Хук на `execute.before` отправляет ueberzug `remove` до запуска;
на X11/Qtile (chafa, отдельного окна нет) это безвредно.

Но сразу после запуска main-loop ranger перерисовывает виджеты: `Pager.draw`
взводит `need_redraw_image`, `browser._draw_file` снова вызывает `set_image`,
и через ~7 мс `draw_image` отправляет `add` — превью возвращается. Поэтому
дополнительно на ~1.5 с выключаем `fm.settings.preview_images` (это чистит
`fm.previews`) и сбрасываем в None `image` только у виджетов с реальным
изображением: повторная перерисовка уже не может запланировать `add`.
Настройку возвращает фоновый таймер без вызова `ui.redraw` из потока — превью
появится при следующей навигации/перерисовке/фокусе.

Выключаем настройку только если она включена в момент запуска и мы ещё не
подавляли превью. Если превью выключено — настройку и таймер не трогаем, но
изображения всё равно снимаем. Повторный запуск во время подавления
перезаводит таймер, сохраняя подавление; по срабатыванию таймера состояние
сбрасывается, и следующий запуск снова считывает текущее значение настройки.

Стандартный механизм хуков ranger: плагин переопределяет ranger.api.hook_init,
в котором биндится сигнал (см. /usr/share/doc/ranger/examples/plugin_fasd_add.py).
"""

import threading
from contextlib import suppress

import ranger.api

_RESTORE_DELAY = 1.5
_HOOK_INIT_OLD = ranger.api.hook_init


def hook_init(fm):
    # Состояние подавления живёт в замыкании hook_init, не на уровне модуля.
    timer: threading.Timer | None = None
    suppressed = False
    saved_preview_images = False

    def restore_preview_images():
        nonlocal timer, suppressed, saved_preview_images
        # Возвращаем настройку только если выключили её мы.
        if suppressed:
            with suppress(Exception):
                fm.settings.preview_images = saved_preview_images
        suppressed = False
        saved_preview_images = False
        timer = None

    def clear_preview_before_execute():
        nonlocal timer, suppressed, saved_preview_images

        # Best effort: никогда не срываем запуск приложения, если превью
        # выключено, изображения нет, другой displayer или UI ещё не готов.
        try:
            ui = fm.ui
        except AttributeError:
            return
        if ui is None:
            return

        candidates = []

        pager = getattr(ui, "pager", None)
        if pager is not None:
            candidates.append(pager)

        try:
            browser = ui.browser
        except AttributeError:
            browser = None
        if browser is not None:
            embedded = getattr(browser, "pager", None)
            if embedded is not None:
                candidates.append(embedded)
            try:
                columns = browser.columns
                last = columns[-1] if columns else None
            except (AttributeError, IndexError, TypeError):
                last = None
            if last is not None:
                candidates.append(last)

        # ranger рисует превью в main pager, embedded pager или последней
        # колонке (ui.draw_images). clear_image(force=True) реально шлёт
        # image_displayer.clear() только там, где image_drawn == True.
        # Сбой превью (нет displayer'а, закрытый поток, chafa и т.п.) не должен
        # срывать запуск приложения — намеренно гасим любые ошибки здесь.
        for widget in candidates:
            with suppress(Exception):
                widget.clear_image(force=True)

        # Повторный запуск, пока таймер висит: снимаем старый таймер, но
        # сохраняем подавление и сохранённое значение — второй execute.before
        # не должен перезаписывать состояние или отменять возврат настройки.
        if timer is not None:
            with suppress(Exception):
                timer.cancel()
            timer = None

        # Подавляем только если превью включено сейчас и мы ещё не подавляли:
        # при выключенном превью настройку и таймер не трогаем.
        if not suppressed:
            current = False
            with suppress(Exception):
                current = bool(fm.settings.preview_images)
            if current:
                saved_preview_images = True
                suppressed = True

        if suppressed:
            # Выключение preview_images чистит fm.previews, поэтому следующий
            # _draw_file не вызовет set_image(path).
            with suppress(Exception):
                fm.settings.preview_images = False

        # Сбрасываем image только у виджетов с реальным изображением: у
        # текстового превью image может быть потоком/источником — не трогаем.
        for widget in candidates:
            with suppress(Exception):
                if getattr(widget, "image", None):
                    widget.set_image(None)

        # Возвращаем настройку фоновым таймером без ui.redraw из потока
        # (не stream-safe). Превью вернётся при следующем redraw/навигации.
        if suppressed:
            timer = threading.Timer(_RESTORE_DELAY, restore_preview_images)
            timer.daemon = True
            with suppress(Exception):
                timer.start()

    fm.signal_bind("execute.before", clear_preview_before_execute)
    return _HOOK_INIT_OLD(fm)


ranger.api.hook_init = hook_init  # ty: ignore[invalid-assignment]
