-- Секции шпаргалки Hyprland: загрузить ~/.config/hypr/keys.lua со stub hl,
-- собрать hl.bind в порядке вызовов (совпадает с `hyprctl binds -j`) и
-- сопоставить каждый binds с ближайшим предшествующим `-- @section: <имя>`.
-- Запуск: /usr/bin/lua ~/.config/scripts/wm_cheatsheet_hypr.lua <keys.lua>

local path = arg and arg[1]
if not path then
    io.stderr:write("usage: lua wm_cheatsheet_hypr.lua <keys.lua>\n")
    os.exit(1)
end

local source, serr = io.open(path, "rb")
if not source then
    io.stderr:write(serr .. "\n")
    os.exit(1)
end

local lines = {}
for line in source:lines() do
    lines[#lines + 1] = line
end
source:close()

local sections = {} -- {line = number, name = string} по порядку маркеров
for i, line in ipairs(lines) do
    local name = line:match("^%s*%-%-%s*@section:%s*(.-)%s*$")
    if name and name ~= "" then
        sections[#sections + 1] = { line = i, name = name }
    end
end

local function section_at(lineno)
    local current = "Клавиши"
    for _, s in ipairs(sections) do
        if s.line <= lineno then
            current = s.name
        else
            break
        end
    end
    return current
end

-- Универсальный токен для hl.dsp.*: цепочки и вызовы возвращают себя.
local dsp
dsp = setmetatable({}, {
    __index = function()
        return dsp
    end,
    __call = function()
        return dsp
    end,
})

local captured = {}
local hl = setmetatable({
    dsp = dsp,
    bind = function(keys, dispatcher, opts)
        local info = debug.getinfo(2, "l")
        local desc = ""
        if type(opts) == "table" then
            desc = tostring(opts.description or opts.desc or "")
        end
        captured[#captured + 1] = {
            section = section_at(info and info.currentline or 0),
            description = desc,
        }
    end,
    -- Hyprland исполняет функцию сабмапа сразу при загрузке, поэтому бинды
    -- попадают в общий поток в том же порядке, что и в `hyprctl binds -j`.
    define_submap = function(name, reset_or_fn, maybe_fn)
        local fn = type(reset_or_fn) == "function" and reset_or_fn or maybe_fn
        if type(fn) == "function" then
            fn()
        end
    end,
    dispatch = function() end,
    exec_cmd = function() end,
    get_active_window = function()
        return nil
    end,
    get_active_workspace = function()
        return nil
    end,
    get_config = function()
        return 3
    end,
    config = function() end,
    on = function() end,
}, {
    __index = function()
        return function() end
    end,
})

_G.hl = hl
local chunk, cerr = loadfile(path)
if not chunk then
    io.stderr:write(cerr .. "\n")
    os.exit(1)
end
local ok, rerr = pcall(chunk)
if not ok then
    io.stderr:write(rerr .. "\n")
    os.exit(1)
end

local function json_string(s)
    return '"'
        .. tostring(s or ""):gsub('[%c\\"]', function(c)
            if c == '"' then
                return '\\"'
            elseif c == "\\" then
                return "\\\\"
            elseif c == "\b" then
                return "\\b"
            elseif c == "\f" then
                return "\\f"
            elseif c == "\n" then
                return "\\n"
            elseif c == "\r" then
                return "\\r"
            elseif c == "\t" then
                return "\\t"
            end
            return string.format("\\u%04x", c:byte())
        end)
        .. '"'
end

local out = {}
for _, item in ipairs(captured) do
    out[#out + 1] = '{"section":' .. json_string(item.section)
        .. ',"description":' .. json_string(item.description) .. "}"
end
io.write("[", table.concat(out, ","), "]\n")
