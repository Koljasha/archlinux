-- Hyprland 0.57.2 — точка входа (только Lua; hyprland.conf не создаём).
-- Канон поведения/цветов/клавиш — ~/.config/sway/* (wm-parity §2.1–2.4).

require("appearance")
require("input")
require("workspaces")
require("apps")
require("keys")

-- Фолбэк обоев: WALLPAPER_DEFAULT из общего settings.sh (тот же парсер, что в
-- workspaces.lua; setbg.sh читает его же). Ошибка — сразу, как в workspaces.lua.
local home = os.getenv("HOME")
if not home then
    error("hyprland.lua: HOME не задан")
end
local conf = home .. "/.config/scripts/settings.sh"
local fh, err = io.open(conf, "r")
if not fh then
    error("hyprland.lua: не прочитать " .. conf .. ": " .. tostring(err))
end
local wallpaper_default
for line in fh:lines() do
    local value = line:match('^set %$WALLPAPER_DEFAULT "(.*)"$')
    if value then
        wallpaper_default = value
        break
    end
end
fh:close()
if not wallpaper_default or wallpaper_default == "" then
    error("hyprland.lua: нет WALLPAPER_DEFAULT в " .. conf)
end
-- Значение из settings.sh доверенное, но экранируем кавычки для шелла.
local wallpaper_quoted = "'" .. (wallpaper_default:gsub("'", "'\\''")) .. "'"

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
    -- Фолбэк: если setbg.sh не поставит обои, swaybg запускается напрямую
    -- с WALLPAPER_DEFAULT из settings.sh.
    hl.exec_cmd("$HOME/.config/scripts/setbg.sh || { " ..
        "command -v swaybg >/dev/null 2>&1 && " ..
        "swaybg -i " .. wallpaper_quoted .. " -m fill " ..
        "> /tmp/swaybg-hyprland.log 2>&1 & }")
end)
