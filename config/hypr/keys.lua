-- Клавиши: канон ~/.config/sway/keys.conf (§2.1). X11-only-клавиши не переносим.
-- Форматы hl.bind/диспетчеров сверены с официальным примером, stubs и wiki 0.55/0.57.

local mod = "SUPER" -- W
local alt = "ALT"   -- A
local S   = "$HOME/.config/scripts"
local cfg = "$HOME/.config/hypr"
local terminal = "~/.config/scripts/shell.sh alacritty"

---------- Основное ----------
hl.bind(mod .. " + SHIFT + Q", hl.dsp.window.close())                          -- W-S-q
hl.bind(mod .. " + SHIFT + R", hl.dsp.reload_config())                         -- W-S-r
hl.bind(mod .. " + R", hl.dsp.exec_cmd(S .. "/bar-restart.sh"))                  -- W-r — рестарт панели
hl.bind(mod .. " + SHIFT + P", hl.dsp.exec_cmd(S .. "/power.sh"))              -- W-S-p
hl.bind(mod .. " + CONTROL + P", hl.dsp.exec_cmd(S .. "/power.sh exit"))       -- W-C-p
hl.bind(mod .. " + Insert", hl.dsp.exec_cmd("~/.local/opt/gigaam/dictate toggle"), { repeating = false })
hl.bind(mod .. " + F1", hl.dsp.exec_cmd("~/.local/opt/gigaam/dictate toggle"),      { repeating = false })
hl.bind(mod .. " + Pause", hl.dsp.exec_cmd(S .. "/utils.sh lock"))             -- W-Pause
hl.bind(mod .. " + CONTROL + B", hl.dsp.exec_cmd(S .. "/setbg.sh"))            -- W-C-b
hl.bind(mod .. " + " .. alt .. " + CONTROL + Delete",
    hl.dsp.exec_cmd("systemctl -i reboot"))                                   -- W-A-C-Delete

---------- Меню ----------
hl.bind(mod .. " + grave", hl.dsp.exec_cmd(S .. "/menu.sh"))                  -- W-grave
hl.bind(mod .. " + A", hl.dsp.exec_cmd("rofi -show drun"))
hl.bind(mod .. " + SHIFT + A", hl.dsp.exec_cmd("rofi -show run"))
hl.bind(mod .. " + Tab", hl.dsp.exec_cmd("rofi -show window"))

---------- Управление ----------
hl.bind(mod .. " + SHIFT + Z", hl.dsp.exec_cmd(S .. "/brightness.sh change"))
hl.bind(mod .. " + CONTROL + T", hl.dsp.exec_cmd(S .. "/brightness.sh temperature"))
hl.bind(mod .. " + C", hl.dsp.exec_cmd(S .. "/clipboard.sh"))
hl.bind(mod .. " + S", hl.dsp.exec_cmd(S .. "/password.sh"))
hl.bind(mod .. " + SHIFT + S", hl.dsp.exec_cmd(S .. "/password.sh generate"))
hl.bind(mod .. " + Z", hl.dsp.exec_cmd(S .. "/volume.sh change"))
hl.bind(mod .. " + X", hl.dsp.exec_cmd(S .. "/workspaces.sh change"))
hl.bind(mod .. " + SHIFT + X", hl.dsp.exec_cmd(S .. "/workspaces.sh move"))

---------- Система: XF86 (locked) ----------
-- Как в sway/keys.conf — через pactl (не wpctl).
hl.bind("XF86AudioRaiseVolume",
    hl.dsp.exec_cmd("pactl set-sink-volume @DEFAULT_SINK@ +5%"), { locked = true, repeating = true })
hl.bind("XF86AudioLowerVolume",
    hl.dsp.exec_cmd("pactl set-sink-volume @DEFAULT_SINK@ -5%"), { locked = true, repeating = true })
hl.bind("XF86AudioMute",
    hl.dsp.exec_cmd("pactl set-sink-mute @DEFAULT_SINK@ toggle"), { locked = true })
