# Изолированные проверки WM: рецепты и безопасность

Цель: воспроизводимо проверять каскад, клавиши и геометрию без касания живой
сессии пользователя. Контракт каскада — `wm-parity.md` §2.1.3, статус — §7.1,
живой чек-лист — `wm-cascade-check.md`, жёсткие запреты — `wm-parity.md` §0.1.
Эмпирически подтверждены только Sway headless, i3/Qtile X11 на Xvfb и Niri во
вложенном Sway (пакеты `wm-parity.md` §1); изолированный Hyprland 0.57.2 на этой
машине невозможен (§3.5), для него — живой фолбэк (§4).

## 1. Жёсткое правило безопасности (урок инцидента)

- **Никогда** не использовать `pkill`, `killall`, `kill $(pgrep ...)`,
  отрицательные/групповые PID и убийство по имени процесса. Инцидент: субагент
  выполнил `pkill -x alacritty` и закрыл **живые терминалы пользователя в Sway**.
  Разрешены только точные PID собственных тестовых дочерних процессов, записанные
  при запуске (`cmd & echo $!`); предпочтительнее выход композитора/IPC изолированной
  сессии. При необходимости снять «осиротевший» процесс — сверрить точный PID с
  `/proc/<pid>/cmdline` и приватным каталогом запуска, не имя.
- Не посылать команды в живые `SWAYSOCK`, `I3SOCK`,
  `HYPRLAND_INSTANCE_SIGNATURE`, `NIRI_SOCKET`, не трогать `DISPLAY=:0` и чужие
  `Xauthority`; не запускать второй композитор с общим DRM/D-Bus/live-окружением.
  Перед запуском проверить `env` на `DISPLAY`, `WAYLAND_DISPLAY`, `XDG_*`,
  `DBUS_*`, `SWAYSOCK`, `I3SOCK`, `NIRI_SOCKET`,
  `HYPRLAND_INSTANCE_SIGNATURE`: значения должны указывать только в приватный
  каталог теста.
- **Валидаторы конфигов тоже опасны:** запускать `Hyprland --verify-config` с
  унаследованным живым окружением нельзя — он выполнил `config.reloaded`,
  запустил `wm-cascade.sh hypr-open --sync` и попытался создать IPC-сокет Hyprland.
  Такие проверки — только в изолированном temp env с приватным
  `XDG_RUNTIME_DIR`, либо ограничиться статическим парсером (`luac -p`).
- После прогона сверить, что живые окна/сессия/фокус не изменились; живые
  перезапуски и приёмку выполняет пользователь (`wm-parity.md` §7.1).

## 2. Общий метод

1. Выделить приватный каталог в `/tmp/opencode/...` (например,
   `D=$(mktemp -d /tmp/opencode/wm-test.XXXXXX)`), внутри — `config/`,
   `runtime/` (`chmod 0700`), `cache/`, `Xauthority`.
2. Запускать вводимые процессы в очищенном окружении, чтобы не задеть
   сессионный D-Bus, systemd-юниты, портал, панель и автозапуск:

```sh
env -u DISPLAY -u WAYLAND_DISPLAY -u SWAYSOCK -u I3SOCK \
    -u NIRI_SOCKET -u HYPRLAND_INSTANCE_SIGNATURE \
    XDG_RUNTIME_DIR="$D/runtime" XDG_CACHE_HOME="$D/cache" \
    XDG_CONFIG_HOME="$D/config" dbus-run-session -- <wm>
```
3. Минимальный конфиг: только базовые настройки и тестовые бинды; без
   `exec autostart.sh`, панели, `swaybg`, systemd, `xdg-desktop-portal`.
4. Записывать **точные PID** композитора и каждого тестового окна; cleanup —
   выход композитора по сохранённому PID, затем точные PID уцелевших детей.
   Никаких `pkill`/`killall`/`kill` по имени (§1).

## 3. Проверенные рецепты

### 3.1 Sway headless

