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
local function place(name, class, ws)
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

hl.on("window.open", function(win)
    if win.class and win.class:match("^ueberzugpp_") then
        place_ueberzugpp(win)
    end
end)

-- Плавающие окна (terminator, gnome-screenshot, calculator) не группируются:
-- в sway у них был только floating enable, без layout tabbed.
--
-- Для всех окон: аналог sway `urgent enable` — Hyprland сам помечает окна
-- на неактивном столе; отдельное правило не требуется (проверить live).

-- Живая проверка: class/app_id XWayland-окон сверить `hyprctl clients`.