-- Яркость XF86 — дополнительно по примеру Hyprland; канон — W-S-z.
hl.bind("XF86MonBrightnessUp",
    hl.dsp.exec_cmd("brightnessctl -e4 -n2 set 5%+"), { locked = true, repeating = true })
hl.bind("XF86MonBrightnessDown",
    hl.dsp.exec_cmd("brightnessctl -e4 -n2 set 5%-"), { locked = true, repeating = true })

---------- Скриншоты / уведомления / сервисы ----------
hl.bind("Print", hl.dsp.exec_cmd(S .. "/screenshot.sh full"))
hl.bind(mod .. " + Print", hl.dsp.exec_cmd(S .. "/screenshot.sh region"))
hl.bind(mod .. " + SHIFT + Print", hl.dsp.exec_cmd(S .. "/screenshot.sh edit"))
hl.bind(mod .. " + SHIFT + N", hl.dsp.exec_cmd("dunstctl close-all"))
hl.bind(mod .. " + CONTROL + N", hl.dsp.exec_cmd("dunstctl history-pop"))
hl.bind(mod .. " + SHIFT + V", hl.dsp.exec_cmd(S .. "/vpn-singbox.sh change"))
hl.bind(mod .. " + SHIFT + U", hl.dsp.exec_cmd(S .. "/updates.sh change"))

---------- Приложения ----------
hl.bind(mod .. " + Return", hl.dsp.exec_cmd(terminal))
hl.bind(mod .. " + SHIFT + Return", hl.dsp.exec_cmd(S .. "/shell.sh terminator"))
hl.bind(mod .. " + CONTROL + Return", hl.dsp.exec_cmd("alacritty --command ranger"))
hl.bind(mod .. " + B", hl.dsp.exec_cmd("firefox"))
hl.bind(mod .. " + T", hl.dsp.exec_cmd("terminator -x htop"))
hl.bind("XF86Explorer", hl.dsp.exec_cmd("pcmanfm"))
hl.bind("XF86HomePage", hl.dsp.exec_cmd("google-chrome-stable"))
hl.bind("XF86Mail", hl.dsp.exec_cmd("obsidian"))
hl.bind("XF86Tools", hl.dsp.exec_cmd("Telegram"))
hl.bind("XF86Calculator", hl.dsp.exec_cmd("gnome-calculator"))

---------- Фокус и движение окон ----------
local keys_dir = {
    { "Left", "H", "left" }, { "Down", "J", "down" },
    { "Up", "K", "up" },     { "Right", "L", "right" },
}

-- W-Up/K и W-Down/J:
--   в группе (вкладки, W-e) — prev/next по стопке, как Qtile Columns;
--   в monocle — cycleprev/cyclenext по тайловым окнам (tiled=true вызывает
--     layoutMessage);
--   иначе (dwindle/scrolling) — обычный направленный фокус.
-- Движок берём из tiled_layout текущего стола, а не из general.layout —
-- тот лишь фолбэк; реальные раскладки заданы правилами столов (ws 5-10 monocle/max).
-- Повтор клавиши не включаем (repeating по умолчанию false).
local function vertical_focus(dir)
    return function()
        local win = hl.get_active_window()
        if win and win.group then
            if dir == "up" then
                hl.dispatch(hl.dsp.group.prev())
            else
                hl.dispatch(hl.dsp.group.next())
            end
            return
        end
        local ws = hl.get_active_workspace()
        if ws and ws.tiled_layout == "monocle" then
            hl.dispatch(hl.dsp.window.cycle_next({ next = (dir == "down"), tiled = true }))
            return
        end
        hl.dispatch(hl.dsp.focus({ direction = dir }))
    end
end