```sh
D=$(mktemp -d /tmp/opencode/sway-test.XXXXXX)
mkdir -p "$D/runtime" "$D/config" "$D/cache" && chmod 0700 "$D/runtime"
env -u DISPLAY -u WAYLAND_DISPLAY -u I3SOCK -u NIRI_SOCKET \
    -u HYPRLAND_INSTANCE_SIGNATURE \
    XDG_RUNTIME_DIR="$D/runtime" XDG_CACHE_HOME="$D/cache" \
    XDG_CONFIG_HOME="$D/config" \
    WLR_BACKENDS=headless WLR_LIBINPUT_NO_DEVICES=1 \
    WLR_RENDERER_ALLOW_SOFTWARE=1 \
    dbus-run-session -- sway -c "$D/config/sway.conf" &
echo $! > "$D/sway.pid"
```

- Выход `HEADLESS-1` 1280×720; управлять через приватный сокет:
  `SWAYSOCK="$D/runtime/sway-ipc.<uid>.<pid>.sock" swaymsg -t get_tree`.
- Скриншоты `grim` + пиксельные проверки через `magick` работают (можно
  проверять геометрию/стек окон по цветам тестовых окон). При активном каскаде
  новое окно Sway скрыто `opacity 0` до проявления: поллинг 5 мс,
  `SWAY_HIDE_MIN` 0.08 с, дедлайн 0.6 с (live ~87–166 мс от map), поэтому
  пиксельные проверки снимать после unhide (`wm-parity.md` §2.1.3).
- Если конфиг всё же запускает `swaybg`, убрать его из минимального конфига;
  при завершении убедиться, что дочерний `swaybg` ушёл вместе с Sway, и при
  необходимости снять только его точный PID.

### 3.2 i3 на приватном Xvfb

```sh
D=$(mktemp -d /tmp/opencode/i3-test.XXXXXX)
mkdir -p "$D/runtime" "$D/config" && chmod 0700 "$D/runtime"
xauth -f "$D/Xauthority" add :77 . "$(openssl rand -hex 16)"
Xvfb :77 -screen 0 1280x1024x24 -nolisten tcp -auth "$D/Xauthority" &
echo $! > "$D/xvfb.pid"
env -u DISPLAY -u WAYLAND_DISPLAY -u SWAYSOCK -u I3SOCK -u NIRI_SOCKET \
    -u HYPRLAND_INSTANCE_SIGNATURE \
    DISPLAY=:77 XAUTHORITY="$D/Xauthority" XDG_RUNTIME_DIR="$D/runtime" \
    dbus-run-session -- i3 -a -c "$D/config/i3.conf" &
echo $! > "$D/i3.pid"
```

- Минимальный конфиг i3 обязан содержать `font`; `-a` только отключает autostart,
  а не создаёт сокет: приватный `i3-ipc-*.sock` появляется в `$D/runtime` благодаря
  `XDG_RUNTIME_DIR`. Найти его там и передать `I3SOCK` явно в `i3-msg`.
- Ранний неописанный прогон i3 + polybar под Xvfb теперь покрывается этим
  рецептом: добавить `polybar` в ту же приватную сессию без системного
  автозапуска.
- Завершение: точный PID `i3`, затем точный PID `Xvfb`, затем удалить `$D`.

### 3.3 Qtile на приватном Xvfb

- Тот же приватный `Xvfb` и `XAUTHORITY` (§3.2), минимальный конфиг Qtile,
  `mkdir -p "$D/home"` и **обязательно приватный `XDG_CACHE_HOME="$D/cache"`**:
  Qtile пишет `$XDG_CACHE_HOME/qtile/qtilesocket...`, иначе попадёт в живой кэш.
- Запуск в очищенном env с приватным D-Bus (точный PID записать сразу):

