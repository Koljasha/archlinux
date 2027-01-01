-- Клавиши: канон ~/.config/sway/keys.conf (§2.1). X11-only-клавиши не переносим.
-- Форматы hl.bind/диспетчеров сверены с официальным примером, stubs и wiki 0.55/0.57.
-- description в opts hl.bind → поле description в `hyprctl binds -j` (шпаргалка WM).
-- Секции шпаргалки: `-- @section: <название>` перед группой биндов
-- (парсер ~/.config/scripts/wm_cheatsheet/hypr.lua, только комментарии).

local mod = "SUPER" -- W
local alt = "ALT"   -- A
local S   = "$HOME/.config/scripts"
local cfg = "$HOME/.config/hypr"
local terminal = "~/.config/scripts/shell.sh alacritty"

-- @section: Основное
hl.bind(mod .. " + SHIFT + Q", hl.dsp.window.close(), { description = "Закрыть окно" }) -- W-S-q
hl.bind(mod .. " + SHIFT + R", hl.dsp.reload_config(), { description = "Перезагрузить конфиг" }) -- W-S-r
hl.bind(mod .. " + R", hl.dsp.exec_cmd(S .. "/bar-restart.sh"), { description = "Перезапустить панель" }) -- W-r
hl.bind(mod .. " + SHIFT + P", hl.dsp.exec_cmd(S .. "/power.sh"), { description = "Меню питания" }) -- W-S-p
hl.bind(mod .. " + CONTROL + P", hl.dsp.exec_cmd(S .. "/power.sh exit"), { description = "Выход" }) -- W-C-p
hl.bind(mod .. " + Insert", hl.dsp.exec_cmd("~/.local/opt/gigaam/dictate toggle"),
    { repeating = false, description = "Голосовой ввод (переключить)" })
hl.bind(mod .. " + F1", hl.dsp.exec_cmd("~/.local/opt/gigaam/dictate toggle"),
    { repeating = false, description = "Голосовой ввод (переключить)" })
hl.bind(mod .. " + Pause", hl.dsp.exec_cmd(S .. "/utils.sh lock"), { description = "Блокировка экрана" }) -- W-Pause
hl.bind(mod .. " + CONTROL + B", hl.dsp.exec_cmd(S .. "/setbg.sh"), { description = "Обои" }) -- W-C-b
hl.bind(mod .. " + " .. alt .. " + CONTROL + Delete",
    hl.dsp.exec_cmd("systemctl -i reboot"), { description = "Перезагрузка системы" }) -- W-A-C-Delete

-- @section: Меню
hl.bind(mod .. " + grave", hl.dsp.exec_cmd(S .. "/menu.sh"), { description = "Меню" }) -- W-grave
hl.bind(mod .. " + SHIFT + slash", hl.dsp.exec_cmd(S .. "/wm-cheatsheet.sh"),
    { description = "Шпаргалка клавиш" }) -- Шпаргалка клавиш
hl.bind(mod .. " + A", hl.dsp.exec_cmd("rofi -show drun"), { description = "Запуск приложений" })
hl.bind(mod .. " + SHIFT + A", hl.dsp.exec_cmd("rofi -show run"), { description = "Запуск команды" })
hl.bind(mod .. " + Tab", hl.dsp.exec_cmd("rofi -show window"), { description = "Список окон" })

-- @section: Управление
hl.bind(mod .. " + SHIFT + Z", hl.dsp.exec_cmd(S .. "/brightness.sh change"), { description = "Яркость" })
hl.bind(mod .. " + CONTROL + T", hl.dsp.exec_cmd(S .. "/brightness.sh temperature"),
    { description = "Цветовая температура" })
