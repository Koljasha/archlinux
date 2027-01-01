# Пути домашнего каталога в конфигах

## Механизм установки
- `packages` ставит в `$HOME/.config` только явный манифест, не весь `config/`:
  для `koljasha_wm` — список `koljasha_configs`, для остальных DE — общие
  каталоги `install_de_configs` (`fish`, `vim`, `htop`, при `with_qt` ещё
  `qt5ct`, `qt6ct`); путь файла: `install_config_tree` → `install_user_file` →
  `render_source`.
- Шаблоны из белого списка `render_source` перед сравнением и установкой
  рендерятся во временную копию: живая установленная копия содержит реальный
  путь пользователя, исходник в репо — плейсхолдер.
- Механизм описан в `~/tmp/archlinux/README.md` («Отдельные правила») и в
  `packages:render_source`.

## Запреты и допустимые формы
- Относительные пути в конфигах запрещены: cwd демона или процесса не равен
  каталогу конфига.
- `~`, `$HOME`, Python `Path.home()` / `os.path.expanduser` / `Path(__file__)`
  допустимы только там, где формат их раскрывает или код сам их обрабатывает:
  - hypr: `$HOME`;
  - niri, i3, sway, polybar: `~`;
  - qtile (Python): `os.path.expanduser`, `Path.home()`, `Path(__file__)`;
  - большинство скриптов: `$HOME`.
- Универсальной поддержки нет: часть ключей waybar/rofi и поля CSV в jgmenu
  требуют абсолютного пути.

## Плейсхолдер и рендер
- Канонический токен исходников репо: `/home/username/...`
  (как в `plank/dock1/launchers/terminator.dockitem`).
- `packages:render_source()` по белому списку заменяет `/home/username` на
  `/home/$username`; имя берётся из `detect_username()` (`id -un`, сверка с
  getent/UID), а не из `$USER`.
- Сейчас в белом списке:
  - `config/waybar/{config-niri,config-sway,config-hyprland,base.jsonc}`;
  - `config/rofi/{menu,cal,cheatsheet}.rasi`;
  - `config/jgmenu/append.csv` — сейчас не устанавливается (`jgmenu`
    исключён из `koljasha_configs`), запись для будущего включения.

## Правила для будущих правок
- В устанавливаемых шаблонах и исходниках `config/` не коммитить
  `/home/koljasha` или другой реальный домашний путь; запрет не касается
  примеров в документации, включая этот файл.
- Новый файл или поле с домашним путём, который формат не раскрывает: писать
  `/home/username` и добавить точный путь в белый список `render_source()`.
- В Python-файлах использовать Python API вместо плейсхолдеров.
- В тестовых фикстурах допустимы нейтральные синтетические пути (`/home/testuser`).
- Живые файлы `~/.config` после установки содержат `/home/koljasha`; не переносить
  рендерённые значения обратно в шаблоны репо, при синхронизации live→repo
  сохранять плейсхолдеры.

## Комментарии
- Короткую пометку у плейсхолдера добавлять только где синтаксис допускает
  комментарии: `//` в waybar JSONC, `/* */` в rofi rasi, `#` в Python.
- Строгий JSON и CSV (`config/jgmenu/append.csv`) комментариев не допускают:
  правило живёт в этом файле, `README.md` и `packages`.
