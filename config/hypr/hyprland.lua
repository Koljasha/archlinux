-- Hyprland 0.57.2 — точка входа (только Lua; hyprland.conf не создаём).
-- Канон поведения/цветов/клавиш — ~/.config/sway/* (wm-parity §2.1–2.4).

require("appearance")
require("input")
require("workspaces")
require("apps")
require("keys")

-- Автозапуск: вызываем тонкую обёртку так же, как sway/config вызывает свою.
-- Общая логика (панель, апплеты, WM_NAME) — ~/.config/scripts/autostart.sh.
--
-- Ветка hyprland в scripts/wm.sh уже есть (WM_ORDER, wm_exit, wm_bar_kind,
-- wm_bar_start, wm_set_wallpaper): общий autostart.sh принимает аргумент,
-- а workspaces.sh/power.sh/setbg.sh работают как в sway.
-- Живая проверка: waybar с config-hyprland и обои через swaybg.
hl.on("hyprland.start", function()
    hl.exec_cmd("$HOME/.config/hypr/autostart.sh")

    -- Обои: один swaybg через существующий setbg.sh (hyprpaper не используем).
    -- misc.force_default_wallpaper = 0 отключает штатные обои Hyprland.
    -- Фолбэк: если setbg.sh не поставит обои, swaybg запускается напрямую.
    hl.exec_cmd("$HOME/.config/scripts/setbg.sh default || { " ..
        "command -v swaybg >/dev/null 2>&1 && " ..
        "swaybg -i /usr/share/backgrounds/archlinux/simple.png -m fill " ..
        "> /tmp/swaybg-hyprland.log 2>&1 & }")
end)
