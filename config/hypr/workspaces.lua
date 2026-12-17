-- Столы id 1..10 (wm-parity §2.2), метки дословно из sway/config.
-- Столы не persistent: создаются при использовании; Waybar показывает только
-- существующие (с окнами) плюс активный. Поле default_name есть в hl.meta.lua
-- (HL.WorkspaceRuleSpec). Метка — только отображаемое имя; числовой id
-- сохраняется, поэтому W-1..W-0 остаются числовыми биндами. Живая проверка:
-- Waybar (модуль hyprland/workspaces) показывает наши метки; если числовой
-- селектор перестанет работать — убрать default_name и передать иконки в
-- Waybar по id стола.

-- Раскладка И отступы хранятся в правиле каждого стола (десять независимых
-- наборов): 1-3 — scrolling (niri), 4-10 — monocle (max), включая стол 6.
-- Пара режимов по умолчанию — niri-max; её переключает layout-cycle.sh.
-- Геометрия 0.57.2: у dwindle/scrolling внешние поля 3 px и 6 px между
-- колонками; у monocle внешний отступ 1 px, как у Max в Qtile.
-- Поля layout/gaps_in/gaps_out и CssGap-таблица подтверждены в 0.57.2.

local labels = {
    "1:  ",
    "2:  ",
    "3:  ",
    "4:  ",
    "5:  ",
    "6:  ",
    "7:  ",
    "8:  ",
    "9:  ",
    "10:  ",
}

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
