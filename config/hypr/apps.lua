-- Правила приложений — перенос sway/apps.conf (столы 4,5,7,8,9,10; плавающие).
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
-- предыдущий фокус). Раскладка стола по умолчанию — monocle (max) для 4-10,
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

-- Стол 4: файлы и заметки
place("pcmanfm",  "^[Pp]cmanfm$",           "4")
place("obsidian", "^md[.]obsidian[.]Obsidian$|^Obsidian$", "4")
-- Стол 5: браузер
place("firefox",  "^firefox$",              "5")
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
local function float(name, class)
    hl.window_rule({
        name  = "float-" .. name,
        match = { class = class },
        float = true,
    })
end

float("terminator",       "^[Tt]erminator$")
float("gnome-screenshot", "^Gnome[-]screenshot$")
float("calculator",       "^org[.]gnome[.]Calculator$|^gnome[-]calculator$")

-- Плавающие окна (terminator, gnome-screenshot, calculator) не группируются:
-- в sway у них был только floating enable, без layout tabbed.
--
-- Для всех окон: аналог sway `urgent enable` — Hyprland сам помечает окна
-- на неактивном столе; отдельное правило не требуется (проверить live).

-- Живая проверка: class/app_id XWayland-окон сверить `hyprctl clients`.