```sh
env -u DISPLAY -u WAYLAND_DISPLAY -u SWAYSOCK -u I3SOCK \
    -u NIRI_SOCKET -u HYPRLAND_INSTANCE_SIGNATURE \
    DISPLAY=:77 XAUTHORITY="$D/Xauthority" \
    XDG_RUNTIME_DIR="$D/runtime" XDG_CACHE_HOME="$D/cache" \
    XDG_CONFIG_HOME="$D/config" HOME="$D/home" \
    dbus-run-session -- qtile start -c "$D/config/config.py" -b x11 &
echo $! > "$D/qtile.pid"
```
- `qtile cmd-obj` направлять в приватный сокет из `$D/cache/qtile/`; cleanup —
  точный PID `qtile`, затем точный PID `Xvfb`.

### 3.4 Niri (вложенный в изолированный headless Sway)

- Нативного headless-флага у Niri нет; поднять изолированный headless Sway
  (§3.1): при приватном `XDG_RUNTIME_DIR="$D/runtime"` он создаёт свой Wayland-
  сокет именно там. Найти его и подставить **basename** в `WAYLAND_DISPLAY`
  вложенного Niri (без `--session`):

```sh
SWAY_WL=$(find "$D/runtime" -maxdepth 1 -name 'wayland-*' ! -name '*.lock' | head -1)
env -u DISPLAY -u SWAYSOCK -u I3SOCK -u HYPRLAND_INSTANCE_SIGNATURE \
    NIRI_CONFIG="$D/config/config.kdl" NIRI_DISABLE_SYSTEM_MANAGER_NOTIFY=1 \
    WAYLAND_DISPLAY="${SWAY_WL##*/}" XDG_RUNTIME_DIR="$D/runtime" \
    dbus-run-session -- niri &
echo $! > "$D/niri.pid"
```
- Свой сокет Niri найти там же
  (`NIRI_SOCKET=$(find "$D/runtime" -maxdepth 1 -type s -name 'niri*' | head -1)`)
  и передать внутренним клиентам; оба сокета приватные, не пересекаются с живым
  `wayland-0`.
- Скриншоты — `grim` изнутри вложенного Niri; cleanup по точным PID Niri и Sway.

### 3.5 Hyprland 0.57.2: изоляция на этой машине невозможна

Проверено в изолированном PID/user-пространстве без воздействия на живую сессию:

- Прямой headless: Aquamarine 0.16.0 `CBackend::create() failed` /
  `no allocator available` (Headless backend `drmFD = -1`; Hyprland нужен drm fd
  для сборки `CGBMAllocator`).
- Вложенный под headless Sway 1.12: несовпадение версий `xdg_wm_base` (Sway
  объявляет v5, Aquamarine требует v6).
- Вложенный под Niri 26.12: `zwp_linux_dmabuf_v1` (Niri даёт v3, нужно v4 и
  `get_default_feedback`; Wayland-бэкенду также нужен `main_device` render fd).
- Вложенный под Qtile 0.37.1 Wayland: `Missing protocols` / нет аллокатора →
  `CBackend::create()` fail.
- По исходникам Aquamarine 0.16.0 обязательны `xdg_wm_base` v6,
  `zwp_linux_dmabuf_v1` v4, `wl_compositor` v6, `wl_seat` v9, `wl_shm` v1;
  env/флага для снижения версий или software pixman нет. Другие композиторы
  (labwc, river, wayfire, weston, cage, kwin_wayland, mutter) не установлены;
  version-bridging Wayland-прокси + экспорт host GPU render node — вне
  допустимого.

Вывод: рецепта изоляции нет; для Hyprland только живой фолбэк (§4) либо
офлайн-тесты и статический разбор Lua.

## 4. Фолбэк: живая проверка только при невозможности изоляции

Применяется только когда изолированный запуск WM недоступен (например,
Hyprland), и только по `wm-cascade-check.md` §0:

1. До начала записать текущий стол/группу, фокус и список пользовательских окон
   (только чтение).
2. Создать новый временный стол/группу без пользовательских окон, открывать
   тестовые окна по одному, фиксируя **точные PID**.
3. Минимальное время в каскаде; не трогать чужие окна и не переключать живые
   сессии; cleanup по точным PID, затем вернуть записанные стол/фокус.
4. Запреты §1 действуют без исключений; живая приёмка пользователем остаётся
   обязательной (`wm-parity.md` §7.1).
