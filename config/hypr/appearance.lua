-- Внешний вид: безопасный старт на Intel HD Graphics 610 (Kaby Lake-U GT1,
-- 4 потока/2.3 ГГц, 7.7 ГБ). Базовый ориентир — picom: blur_background=false,
-- shadow/radius/fading, frame_opacity=0.9, corner_radius=5.
-- Имена полей сверены с /usr/share/hypr/stubs/hl.meta.lua и hyprland.lua.

hl.config({
    general = {
        gaps_in  = 3, -- фолбэк; значения для столов — в workspaces.lua
        gaps_out = 3, -- фолбэк; меняется правилами столов и layout-cycle.sh
        -- Раскладка и отступы задаются ПЕР СТОЛ в workspaces.lua: 1-3 —
        -- scrolling (niri), 4-10 — monocle (max). Эти general.* — только
        -- фолбэк до применения правил. W-w/W-S-w меняют правило текущего
        -- стола через layout-cycle.sh, а не эти поля.

        border_size = 1,

        -- Палитра §2.4: gray #757575 (фокус), dark_gray #222222 (нефокус).
        col = {
            active_border   = "rgba(757575ff)",
            inactive_border = "rgba(222222ff)",
        },

        resize_on_border = false,
        allow_tearing    = false,
        layout           = "scrolling", -- фолбэк пары niri-max; столы переопределяют
    },

    decoration = {
        rounding = 5, -- picom corner-radius = 5
        active_opacity   = 1.0,
        inactive_opacity = 1.0,
        -- Неактивные окна затемняются на ~20 % (было 35 %); превью ueberzugpp
        -- исключено правилом no_dim=true в apps.lua (остаётся полной яркости).
        dim_inactive     = true,
        dim_strength     = 0.20,

        shadow = {
            enabled      = true,
            range        = 8,
            render_power = 2, -- ниже «тяжёлых» вариантов
            color        = "rgba(00000059)", -- чёрный ~0.35
        },

        blur = { enabled = false }, -- iGPU: не включать без замера FPS

        -- Анимации/fade отключены; blur/glow выключены. slide/popin/workspaces/
        -- layers/border/loop и motion_blur/borderangle — не включать.
    },

    animations = {
        enabled = false, -- анимации/fade полностью отключены
    },

    dwindle = {
        preserve_split = true, -- сохранять пропорции сплита
    },
    scrolling = {
        fullscreen_on_one_column = true,
    },

    -- groupbar по умолчанию enabled=true, а disable_when_only=false рисует
    -- полосу (~14 px) даже у группы с одним окном. В sway одиночная вкладка
    -- шапку не показывает — повторяем это: скрываем groupbar, пока в
    -- группе одно окно. groupbar.enabled включать не надо, он уже true.
    -- Группы (вкладки, W-e) не привязаны к движку W-w — работают в любом.
    group = {
        -- Рамка групп: ярко-жёлтый #ffff00 без прозрачности для активной
        -- и заблокированной, 50% (alpha 0x80) для неактивной (была серой).
        col = {
            border_active          = "rgba(ffff00ff)",
            border_inactive        = "rgba(ffff0080)",
            border_locked_active   = "rgba(ffff00ff)",
            border_locked_inactive = "rgba(ffff0080)",
        },
        groupbar = {
            disable_when_only = true,
            -- gradients=true рисует фон вкладок; alpha 0xcc ≈ 80% непрозрачности,
            -- т.е. 20% прозрачности (было 0xbf — 25%); blur/анимации не включать
            gradients = true,
            col = {
                active   = "rgba(444444cc)",
                inactive = "rgba(222222cc)",
            },
        },
    },

    -- movefocus_cycles_groupfirst оставляем значением по умолчанию (false):
    -- W-Left/Right/H/L не циклируют внутри группы, а выходят наружу.
    -- Переключение вкладок внутри группы — на W-Up/K и W-Down/J (см. keys.lua).

    misc = {
        force_default_wallpaper = 0, -- 0/1 — выключить штатные обои
        disable_hyprland_logo   = true,
    },

    -- уведомление Hyprland об обновлении версии (hyprland-update-screen) не показывать
    ecosystem = {
        no_update_news = true,
    },
})