hl.bind(mod .. " + C", hl.dsp.exec_cmd(S .. "/clipboard.sh"), { description = "Буфер обмена" })
hl.bind(mod .. " + S", hl.dsp.exec_cmd(S .. "/password.sh"), { description = "Пароли" })
hl.bind(mod .. " + SHIFT + S", hl.dsp.exec_cmd(S .. "/password.sh generate"), { description = "Генерация пароля" })
hl.bind(mod .. " + Z", hl.dsp.exec_cmd(S .. "/volume.sh change"), { description = "Громкость" })
hl.bind(mod .. " + X", hl.dsp.exec_cmd(S .. "/workspaces.sh change"), { description = "Выбор стола" })
hl.bind(mod .. " + SHIFT + X", hl.dsp.exec_cmd(S .. "/workspaces.sh move"), { description = "Перенести на стол" })

-- @section: Система: XF86
-- Как в sway/keys.conf — через pactl (не wpctl).
hl.bind("XF86AudioRaiseVolume",
    hl.dsp.exec_cmd("pactl set-sink-volume @DEFAULT_SINK@ +5%"),
    { locked = true, repeating = true, description = "Громкость +5%" })
hl.bind("XF86AudioLowerVolume",
    hl.dsp.exec_cmd("pactl set-sink-volume @DEFAULT_SINK@ -5%"),
    { locked = true, repeating = true, description = "Громкость −5%" })
hl.bind("XF86AudioMute",
    hl.dsp.exec_cmd("pactl set-sink-mute @DEFAULT_SINK@ toggle"),
    { locked = true, description = "Звук: вкл/выкл" })
-- Яркость XF86 — дополнительно по примеру Hyprland; канон — W-S-z.
hl.bind("XF86MonBrightnessUp",
    hl.dsp.exec_cmd("brightnessctl -e4 -n2 set 5%+"),
    { locked = true, repeating = true, description = "Яркость +" })
hl.bind("XF86MonBrightnessDown",
    hl.dsp.exec_cmd("brightnessctl -e4 -n2 set 5%-"),
    { locked = true, repeating = true, description = "Яркость −" })

-- @section: Скриншоты и сервисы
hl.bind("Print", hl.dsp.exec_cmd(S .. "/screenshot.sh full"), { description = "Скриншот экрана" })
hl.bind(mod .. " + Print", hl.dsp.exec_cmd(S .. "/screenshot.sh region"), { description = "Скриншот области" })
hl.bind(mod .. " + SHIFT + Print", hl.dsp.exec_cmd(S .. "/screenshot.sh edit"),
    { description = "Скриншот в редакторе" })
hl.bind(mod .. " + SHIFT + N", hl.dsp.exec_cmd("dunstctl close-all"), { description = "Закрыть уведомления" })
hl.bind(mod .. " + CONTROL + N", hl.dsp.exec_cmd("dunstctl history-pop"), { description = "История уведомлений" })
hl.bind(mod .. " + SHIFT + V", hl.dsp.exec_cmd(S .. "/vpn-singbox.sh change"), { description = "VPN" })
hl.bind(mod .. " + SHIFT + U", hl.dsp.exec_cmd(S .. "/updates.sh change"), { description = "Обновление системы" })

-- @section: Приложения
hl.bind(mod .. " + Return", hl.dsp.exec_cmd(terminal), { description = "Терминал Alacritty" })
hl.bind(mod .. " + SHIFT + Return", hl.dsp.exec_cmd(S .. "/shell.sh terminator"),
    { description = "Терминал Terminator" })
hl.bind(mod .. " + CONTROL + Return", hl.dsp.exec_cmd("alacritty --command ranger"),
    { description = "Файловый менеджер Ranger" })
hl.bind(mod .. " + B", hl.dsp.exec_cmd("firefox"), { description = "Браузер Firefox" })
hl.bind(mod .. " + T", hl.dsp.exec_cmd("terminator -x htop"), { description = "Монитор процессов Htop" })
hl.bind("XF86Explorer", hl.dsp.exec_cmd("pcmanfm"), { description = "Файловый менеджер PcmanFm" })
hl.bind("XF86HomePage", hl.dsp.exec_cmd("google-chrome-stable"), { description = "Браузер Chrome" })
hl.bind("XF86Mail", hl.dsp.exec_cmd("obsidian"), { description = "Заметки Obsidian" })
hl.bind("XF86Tools", hl.dsp.exec_cmd("Telegram"), { description = "Мессенджер Telegram" })
hl.bind("XF86Calculator", hl.dsp.exec_cmd("gnome-calculator"), { description = "Калькулятор" })

