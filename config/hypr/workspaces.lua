-- Столы id 1..10 (wm-parity §2.2), метки читаются из единого источника
-- ~/.config/scripts/settings.sh (include в i3/sway + парсеры wm.sh/setbg.sh/Qtile).
-- Столы не persistent: создаются при использовании; Waybar показывает только
-- существующие (с окнами) плюс активный. Поле default_name есть в hl.meta.lua
-- (HL.WorkspaceRuleSpec). Метка — только отображаемое имя; числовой id
-- сохраняется, поэтому W-1..W-0 остаются числовыми биндами. Живая проверка:
-- Waybar (custom/ws-0..9, wsbar.py — wm-parity §2.5) показывает наши метки;
-- если числовой селектор перестанет работать — убрать default_name и передать
-- иконки в Waybar по id стола.

-- Раскладка И отступы хранятся в правиле каждого стола (десять независимых
-- наборов): 1-3 — scrolling (niri), 4-10 — monocle (max), включая стол 6.
-- Пара режимов по умолчанию — niri-max; её переключает layout-cycle.sh.
-- Геометрия 0.57.2: у dwindle/scrolling внешние поля 3 px и 6 px между
-- колонками; у monocle внешний отступ 1 px, как у Max в Qtile.
-- Поля layout/gaps_in/gaps_out и CssGap-таблица подтверждены в 0.57.2.

local home = os.getenv("HOME")
if not home then
    error("workspaces.lua: HOME не задан")
end
local conf = home .. "/.config/scripts/settings.sh"
local fh, err = io.open(conf, "r")
if not fh then
    error("workspaces.lua: не прочитать " .. conf .. ": " .. tostring(err))
end

local labels = {}
for line in fh:lines() do
    local num, label = line:match('^set %$workspace(%d+) "(.*)"$')
    if num then
        labels[tonumber(num)] = label
    end
end
fh:close()
for i = 1, 10 do
    if not labels[i] then
        error("workspaces.lua: нет метки стола " .. tostring(i) .. " в " .. conf)
    end
end

for i = 1, 10 do
    local is_max = i >= 4
    hl.workspace_rule({
        workspace    = tostring(i),
        default_name = labels[i],
        layout       = is_max and "monocle" or "scrolling",
        gaps_in      = 3,
        gaps_out     = is_max and 1 or { top = 3, right = 0, bottom = 3, left = 0 },
    })
end
