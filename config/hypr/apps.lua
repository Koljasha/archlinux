-- Правила приложений — перенос sway/apps.conf (столы 5,6,7,8,9,10; плавающие).
-- Имена match-полей и эффектов (float, workspace) сверены с hl.meta.lua и wiki.
-- Эффекты задаются на верхнем уровне правила.
-- ВАЖНО: Hyprland использует RE2, а не Lua-паттерны — `%` здесь не escape.
-- Точка и дефис записаны через классы символов `[.]` / `[-]`.
-- `class` совпадает и с XWayland WM_CLASS, и с Wayland app_id.
-- Поэтому float матчит `class`, а не `initial_class` (тот применяется позже):
-- на сфокусированном столе с monocle окно сначала получает размер full,
-- и float растягивается на весь экран. place матчит initial_class как есть.

-- Приложения открываются на назначенном столе БЕЗ переключения фокуса:
-- workspace = "N silent" (0.57.2: silent включает workspaceSilent и restores
-- предыдущий фокус). Раскладка стола по умолчанию — monocle (max) для 5-10,
-- задана в workspaces.lua. Авто-группировки нет: W-e создаёт/переключает
-- группу вручную. Плавающие правила ниже не маркируются.
-- Живая проверка urgent: Hyprland может пометить стол, если приложение само
-- запросило активацию; иначе нужен отдельный механизм оповещения.
-- Классы статических правил ниже: окна с такими initial_class/class уходят
-- на свой стол или получают свой размер правилом, поэтому каскад их не трогает
-- (каскад не должен перехватывать окна со статическими правилами).
-- RE2 → Lua с сохранением регистра: [.] и [-] — литералы, .* — любая
-- последовательность, остальные точки и дефисы экранируются.
local STATIC_PLACE_PATTERNS = {}
local STATIC_FLOAT_PATTERNS = {}
local function re2_alt_to_lua(pattern)
    return pattern
        :gsub("%[%.%]", "\1")
        :gsub("%.%*", "\2")
        :gsub("%.", "[.]")
        :gsub("\1", "[.]")
        :gsub("\2", ".*")
        :gsub("%-", "%%-")
end