-- @section: Фокус и движение
local keys_dir = {
    { "Left", "H", "left" }, { "Down", "J", "down" },
    { "Up", "K", "up" },     { "Right", "L", "right" },
}
local dir_labels = { left = "влево", down = "вниз", up = "вверх", right = "вправо" }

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
    local dir_text = dir_labels[dir]
    if dir == "up" or dir == "down" then
        local vf = vertical_focus(dir)
        hl.bind(mod .. " + " .. d[1], vf, { description = "Фокус окна: " .. dir_text })
        hl.bind(mod .. " + " .. d[2], vf, { description = "Фокус окна: " .. dir_text })
    else
        hl.bind(mod .. " + " .. d[1], hl.dsp.focus({ direction = dir }),
            { description = "Фокус окна: " .. dir_text })
        hl.bind(mod .. " + " .. d[2], hl.dsp.focus({ direction = dir }),
            { description = "Фокус окна: " .. dir_text })
    end
    hl.bind(mod .. " + SHIFT + " .. d[1], hl.dsp.window.move({ direction = dir }),
        { description = "Переместить окно: " .. dir_text })
    hl.bind(mod .. " + SHIFT + " .. d[2], hl.dsp.window.move({ direction = dir }),
        { description = "Переместить окно: " .. dir_text })
end

-- Размер: W-C-arrows/hjkl (шаг 5px; dy > 0 — увеличить высоту, как sway grow height).
local resize = {
    { "Left",  "H", -5,  0, "влево" }, { "Right", "L",  5,  0, "вправо" },
    { "Down",  "J",  0,  5, "вниз" },  { "Up",    "K",  0, -5, "вверх" },
}
for _, r in ipairs(resize) do
    local d = { x = r[3], y = r[4], relative = true }
    local desc = "Изменить размер окна: " .. r[5]
    hl.bind(mod .. " + CONTROL + " .. r[1], hl.dsp.window.resize(d),
        { repeating = true, description = desc })
    hl.bind(mod .. " + CONTROL + " .. r[2], hl.dsp.window.resize(d),
        { repeating = true, description = desc })
end

-- Следующее окно (A-Tab): в активном каскаде текущего стола cycle_next()
-- без фильтров обходит и тайловые, и плавающие окна, затем alter_zorder top
-- поднимает новоактивное окно; вне каскада — ровно прежний tiled-цикл
-- без смены z-порядка.
-- В monocle вызов идёт через layoutMessage cyclenext/cycleprev, поэтому
-- переключение работает и в monocle (обычный query-цикл отфильтровал бы
-- неактивные окна — там они input-blocked).
-- Альтернатива с поиском по названию: W-Tab → rofi -show window.
-- _G.hypr_cascade синхронизируется из wm_cascade/hypr_open.py:
-- { session = HYPRLAND_INSTANCE_SIGNATURE,
--   ids = { [ws_key] = { [window_address] = true } } }, при отсутствии
-- каскада глобал равен nil. Доступен биндингам из той же Lua-VM.
local function cascade_active_on_active_workspace()
    local state = rawget(_G, "hypr_cascade")
    if type(state) ~= "table" or type(state.ids) ~= "table" then
        return false
    end
    local signature = os.getenv("HYPRLAND_INSTANCE_SIGNATURE")
    if type(state.session) ~= "string" or state.session == ""
        or state.session ~= (signature or "") then
        return false
    end
    local ws = hl.get_active_workspace and hl.get_active_workspace()
    if not ws or ws.id == nil then
        return false
    end
    local key = (tostring(ws.id):gsub("[^%a%d_-]+", "_"):gsub("^_+", ""):gsub("_+$", ""))
    local entry = key ~= "" and state.ids[key]
    if type(entry) ~= "table" then
        return false
    end
    local ids = {}
    for id, active in pairs(entry) do
        if type(id) == "string" and id:match("^[a-zA-Z0-9_-]+$") and active == true then
            ids[id] = true
        end
    end
    if not next(ids) then
        return false
    end
    if not hl.get_workspace_windows then
        return false
    end
    local live = hl.get_workspace_windows(ws)
    if type(live) ~= "table" then
        return false
    end
    for _, win in ipairs(live) do
        if win and win.address and ids[win.address] then
            return true
        end
    end
    return false
