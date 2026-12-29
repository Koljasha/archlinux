-- Устройства ввода: раскладка и трекбол — канон из sway/input.conf (§2.9).
-- resolve_binds_by_sym=false ≡ sway --to-code: бинды работают в русской раскладке.

hl.config({
    input = {
        kb_layout  = "us,ru",
        kb_options = "grp:alt_shift_toggle,grp_led:scroll",

        numlock_by_default    = true,
        resolve_binds_by_sym  = false,

        follow_mouse = 1,
        sensitivity  = 0, -- глобально не меняем; ниже — только устройство
    },
})

-- Не перемещать курсор при смене фокуса: клик по taskbar и фокус с клавиатуры
-- не уводят мышь в центр окна (как в sway). cursor.no_warps проверен в 0.57.2.
hl.config({
    cursor = {
        no_warps = true,
    },
})

-- Основной трекбол: /proc/bus/input/devices → Name="Kensington Expert Mouse"
-- (bus/usb, VID 047d / PID 1020). Hyprland 0.57.2 переводит имя в нижний
-- регистр и заменяет пробелы, запятые и переводы строк на '-' (m_hlName);
-- `hyprctl devices` печатает именно его. Поэтому в hl.device пишем
-- "kensington-expert-mouse", а НЕ sway-идентификатор 1149:4128:… — он не совпадёт.
-- При дублировании имени (виртуальный mirror от evdev-remap)
-- Hyprland даёт второму устройству суффикс '-1'; настраиваем оба имени, чтобы
-- параметры применились вне зависимости от того, какое из них базовое.
-- sway pointer_accel 0.10 ↔ Hyprland sensitivity 0.10 (оба -1.0…1.0).
for _, name in ipairs({
    "kensington-expert-mouse",
    "kensington-expert-mouse-1",
}) do
    hl.device({
        name           = name,
        sensitivity    = 0.10,
        scroll_method  = "on_button_down",
        scroll_button  = 273, -- 0x111 / BTN_RIGHT, X11 ScrollButton 3
        scroll_factor  = 0.4, -- 0.6 ещё быстро, 0.4 — идеально (как в sway)
    })
end

-- У Kensington полное совпадение со sway: scroll_method, scroll_button,
-- scroll_factor и scroll_button_lock (bool) поддерживаются в 0.57.2.
-- libinput не имеет аналогов ScrollPixelDistance/ButtonMapping; файл
-- /etc/X11/xorg.conf.d/70-trackball.conf не трогаем.

-- Прочие трекболы из sway/input.conf сейчас не подключены. Шаблоны даны
-- нормализованными именами (как их печатает `hyprctl devices`); точное имя
-- и возможный суффикс дубликата '-1' нужно сверить живой командой:
-- hl.device({ name = "kensington-orbit-fusion", sensitivity = -0.40,
--     scroll_method = "on_button_down", scroll_button = 279 }) -- 0x117/BTN_TASK
-- hl.device({ name = "deft-pro-trackball", sensitivity = -0.30,
--     scroll_method = "on_button_down", scroll_button = 279 })
-- hl.device({ name = "huge-trackball", sensitivity = -0.30,
--     scroll_method = "on_button_down", scroll_button = 279 })
-- hl.device({ name = "logitech-mx-ergo", scroll_method = "on_button_down",
--     scroll_button = 279, scroll_button_lock = true }) -- X11 ScrollButtonLock 1
-- hl.device({ name = "nordic-2.4g-wireless-receiver-mouse",
--     sensitivity = -0.80, scroll_method = "on_button_down",
--     scroll_button = 279, scroll_button_lock = true })
-- Живая проверка: скролл назначенной кнопкой, курсор не «улетает».
