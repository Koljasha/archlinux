#!/usr/bin/env bash

#
# показываем память как htop | btop
# Значения и округление как у htop 3.5.3 (Meter_humanUnit).
# Без аргументов — формат polybar ("3.59 Gb•7.65 Gb");
# аргумент compact — компактный формат ("3.59G•7.65G", в MiB "512M").
#

style=""
if [ "${1:-}" = "compact" ]; then
    style="compact"
fi

exec awk -v style="$style" '
# htop Meter_humanUnit: переводим кБ в K/M/G, точность 2/1/0 знака и
# округление вверх в интервалах (9.99,10) и (99.9,100).
function human(kb,   v, i, precision, limit, unit) {
    v = kb
    i = 0
    while (v >= 1024) { v /= 1024; i++ }
    precision = 0
    if (i > 0) {
        precision = (v <= 9.99) ? 2 : ((v <= 99.9) ? 1 : 0)
        if (precision < 2) {
            limit = (precision == 1) ? 10.0 : 100.0
            if (v < limit) v = limit
        }
    }
    split("Kb Mb Gb Tb Pb Eb", units, " ")
    u = (i < 5) ? units[i + 1] : "Eb"
    unit = " " u
    if (style == "compact") unit = substr(u, 1, 1)
    return sprintf("%.*f%s", precision, v, unit)
}
/^MemTotal:/     { total_kb = $2 }
/^MemFree:/      { free_kb = $2 }
/^Buffers:/      { buffers_kb = $2 }
/^Cached:/       { cached_kb = $2 }
/^SReclaimable:/ { reclaim_kb = $2 }
/^Shmem:/        { shmem_kb = $2 }
END {
    used_diff = free_kb + cached_kb + reclaim_kb + buffers_kb
    used_kb = (total_kb >= used_diff) ? total_kb - used_diff : total_kb - free_kb
    used_kb += shmem_kb
    print human(used_kb) "•" human(total_kb)
}
' /proc/meminfo