end

hl.bind(alt .. " + Tab", function()
    if cascade_active_on_active_workspace() then
        hl.dispatch(hl.dsp.window.cycle_next())
        hl.dispatch(hl.dsp.window.alter_zorder({ mode = "top" }))
    else
        hl.dispatch(hl.dsp.window.cycle_next({ tiled = true }))
    end
end, { description = "Следующее окно" })

-- @section: Раскладки и режимы
-- W-w: цикл раскладки внутри пары ТЕКУЩЕГО стола: monocle <-> scrolling
-- (пара niri-max) или monocle <-> dwindle (пара tiling-max). Пара не меняется;
-- Waybar кликает тот же скрипт.
hl.bind(mod .. " + W", hl.dsp.exec_cmd(cfg .. "/layout-cycle.sh cycle"),
    { description = "Раскладка" })
-- W-S-w: переключить пару текущего стола niri-max <-> tiling-max.
-- Если сейчас monocle — раскладка остаётся monocle, меняется только пара;
-- иначе non-max сразу сменяется scrolling <-> dwindle под новую пару.
hl.bind(mod .. " + SHIFT + W", hl.dsp.exec_cmd(cfg .. "/layout-cycle.sh toggle-pair"),
    { description = "Сменить пару раскладок" })
-- W-e: нативная группа/tabs; в sway W-S-w был split v, W-e — ориентация сплита.
-- В группе W-Up/K и W-Down/J переключают вкладки (см. vertical_focus).
hl.bind(mod .. " + E", hl.dsp.group.toggle(), { description = "Группа окон" })
hl.bind(mod .. " + SHIFT + F", hl.dsp.exec_cmd(S .. "/wm-floating.sh toggle-active hyprland"),
    { description = "Плавающее окно" })
hl.bind(mod .. " + CONTROL + O", hl.dsp.window.fullscreen({ action = "toggle" }),
    { description = "Полный экран" })
hl.bind(mod .. " + CONTROL + F", hl.dsp.exec_cmd(S .. "/wm-floating.sh toggle-all hyprland"),
    { description = "Каскад всех окон" })

-- W-S-space: сабмап ресайза (аналог sway mode "  ").
hl.bind(mod .. " + SHIFT + space", hl.dsp.submap("resize"),
    { description = "Режим изменения размера" })