for _, d in ipairs(keys_dir) do
    local dir = d[3]
    if dir == "up" or dir == "down" then
        local vf = vertical_focus(dir)
        hl.bind(mod .. " + " .. d[1], vf)
        hl.bind(mod .. " + " .. d[2], vf)
    else
        hl.bind(mod .. " + " .. d[1], hl.dsp.focus({ direction = dir }))
        hl.bind(mod .. " + " .. d[2], hl.dsp.focus({ direction = dir }))
    end
    hl.bind(mod .. " + SHIFT + " .. d[1], hl.dsp.window.move({ direction = dir }))
    hl.bind(mod .. " + SHIFT + " .. d[2], hl.dsp.window.move({ direction = dir }))
end

-- Размер: W-C-arrows/hjkl (шаг 5px; dy > 0 — увеличить высоту, как sway grow height).
local resize = {
    { "Left",  "H", -5,  0 }, { "Right", "L",  5,  0 },
    { "Down",  "J",  0,  5 }, { "Up",    "K",  0, -5 },
}
for _, r in ipairs(resize) do
    local d = { x = r[3], y = r[4], relative = true }
    hl.bind(mod .. " + CONTROL + " .. r[1], hl.dsp.window.resize(d), { repeating = true })
    hl.bind(mod .. " + CONTROL + " .. r[2], hl.dsp.window.resize(d), { repeating = true })
end

-- Следующее окно (A-Tab): cycle_next({tiled=true}) обходит только тайловые окна.
-- В monocle вызов идёт через layoutMessage cyclenext/cycleprev, поэтому
-- переключение работает и в monocle (обычный query-цикл отфильтровал бы
-- неактивные окна — там они input-blocked). Floating-окна не циклируются.
-- Альтернатива с поиском по названию: W-Tab → rofi -show window.
hl.bind(alt .. " + Tab", hl.dsp.window.cycle_next({ tiled = true }))

---------- Раскладки и режимы ----------
-- W-w: цикл раскладки внутри пары ТЕКУЩЕГО стола: monocle <-> scrolling
-- (пара niri-max) или monocle <-> dwindle (пара tiling-max). Пара не меняется;
-- Waybar кликает тот же скрипт.
hl.bind(mod .. " + W", hl.dsp.exec_cmd(cfg .. "/layout-cycle.sh cycle"))
-- W-S-w: переключить пару текущего стола niri-max <-> tiling-max.
-- Если сейчас monocle — раскладка остаётся monocle, меняется только пара;
-- иначе non-max сразу сменяется scrolling <-> dwindle под новую пару.
hl.bind(mod .. " + SHIFT + W", hl.dsp.exec_cmd(cfg .. "/layout-cycle.sh toggle-pair"))
-- W-e: нативная группа/tabs; в sway W-S-w был split v, W-e — ориентация сплита.
-- В группе W-Up/K и W-Down/J переключают вкладки (см. vertical_focus).
hl.bind(mod .. " + E", hl.dsp.group.toggle())
hl.bind(mod .. " + SHIFT + F", hl.dsp.exec_cmd(S .. "/toggle-floating.py hyprland"))
hl.bind(mod .. " + CONTROL + F", hl.dsp.window.fullscreen({ action = "toggle" }))

-- W-S-space: сабмап ресайза (аналог sway mode "  ").
hl.bind(mod .. " + SHIFT + space", hl.dsp.submap("resize"))
hl.define_submap("resize", function()
    for _, r in ipairs(resize) do
        local d = { x = r[3], y = r[4], relative = true }
        hl.bind(r[1], hl.dsp.window.resize(d), { repeating = true })
        hl.bind(r[2], hl.dsp.window.resize(d), { repeating = true })
    end
    hl.bind("Return", hl.dsp.submap("reset"))
    hl.bind("Escape", hl.dsp.submap("reset"))
    hl.bind(mod .. " + SHIFT + space", hl.dsp.submap("reset"))
end)