local function add_static_patterns(target, pattern)
    for alt in (pattern .. "|"):gmatch("([^|]*)|") do
        local from, to = alt:find("([-].*)?", 1, true)
        if from then
            -- Lua '?' квантифицирует класс, а не группу: разворачиваем в 2 варианта.
            local head, tail = alt:sub(1, from - 1), alt:sub(to + 1)
            target[#target + 1] = re2_alt_to_lua(head .. tail)
            target[#target + 1] = re2_alt_to_lua(head .. "[-].*" .. tail)
        else
            target[#target + 1] = re2_alt_to_lua(alt)
        end
    end
end

local function place(name, class, ws)
    add_static_patterns(STATIC_PLACE_PATTERNS, class)
    hl.window_rule({
        name  = "ws-" .. ws .. "-" .. name,
        match = { initial_class = class },
        workspace = ws .. " silent",
    })
end

-- Стол 5: браузер
place("firefox",  "^firefox$",              "5")
-- Стол 6: файлы и заметки
place("pcmanfm",  "^[Pp]cmanfm$",           "6")
place("obsidian", "^md[.]obsidian[.]Obsidian$|^Obsidian$", "6")
-- Стол 7: видео
place("vlc",      "^vlc$",                  "7")
-- Стол 8: торренты
place("transmission", "^com[.]transmissionbt[.]transmission$|^transmission[-]gtk$", "8")
-- Стол 9: виртуальные машины и мессенджер
place("virtualbox", "^VirtualBox$",         "9")
place("boxes",      "^org[.]gnome[.]Boxes$|^Gnome[-]boxes$", "9")
place("telegram",   "^org[.]telegram[.]desktop$|^TelegramDesktop$", "9")
-- Стол 10: удалённый доступ и Chrome
place("remmina",    "^org[.]remmina[.]Remmina$|^remmina$", "10")
place("freerdp",    "^xfreerdp$",            "10")
place("gvncviewer", "^[Gg]vncviewer$",       "10")
place("chrome",     "^google[-]chrome$|^Google[-]chrome$", "10")

-- Плавающие окна (было for_window … floating enable).
local function float(name, class, extra)
    add_static_patterns(STATIC_FLOAT_PATTERNS, class)
    local rule = {
        name  = "float-" .. name,
        match = { class = class },
        float = true,
    }
    if extra then
        for k, v in pairs(extra) do
            rule[k] = v
        end
    end
    hl.window_rule(rule)
end

-- Terminator: 75% монитора по центру (1920×1080 → 1440×810 при 240,135).
float("terminator", "^[Tt]erminator$", {
    size = "monitor_w*0.75 monitor_h*0.75",
    move = "(monitor_w-window_w)/2 (monitor_h-window_h)/2",
})
float("gnome-screenshot", "^Gnome[-]screenshot$")
float("calculator",       "^org[.]gnome[.]Calculator$|^gnome[-]calculator$")
-- Диалог GnuPG pinentry (pinentry-gtk / Pinentry-gtk)
float("pinentry",         "^[Pp]inentry([-].*)?$")

-- Превью ranger: ueberzugpp создаёт xdg_toplevel class/title ueberzugpp_<id>.
-- Его собственные windowrule по старому синтаксису в 0.57 не применяются,
-- поэтому окно иначе открывается tiled/fullscreen и забирает фокус.
-- Позиция задаётся динамически ниже (окно на весь монитор и разбитое):
-- IPC movewindowpixel от ueberzugpp в 0.57 Lua не исполняется.
add_static_patterns(STATIC_FLOAT_PATTERNS, "^ueberzugpp_.*$")
hl.window_rule({
    name  = "ueberzugpp-preview",
    match = { class = "^ueberzugpp_.*$" },
    float = true,
    no_initial_focus = true,
    no_focus = true,
    no_follow_mouse = true,
    no_anim = true,
    -- превью остаётся полной яркости: dim_inactive его не затемняет
    no_dim = true,
    border_size = 0,
    rounding = 0,
    no_blur = true,
    no_shadow = true,
})

-- Позиция превью относительно активного окна ranger: при полноэкранном и
-- разбитом окне правая панель ranger начинается с половины его ширины
-- (column_ratios 1,3,4); y — полоса/отступ/2 строки при шрифте 10.
local function place_ueberzugpp(preview)
    local win = hl.get_active_window()
    if not win or win.address == preview.address then
        win = hl.get_last_window()
    end
    if not win then
        return
    end
    local x = win.at.x + math.floor(win.size.x / 2)
    local y = win.at.y + 40
    hl.dispatch(hl.dsp.window.move({ x = x, y = y, window = preview }))
end

-- Активный каскад: окно открывается плавающим 75% по центру и ставится
-- на верхний план inline в window.open (после map: layout target окна уже
-- инициализирован; dispatch resize в window.open_early падает с SIGSEGV
-- в Layout::CSpace::resizeTarget). Никаких dispatch до map.
-- Состояние (_G.hypr_cascade) синхронизируется из Python после строгой
-- проверки долговечного JSON (wm_cascade.state.load_state): в хуке нет
-- ни файлового I/O, ни hyprctl/clients-опроса.
local CASCADE_EXCLUDE = {
    "^pinentry$", "^pinentry[-]",
    "^gnome[-]?calculator$", "^org[.]gnome[.]calculator$",
    "^gnome[-]?screenshot$", "^org[.]gnome[.]screenshot$",
    "^flameshot$",
    "^ueberzugpp_",
}

local function cascade_excluded(name)
    local lower = name:lower()
    for _, pat in ipairs(CASCADE_EXCLUDE) do
        if lower:find(pat) then
            return true
        end
    end
    return false
end

local function cascade_static_class(patterns, name)
    for _, pat in ipairs(patterns) do
        if name:find(pat) then
            return true
        end
    end
    return false
end

-- wm_cascade.state.ws_key(): недопустимые символы → "_", крайние "_" убираются.
local function cascade_ws_key(ws)
    local key = tostring(ws or ""):gsub("[^%a%d_-]+", "_")
    return (key:gsub("^_+", ""):gsub("_+$", ""))
end

-- Строгая проверка схемы синхронизированной таблицы и сессии.
local function cascade_state_ids(ws_id)
    local state = rawget(_G, "hypr_cascade")
    if type(state) ~= "table" then
        return nil
    end
    local session = state.session
    local signature = os.getenv("HYPRLAND_INSTANCE_SIGNATURE")
    if type(session) ~= "string" or session == "" or session ~= (signature or "") then
        return nil
    end
    if type(state.ids) ~= "table" then
        return nil
    end
    local key = cascade_ws_key(ws_id)
    if key == "" then
        return nil
    end
    local entry = state.ids[key]
    if type(entry) ~= "table" then
        return nil
    end
    local ids = {}
    for id, active in pairs(entry) do
        if type(id) == "string" and id:match("^[a-zA-Z0-9_-]+$") and active == true then
            ids[#ids + 1] = id
        end
    end
    if #ids == 0 then
        return nil
    end
    return ids
end

-- round() из Python (banker's rounding) для точного совпадения с float_geometry.
local function cascade_round(n)
    local floor = math.floor(n)
    local frac = n - floor
    if frac > 0.5 then
        return floor + 1
    elseif frac < 0.5 then
        return floor
    end
    return (floor % 2 == 0) and floor or floor + 1
end

local function cascade_float_geometry(mon)
    if not mon then
        return nil
    end
    local ow, oh = tonumber(mon.width), tonumber(mon.height)
    if not ow or not oh then
        return nil
    end
    local ox, oy = tonumber(mon.x) or 0, tonumber(mon.y) or 0
    local w = cascade_round(ow * 0.75)
    local h = cascade_round(oh * 0.75)
    return w, h, cascade_round(ox + (ow - w) / 2), cascade_round(oy + (oh - h) / 2)
end

local function cascade_workspace_active(ws)
    if hl.get_active_workspace then
        local active = hl.get_active_workspace()
        if active ~= nil then
            return active.id == ws.id
        end
    end
    return ws.active == true
end

local function cascade_open(win)
    if not win or not win.address or not win.address:match("^0x[%x]+$") then
        return
    end
    local ws = win.workspace
    if not ws or ws.id == nil or ws.special or win.hidden
        or (win.fullscreen and win.fullscreen ~= 0)
        or (win.fullscreen_client and win.fullscreen_client ~= 0)
    then
        return
    end
    for _, name in ipairs({ win.class, win.initial_class, win.title, win.initial_title }) do
        if name and cascade_excluded(name) then
            return
        end
    end
    if win.initial_class and cascade_static_class(STATIC_PLACE_PATTERNS, win.initial_class) then
        return
    end
    if win.class and cascade_static_class(STATIC_FLOAT_PATTERNS, win.class) then
        return
    end
    local ids = cascade_state_ids(ws.id)
    if not ids then
        return
    end
    -- В state должны быть живые участники каскада на этом же столе,
    -- кроме самого нового окна (live id intersection).
    if not hl.get_workspace_windows then
        return
    end
    local live = hl.get_workspace_windows(ws)
    if type(live) ~= "table" then
        return
    end
    local has_live = false
    for _, other in ipairs(live) do
        if other and other.address and other.address ~= win.address then
            for _, id in ipairs(ids) do
                if other.address == id then
                    has_live = true
                    break
                end
            end
        end
        if has_live then
            break
        end
    end
    if not has_live then
        return
    end
    local w, h, x, y = cascade_float_geometry(win.monitor or ws.monitor)
    if not w then
        return
    end
    local target = "address:" .. win.address
    -- Сначала float, затем размер/позиция: resize до float может примениться
    -- к tiled-окну. Повтор в том же тике убирает 1 px дрейфа 0.57.2 без опроса.
    hl.dispatch(hl.dsp.window.float({ action = "enable", window = target }))
    hl.dispatch(hl.dsp.window.resize({ x = w, y = h, window = target }))
    hl.dispatch(hl.dsp.window.move({ x = x, y = y, window = target }))
    hl.dispatch(hl.dsp.window.resize({ x = w, y = h, window = target }))
    hl.dispatch(hl.dsp.window.move({ x = x, y = y, window = target }))
    hl.dispatch(hl.dsp.window.alter_zorder({ window = target, mode = "top" }))
    if cascade_workspace_active(ws) then
        hl.dispatch(hl.dsp.focus({ window = target }))
    end
    -- Долговечное состояние обновляется уже после визуальной dispatch:
    -- помощник только append_id, без hyprctl и без повторной геометрии.
    hl.exec_cmd("$HOME/.config/scripts/wm-cascade.sh hypr-open --append-only " ..
        win.address .. " " .. cascade_ws_key(ws.id))
end

-- После перезагрузки конфига Lua-глобал может быть сброшен: восстанавливаем
-- его из долговечного состояния (безопасно, без геометрии/повторного dispatch).
hl.on("config.reloaded", function()
    hl.exec_cmd("$HOME/.config/scripts/wm-cascade.sh hypr-open --sync")
end)

hl.on("window.open", function(win)
    if win.class and win.class:match("^ueberzugpp_") then
        place_ueberzugpp(win)
    else
        cascade_open(win)
    end
end)

-- Плавающие окна (terminator, gnome-screenshot, calculator) не группируются:
-- в sway у них был только floating enable, без layout tabbed.
--
-- Для всех окон: аналог sway `urgent enable` — Hyprland сам помечает окна
-- на неактивном столе; отдельное правило не требуется (проверить live).

-- Живая проверка: class/app_id XWayland-окон сверить `hyprctl clients`.