hl.define_submap("resize", function()
    for _, r in ipairs(resize) do
        local d = { x = r[3], y = r[4], relative = true }
        local desc = "Изменить размер окна: " .. r[5]
        hl.bind(r[1], hl.dsp.window.resize(d), { repeating = true, description = desc })
        hl.bind(r[2], hl.dsp.window.resize(d), { repeating = true, description = desc })
    end
    hl.bind("Return", hl.dsp.submap("reset"), { description = "Выйти из режима" })
    hl.bind("Escape", hl.dsp.submap("reset"), { description = "Выйти из режима" })
    hl.bind(mod .. " + SHIFT + space", hl.dsp.submap("reset"), { description = "Выйти из режима" })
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

hl.bind(mod .. " + CONTROL + space", hl.dsp.submap("gaps"),
    { description = "Режим отступов" })
hl.define_submap("gaps", function()
    hl.bind("Down",  function() gap(5) end,  { repeating = true, description = "Увеличить отступы" })
    hl.bind("Right", function() gap(5) end,  { repeating = true, description = "Увеличить отступы" })
    hl.bind("Up",    function() gap(-5) end, { repeating = true, description = "Уменьшить отступы" })
    hl.bind("Left",  function() gap(-5) end, { repeating = true, description = "Уменьшить отступы" })
    hl.bind("Return", hl.dsp.submap("reset"), { description = "Выйти из режима" })
    hl.bind("Escape", hl.dsp.submap("reset"), { description = "Выйти из режима" })
    hl.bind(mod .. " + CONTROL + space", hl.dsp.submap("reset"), { description = "Выйти из режима" })
end)

-- @section: Столы
for i = 1, 10 do
    local key = i % 10 -- 10 → клавиша 0
    hl.bind(mod .. " + " .. key, hl.dsp.focus({ workspace = i }),
        { description = "Рабочий стол " .. i })
    -- sway: move container to workspace X; workspace X.
    -- В 0.57.2 hlWindowMove читает follow и по умолчанию follow=true
    -- (silent=false): окно переносится И фокус переходит на новый стол,
    -- как в sway. Явно follow указывать не нужно.
    hl.bind(mod .. " + SHIFT + " .. key,
        hl.dsp.window.move({ workspace = i }), { description = "На стол " .. i })
end

-- A-C-Left/Right (h/l): только существующие столы на ЭТОМ мониторе
-- (sway prev_on_output/next_on_output). Селектор m-1/m+1 ограничен текущим
-- монитором; e-1/e+1 охватывал бы все мониторы (проверено в Resolver.cpp).
hl.bind(alt .. " + CONTROL + Left",  hl.dsp.focus({ workspace = "m-1" }),
    { description = "Предыдущий стол на мониторе" })
hl.bind(alt .. " + CONTROL + H",     hl.dsp.focus({ workspace = "m-1" }),
    { description = "Предыдущий стол на мониторе" })
hl.bind(alt .. " + CONTROL + Right", hl.dsp.focus({ workspace = "m+1" }),
    { description = "Следующий стол на мониторе" })
hl.bind(alt .. " + CONTROL + L",     hl.dsp.focus({ workspace = "m+1" }),
    { description = "Следующий стол на мониторе" })

-- A-C-Down/Up (j/k): перенос активного окна по всем 10 столам с заворотом.
-- Ветка hyprland в scripts/wm.sh уже есть: workspaces.sh работает как в sway.
hl.bind(alt .. " + CONTROL + Down",
    hl.dsp.exec_cmd(S .. "/workspaces.sh move-prev"), { description = "Предыдущий стол" })
hl.bind(alt .. " + CONTROL + J",
    hl.dsp.exec_cmd(S .. "/workspaces.sh move-prev"), { description = "Предыдущий стол" })
hl.bind(alt .. " + CONTROL + Up",
    hl.dsp.exec_cmd(S .. "/workspaces.sh move-next"), { description = "Следующий стол" })
hl.bind(alt .. " + CONTROL + K",
    hl.dsp.exec_cmd(S .. "/workspaces.sh move-next"), { description = "Следующий стол" })

-- Скретчпад: special workspace вместо sway scratchpad.
hl.bind(mod .. " + SHIFT + BackSpace",
    hl.dsp.window.move({ workspace = "special:scratchpad" }), { description = "В скрэтчпад" })
hl.bind(mod .. " + BackSpace",
    hl.dsp.workspace.toggle_special("scratchpad"), { description = "Показать скрэтчпад" })

-- @section: Мышь
-- mouse:272 — ЛКМ (таскать), mouse:273 — ПКМ (ресайз), флаг mouse задан
-- официальным примером (в stubs поле не перечислено).
hl.bind(mod .. " + mouse:272", hl.dsp.window.drag(), { mouse = true, description = "Перетащить окно" })
hl.bind(mod .. " + mouse:273", hl.dsp.window.resize(), { mouse = true, description = "Изменить размер окна" })
hl.bind(mod .. " + CONTROL + mouse:273", hl.dsp.window.resize(),
    { mouse = true, description = "Изменить размер окна" })