-- W-C-space: сабмап отступов (аналог sway mode "  "): ±5 к gaps_in.
-- hl.get_config("general.gaps_in") возвращает CssGap-таблицу
-- {top,right,bottom,left}, а не число: берём top, иначе шаги не складывались
-- бы и Up/Left всегда давали 0. Считаем от текущего значения с накоплением.
-- ВАЖНО: gaps_in в Hyprland глобален, а не локальное `gaps inner current`
-- sway — изменение действует на все столы. Живая проверка.
local function gap(delta)
    local cur = hl.get_config("general.gaps_in")
    if type(cur) == "table" then
        cur = tonumber(cur.top) or tonumber(cur.left) or tonumber(cur.gaps_in) or 3
    elseif type(cur) ~= "number" then
        cur = 3
    end
    hl.config({ general = { gaps_in = math.max(0, cur + delta) } })
end

hl.bind(mod .. " + CONTROL + space", hl.dsp.submap("gaps"))
hl.define_submap("gaps", function()
    hl.bind("Down",  function() gap(5) end,  { repeating = true })
    hl.bind("Right", function() gap(5) end,  { repeating = true })
    hl.bind("Up",    function() gap(-5) end, { repeating = true })
    hl.bind("Left",  function() gap(-5) end, { repeating = true })
    hl.bind("Return", hl.dsp.submap("reset"))
    hl.bind("Escape", hl.dsp.submap("reset"))
    hl.bind(mod .. " + CONTROL + space", hl.dsp.submap("reset"))
end)

---------- Столы ----------
for i = 1, 10 do
    local key = i % 10 -- 10 → клавиша 0
    hl.bind(mod .. " + " .. key, hl.dsp.focus({ workspace = i }))
    -- sway: move container to workspace X; workspace X.
    -- В 0.57.2 hlWindowMove читает follow и по умолчанию follow=true
    -- (silent=false): окно переносится И фокус переходит на новый стол,
    -- как в sway. Явно follow указывать не нужно.
    hl.bind(mod .. " + SHIFT + " .. key,
        hl.dsp.window.move({ workspace = i }))
end

-- A-C-Left/Right (h/l): только существующие столы на ЭТОМ мониторе
-- (sway prev_on_output/next_on_output). Селектор m-1/m+1 ограничен текущим
-- монитором; e-1/e+1 охватывал бы все мониторы (проверено в Resolver.cpp).
hl.bind(alt .. " + CONTROL + Left",  hl.dsp.focus({ workspace = "m-1" }))
hl.bind(alt .. " + CONTROL + H",     hl.dsp.focus({ workspace = "m-1" }))
hl.bind(alt .. " + CONTROL + Right", hl.dsp.focus({ workspace = "m+1" }))
hl.bind(alt .. " + CONTROL + L",     hl.dsp.focus({ workspace = "m+1" }))

-- A-C-Down/Up (j/k): перенос активного окна по всем 10 столам с заворотом.
-- Ветка hyprland в scripts/wm.sh уже есть: workspaces.sh работает как в sway.
hl.bind(alt .. " + CONTROL + Down",
    hl.dsp.exec_cmd(S .. "/workspaces.sh move-prev"))
hl.bind(alt .. " + CONTROL + J",
    hl.dsp.exec_cmd(S .. "/workspaces.sh move-prev"))
hl.bind(alt .. " + CONTROL + Up",
    hl.dsp.exec_cmd(S .. "/workspaces.sh move-next"))
hl.bind(alt .. " + CONTROL + K",
    hl.dsp.exec_cmd(S .. "/workspaces.sh move-next"))

-- Скретчпад: special workspace вместо sway scratchpad.
hl.bind(mod .. " + SHIFT + BackSpace",
    hl.dsp.window.move({ workspace = "special:scratchpad" }))
hl.bind(mod .. " + BackSpace",
    hl.dsp.workspace.toggle_special("scratchpad"))

---------- Мышь ----------
-- mouse:272 — ЛКМ (таскать), mouse:273 — ПКМ (ресайз), флаг mouse задан
-- официальным примером (в stubs поле не перечислено).
hl.bind(mod .. " + mouse:272", hl.dsp.window.drag(),   { mouse = true })
hl.bind(mod .. " + mouse:273", hl.dsp.window.resize(), { mouse = true })
hl.bind(mod .. " + CONTROL + mouse:273", hl.dsp.window.resize(), { mouse = true })
