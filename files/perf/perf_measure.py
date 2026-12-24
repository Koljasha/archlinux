#!/usr/bin/env python3
"""Read-only measurement harness for before/after comparison of system tweaks.

Commands:
    perf_measure.py snapshot --label NAME
    perf_measure.py bench --label NAME
    perf_measure.py all --label NAME

Results: <script dir>/perf-<label>.json and <script dir>/perf-<label>.txt
(keep the scripts in a work directory on the real HDD, e.g. ~/tmp/perf).
The benchmark runs only hdd_write_fdatasync and hdd_read_under_write; temp
files are created/removed in the script's work directory on the real HDD;
no configs or services are modified.
Drop caches (/proc/sys/vm/drop_caches) is done only when running as root and
before each benchmark write/read round. Progress is printed to stdout as it happens.
"""

import argparse
import hashlib
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

from perf_bench import collect_benchmark, log

OUT_DIR = Path(__file__).resolve().parent
LABEL_RE = re.compile(r"^[A-Za-z0-9._-]+$")
DISK_NAME_RE = re.compile(r"^(?:sd[a-z]|vd[a-z]|xvd[a-z]|nvme[0-9]+n[0-9]+|mmcblk[0-9]+)$")
ATA_NAME_RE = re.compile(r"^(?:sd|hd)[a-z]$")
QUEUE_KEYS = ("scheduler", "rotational", "read_ahead_kb", "nr_requests")
BDI_KEYS = ("strict_limit", "max_bytes", "max_ratio", "max_ratio_fine")
ROOT_ONLY = []
PSI_PATH = "/proc/pressure/io"


# --------------------------------------------------------------------------- #
# Low-level helpers
# --------------------------------------------------------------------------- #


def read_text(path, root_only=False):
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as fh:
            return fh.read().strip()
    except OSError:
        if root_only and os.geteuid() != 0:
            note = f"{path} (root-only / unavailable)"
            if note not in ROOT_ONLY:
                ROOT_ONLY.append(note)
        return None


def run_cmd(args, timeout=30):
    try:
        res = subprocess.run(
            args,
            capture_output=True,
            check=False,
            text=True,
            errors="replace",
            timeout=timeout,
        )
        return {
            "rc": res.returncode,
            "out": res.stdout.strip(),
            "err": res.stderr.strip(),
        }
    except (OSError, subprocess.TimeoutExpired) as exc:
        return {"rc": -1, "out": "", "err": str(exc)}


def cmd_out(res):
    """Return stdout for success/expected status, explicit error/timeout marker otherwise."""
    if res["rc"] == 0 or (res["out"] and not res["err"]):
        return res["out"] or None
    detail = (res["err"] or "no stderr").strip().splitlines()[0][:300]
    if "timed out" in detail.lower():
        return f"timeout: {detail}"
    return f"error: rc={res['rc']}: {detail}"


def first_line(text):
    if not text:
        return None
    return text.splitlines()[0].strip()


def parse_psi(text):
    result = {}
    if not text:
        return result
    for line in text.splitlines():
        match = re.match(r"^(some|full)\s+(.*)$", line.strip())
        if not match:
            continue
        vals = {}
        for key, val in re.findall(r"(avg10|avg60|avg300|total)=([0-9.]+)", match.group(2)):
            vals[key] = float(val)
        result[match.group(1)] = vals
    return result


def parse_hdparm(text, key):
    if not text:
        return None
    for line in text.splitlines():
        if key.lower() in line.lower():
            return line.strip()
    return None


def sha256_short(path):
    try:
        digest = hashlib.sha256(Path(path).read_bytes()).hexdigest()[:16]
        return digest
    except OSError:
        return None


def findmnt_target(mountpoint):
    cmd = ["findmnt", "--noheadings", "-o", "TARGET,SOURCE,FSTYPE,OPTIONS", "--target", mountpoint]
    res = run_cmd(cmd, timeout=10)
    if res["rc"] != 0 or not res["out"]:
        return cmd_out(res) or "error: empty findmnt output"
    line = res["out"].splitlines()[0]
    cols = line.split(None, 3)
    if len(cols) < 4:
        return line
    return {"target": cols[0], "source": cols[1], "fstype": cols[2], "options": cols[3]}


def collect_mounts():
    """Collect findmnt info for existing known mountpoints and the work dir."""
    mounts = {}
    for mp in ("/", "/home", "/boot/efi", str(OUT_DIR)):
        if not Path(mp).exists():
            continue
        info = findmnt_target(mp)
        if isinstance(info, dict):
            mounts[mp] = info
    return mounts


def discover_disks():
    """Return sorted whole-disk names under /sys/block (no loop/ram/partitions)."""
    sys_block = Path("/sys/block")
    if not sys_block.is_dir():
        return []
    return sorted(entry.name for entry in sys_block.iterdir() if DISK_NAME_RE.match(entry.name))


def is_ata_disk(disk):
    """Detect ATA/SATA disks via udevadm, falling back to sd*/hd* names if unavailable."""
    udevadm = shutil.which("udevadm")
    if udevadm:
        res = run_cmd([udevadm, "info", "--query=property", f"--name=/dev/{disk}"], 10)
        if res["rc"] == 0:
            return any(line.strip() == "ID_BUS=ata" for line in res["out"].splitlines())
    return bool(ATA_NAME_RE.match(disk))


def collect_disk(disk, is_root):
    """Collect sysfs queue/bdi attributes, model and (for ATA as root) hdparm data."""
    base = Path("/sys/block") / disk
    info = {
        "model": next(
            (
                val.strip()
                for attr in ("device/model", "device/name")
                if (val := read_text(str(base / attr)))
            ),
            None,
        ),
        "size_sectors": read_text(str(base / "size")),
        "queue": {k: read_text(str(base / "queue" / k)) for k in QUEUE_KEYS},
        "bdi": {k: val for k in BDI_KEYS if (val := read_text(str(base / "bdi" / k))) is not None},
        "hdparm": {},
    }
    if is_root and is_ata_disk(disk):
        hdparm = {}
        for flag in ("-B", "-C"):
            hdparm[flag] = cmd_out(run_cmd(["hdparm", flag, f"/dev/{disk}"], 15))
        apm_out = cmd_out(run_cmd(["hdparm", "-I", f"/dev/{disk}"], 20))
        hdparm["apm_info"] = (
            apm_out
            if apm_out and apm_out.startswith(("error:", "timeout:"))
            else parse_hdparm(apm_out, "APM")
        )
        info["hdparm"] = hdparm
    return info


# --------------------------------------------------------------------------- #
# Snapshot
# --------------------------------------------------------------------------- #


def collect_snapshot(emit=None):
    snap = {}
    note = emit or (lambda _msg: None)
    is_root = os.geteuid() == 0
    ROOT_ONLY.clear()

    # Identity
    os_release = read_text("/etc/os-release")
    distro = None
    if os_release:
        for line in os_release.splitlines():
            if line.startswith("PRETTY_NAME="):
                distro = line.split("=", 1)[1].strip().strip('"')
                break
    cpu_model = None
    cpuinfo = read_text("/proc/cpuinfo")
    if cpuinfo:
        for line in cpuinfo.splitlines():
            if line.startswith("model name"):
                cpu_model = line.split(":", 1)[1].strip()
                break
    uptime_raw = read_text("/proc/uptime")
    uptime_s = None
    if uptime_raw:
        try:
            uptime_s = round(float(uptime_raw.split()[0]), 1)
        except (ValueError, IndexError):
            pass
    snap["identity"] = {
        "timestamp": datetime.now().astimezone().isoformat(timespec="seconds"),
        "uptime_seconds": uptime_s,
        "uptime_human": first_line(cmd_out(run_cmd(["uptime", "-p"], 10))),
        "loadavg": read_text("/proc/loadavg"),
        "free_m": cmd_out(run_cmd(["free", "-m"], 10)),
        "uname_r": first_line(cmd_out(run_cmd(["uname", "-r"], 10))),
        "cpu_model": cpu_model,
        "cmdline": read_text("/proc/cmdline"),
        "distro": distro,
        "session": {
            "XDG_SESSION_TYPE": os.environ.get("XDG_SESSION_TYPE"),
            "XDG_CURRENT_DESKTOP": os.environ.get("XDG_CURRENT_DESKTOP"),
            "DESKTOP_SESSION": os.environ.get("DESKTOP_SESSION"),
        },
    }

    note("    система, память и PSI...")

    # Swap / memory sysctls and zswap
    vm_keys = [
        "swappiness",
        "vfs_cache_pressure",
        "dirty_ratio",
        "dirty_background_ratio",
        "dirty_expire_centisecs",
        "dirty_writeback_centisecs",
        "page-cluster",
        "min_free_kbytes",
    ]
    vm = {k: read_text(f"/proc/sys/vm/{k}") for k in vm_keys}
    zswap_params = {}
    for key in (
        "enabled",
        "compressor",
        "max_pool_percent",
        "accept_threshold_percent",
        "shrinker_enabled",
    ):
        zswap_params[key] = read_text(f"/sys/module/zswap/parameters/{key}")
    debug_zswap = read_text("/sys/kernel/debug/zswap", root_only=True)
    if debug_zswap is None and is_root:
        root_note = "/sys/kernel/debug/zswap (missing or unreadable as root; debugfs not mounted?)"
        if root_note not in ROOT_ONLY:
            ROOT_ONLY.append(root_note)
    zswap_debug = {"raw": debug_zswap}
    if debug_zswap:
        for field in ("stored_pages", "pool_total_size", "written_back_pages", "same_filled_pages"):
            match = re.search(rf"^{field}:\s*(\d+)", debug_zswap, re.MULTILINE)
            if match:
                zswap_debug[field] = int(match.group(1))
    snap["swap_memory"] = {
        "swapon_show": cmd_out(run_cmd(["swapon", "--show"], 10)),
        "proc_swaps": read_text("/proc/swaps"),
        "vm": vm,
        "zswap_params": zswap_params,
        "zswap_debug": zswap_debug,
    }

    # PSI at snapshot time
    snap["psi"] = {
        name: parse_psi(read_text(f"/proc/pressure/{name}")) for name in ("cpu", "io", "memory")
    }
    snap["psi_raw"] = {
        name: read_text(f"/proc/pressure/{name}") for name in ("cpu", "io", "memory")
    }

    # Mounts
    snap["mounts"] = collect_mounts()

    note("    диски и точка монтирования...")

    # Disk / block layer
    disks = discover_disks()
    snap["disk"] = {
        "disks": {disk: collect_disk(disk, is_root) for disk in disks},
        "scsi_link_power_management_policy": {
            str(path): read_text(str(path))
            for path in sorted(
                Path("/sys/class/scsi_host").glob("host*/link_power_management_policy")
            )
        },
    }
    if not is_root and disks:
        ROOT_ONLY.append("hdparm -B/-C/-I /dev/<disks> (root-only)")

    # Journald
    jconf = cmd_out(run_cmd(["systemd-analyze", "cat-config", "systemd/journald.conf"], 20)) or ""
    if jconf.startswith(("timeout:", "error:")):
        jd_matches = [jconf]
    else:
        jd_matches = [line.strip() for line in jconf.splitlines() if "SystemMaxUse" in line]
    journald_d = Path("/etc/systemd/journald.conf.d")
    snap["journald"] = {
        "disk_usage": first_line(cmd_out(run_cmd(["journalctl", "--disk-usage"], 20))),
        "system_max_use_lines": jd_matches,
        "conf_d_listing": sorted(p.name for p in journald_d.iterdir())
        if journald_d.is_dir()
        else None,
    }

    note("    журнал, загрузка и сервисы...")

    # Boot (current boot only)
    blame = (cmd_out(run_cmd(["systemd-analyze", "blame"], 25)) or "").splitlines()[:15]
    snap["boot"] = {
        "time": cmd_out(run_cmd(["systemd-analyze", "time"], 25)),
        "blame_top15": "\n".join(blame),
        "critical_chain": cmd_out(run_cmd(["systemd-analyze", "critical-chain"], 25)),
    }

    # Services
    services = [
        "docker.service",
        "docker.socket",
        "NetworkManager-wait-online.service",
        "earlyoom.service",
        "fstrim.timer",
        "man-db.timer",
    ]
    snap["services"] = {}
    for svc in services:
        snap["services"][svc] = {
            "active": first_line(cmd_out(run_cmd(["systemctl", "is-active", svc], 10))),
            "enabled": first_line(cmd_out(run_cmd(["systemctl", "is-enabled", svc], 10))),
        }

    # Config presence (+ short hash to spot between-run changes)
    config_paths = [
        "/etc/sysctl.d/99-performance.conf",
        "/etc/udev/rules.d/50-sata.rules",
        "/etc/udev/rules.d/60-ioschedulers.rules",
        "/etc/udev/rules.d/61-writeback-limits.rules",
        "/etc/udev/rules.d/69-hdparm.rules",
    ]
    snap["config_files"] = {
        p: {"present": Path(p).exists(), "sha256_16": sha256_short(p) if Path(p).exists() else None}
        for p in config_paths
    }

    snap["root_only_skipped"] = list(ROOT_ONLY)
    return snap


# --------------------------------------------------------------------------- #
# Output
# --------------------------------------------------------------------------- #


def fmt_stats(obj):
    if not obj:
        return "n/a"
    p95 = f" p95={obj['p95']}" if "p95" in obj else ""
    return (
        f"n={obj['n']} min={obj['min']} median={obj['median']}{p95} "
        f"mean={obj['mean']} max={obj['max']}"
    )


def shorten(text, limit=400):
    if text is None:
        return "n/a"
    text = str(text).strip()
    return text if len(text) <= limit else text[:limit] + " ...[truncated]"


def render_text(data):
    out = []
    add = out.append
    add(f"=== perf measurement: {data['label']} ===")
    add(f"timestamp: {data['timestamp']}  updated: {data.get('updated', data['timestamp'])}")
    add(f"privileged (root): {data['privileged']}")
    if data.get("root_only_skipped"):
        add("root-only skipped: " + "; ".join(data["root_only_skipped"]))

    snap = data.get("snapshot")
    if snap:
        ident = snap["identity"]
        add("")
        add("--- Identity ---")
        for key in (
            "timestamp",
            "uptime_human",
            "uptime_seconds",
            "loadavg",
            "uname_r",
            "cpu_model",
            "distro",
        ):
            add(f"  {key}: {shorten(ident.get(key), 200)}")
        add(f"  session: {ident.get('session')}")
        add("  cmdline: " + shorten(ident.get("cmdline"), 300))
        add("  free -m:")
        for line in (ident.get("free_m") or "n/a").splitlines():
            add("    " + line)

        sm = snap["swap_memory"]
        add("")
        add("--- Swap / Memory ---")
        add("  swapon --show:\n" + shorten(sm["swapon_show"], 400))
        add("  /proc/swaps:\n" + shorten(sm["proc_swaps"], 400))
        add("  vm sysctls: " + ", ".join(f"{k}={v}" for k, v in sm["vm"].items()))
        add("  zswap params: " + ", ".join(f"{k}={v}" for k, v in sm["zswap_params"].items()))
        zdbg = sm["zswap_debug"]
        if zdbg.get("raw") is not None:
            add("  /sys/kernel/debug/zswap:")
            for line in zdbg["raw"].splitlines():
                add("    " + line)

        add("")
        add("--- PSI (at snapshot) ---")
        for name, raw in snap["psi_raw"].items():
            add(f"  {name}: {shorten(raw, 300)}")

        add("")
        add("--- Mounts ---")
        for mp, info in snap["mounts"].items():
            add(f"  {mp}: {info}")

        d = snap["disk"]
        add("")
        for disk, info in d["disks"].items():
            add(f"--- Disk /dev/{disk} ---")
            add(f"  model: {shorten(info.get('model'), 200)}")
            if info.get("size_sectors") is not None:
                add(f"  size_sectors: {info['size_sectors']}")
            add("  queue: " + ", ".join(f"{k}={v}" for k, v in info["queue"].items()))
            add("  bdi: " + ", ".join(f"{k}={v}" for k, v in info["bdi"].items()))
            for flag, val in info["hdparm"].items():
                add(f"  hdparm {flag}: {shorten(val, 200)}")
            add("")
        add("  scsi LPM: " + str(d["scsi_link_power_management_policy"]))

        j = snap["journald"]
        add("")
        add("--- Journald ---")
        add(f"  disk_usage: {j['disk_usage']}")
        add(f"  SystemMaxUse lines: {j['system_max_use_lines']}")
        add(f"  journald.conf.d: {j['conf_d_listing']}")

        b = snap["boot"]
        add("")
        add("--- Boot (current boot) ---")
        add("  time:\n" + shorten(b["time"], 500))
        add("  blame top15:\n" + shorten(b["blame_top15"], 800))
        add("  critical-chain:\n" + shorten(b["critical_chain"], 1200))

        add("")
        add("--- Services ---")
        for svc, val in snap["services"].items():
            add(f"  {svc}: active={val['active']} enabled={val['enabled']}")

        add("")
        add("--- Config files ---")
        for path, val in snap["config_files"].items():
            add(f"  {path}: present={val['present']} sha256_16={val['sha256_16']}")

    bench = data.get("benchmark")
    if bench:
        add("")
        add("--- HDD benchmark (work dir) ---")
        add(f"  timestamp: {bench['timestamp']}  root: {bench['root']}")
        add(f"  Device: {bench.get('hdd_device', 'unknown')}")
        add(f"  dir: {bench.get('hdd_dir')}  mount: {bench.get('hdd_mount')}")
        add(
            f"  free: {bench.get('hdd_free_bytes', 0) / 1024**3:.2f} GiB "
            f"required: {bench.get('hdd_required_bytes', 0) / 1024**3:.2f} GiB"
        )
        if bench.get("fs_note"):
            add("  NOTE: " + bench["fs_note"])
        add("  cache note: " + str(bench.get("hdd_cache_note")))
        add(f"  drop_caches: {sorted(set(bench.get('drop_caches', [])))}")
        hw = bench.get("hdd_write_fdatasync")
        if hw:
            add("")
            add(
                f"  hdd_write_fdatasync: {hw['size_mib']} MiB x{hw['runs_requested']} "
                f"[{hw.get('medium', 'unknown')}] buffered + fdatasync:"
            )
            for r in hw["rounds"]:
                psi = r["psi_io"]
                wb = r.get("vmstat_writeback", {})
                dirty = wb.get("nr_dirty")
                wback = wb.get("nr_writeback")
                add(
                    f"    run {r['run']}: {r['seconds']} s ({r['mib_per_s']} MiB/s) "
                    f"write={r['write_seconds']} s fdatasync={r['fdatasync_seconds']} s "
                    f"psi_some_avg10_max={psi.get('some_avg10_max')} "
                    f"psi_some_avg60_max={psi.get('some_avg60_max')} "
                    f"psi_full_avg10_max={psi.get('full_avg10_max')} "
                    f"psi_some_us_per_s={psi.get('some_us_per_s')} "
                    f"psi_full_us_per_s={psi.get('full_us_per_s')} "
                    f"vmstat nr_dirty_delta={dirty['delta'] if dirty else None} "
                    f"nr_writeback_delta={wback['delta'] if wback else None}"
                )
            add("    seconds:      " + fmt_stats(hw["seconds"]))
            add("    write s:      " + fmt_stats(hw["write_seconds"]))
            add("    fdatasync s:  " + fmt_stats(hw["fdatasync_seconds"]))
            add("    MiB/s:        " + fmt_stats(hw["mib_per_s"]))
        hr = bench.get("hdd_read_under_write")
        if hr:
            add("")
            add(
                f"  hdd_read_under_write: {hr['probe_read_mib']} MiB O_DIRECT reads "
                f"[{hr.get('medium', 'unknown')}] "
                f"(direct={hr['direct']}, probe={hr['probe_size_mib']} MiB, "
                f"{hr['samples_per_run']} samples/run @ {hr['sample_interval_s']} s):"
            )
            add("    cache: " + str(hr.get("cache_flush")))
            add("    idle s:   " + fmt_stats(hr.get("idle_probe_seconds")))
            for r in hr["runs"]:
                psi = r["psi_io"]
                add(
                    f"    run {r['run']}: count={r['count']} "
                    f"median_s={r['median_s']} p95_s={r['p95_s']} max_s={r['max_s']} "
                    f"active_samples={r['active_samples']} "
                    f"write_rounds={r['write_rounds_during_probes']} "
                    f"write_partial_rounds={r.get('write_partial_rounds', 0)} "
                    f"write_mib={r['write_mib_during_run']} "
                    f"psi_some_avg10_max={psi.get('some_avg10_max')} "
                    f"psi_some_us_per_s={psi.get('some_us_per_s')}"
                )
            add("    overall s: " + fmt_stats(hr.get("overall")))
            add(
                f"    median loaded/idle ratio: {hr.get('median_ratio_loaded_to_idle')} "
                f"p95/idle ratio: {hr.get('p95_ratio_loaded_to_idle')}"
            )
    return "\n".join(out) + "\n"


def load_existing(label):
    path = OUT_DIR / f"perf-{label}.json"
    if path.exists():
        try:
            obj = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(obj, dict) and obj.get("label") == label:
                return obj
        except (OSError, ValueError):
            pass
    return None


def save_results(data):
    now = datetime.now().astimezone().isoformat(timespec="seconds")
    data["updated"] = now
    data["root_only_skipped"] = sorted(
        set(
            list(data.get("root_only_skipped", []))
            + (data.get("snapshot") or {}).get("root_only_skipped", [])
            + (data.get("benchmark") or {}).get("root_only_skipped", [])
        )
    )
    json_path = OUT_DIR / f"perf-{data['label']}.json"
    txt_path = OUT_DIR / f"perf-{data['label']}.txt"
    json_path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    txt_path.write_text(render_text(data), encoding="utf-8")
    return json_path, txt_path


def main():
    started = time.monotonic()
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("mode", choices=("snapshot", "bench", "all"))
    parser.add_argument(
        "--label", required=True, help="result label (alphanumeric, dot, dash, underscore)"
    )
    parser.add_argument("--size-mib", type=int, default=1024, help="ignored (legacy compatibility)")
    parser.add_argument("--runs", type=int, default=3, help="ignored (legacy compatibility)")
    parser.add_argument(
        "--hdd-size-mib", type=int, default=768, help="HDD write workload in MiB (default 768)"
    )
    parser.add_argument(
        "--hdd-runs", type=int, default=3, help="number of HDD benchmark runs (default 3)"
    )
    parser.add_argument(
        "--allow-tmpfs",
        action="store_true",
        help="allow benchmarking if the script's work dir is on tmpfs (not recommended)",
    )
    args = parser.parse_args()

    if not LABEL_RE.match(args.label):
        parser.error("--label must match [A-Za-z0-9._-]+")
    if args.hdd_size_mib < 16 or args.hdd_runs < 1:
        parser.error("--hdd-size-mib >= 16 and --hdd-runs >= 1 required")

    def sig_handler(signum, _frame):
        raise SystemExit(130)

    signal.signal(signal.SIGINT, sig_handler)
    signal.signal(signal.SIGTERM, sig_handler)

    total_steps = (
        1
        + (1 if args.mode in ("snapshot", "all") else 0)
        + (2 if args.mode in ("bench", "all") else 0)
    )
    step = 0

    def phase(title):
        nonlocal step
        step += 1
        log(f"[{step}/{total_steps}] {title}...")

    def done(seconds=None):
        log(f"    готово ({seconds:.1f} с)" if seconds is not None else "    готово")

    try:
        OUT_DIR.mkdir(parents=True, exist_ok=True)
        now = datetime.now().astimezone().isoformat(timespec="seconds")
        data = load_existing(args.label) or {
            "label": args.label,
            "timestamp": now,
            "privileged": os.geteuid() == 0,
            "snapshot": None,
            "benchmark": None,
        }
        data["timestamp"] = now
        data["privileged"] = os.geteuid() == 0
        data["root_only_skipped"] = []

        if args.mode in ("snapshot", "all"):
            phase("Снимок состояния")
            t0 = time.monotonic()
            data["snapshot"] = collect_snapshot(log)
            done(time.monotonic() - t0)
        if args.mode in ("bench", "all"):
            bench_res = collect_benchmark(
                hdd_size_mib=args.hdd_size_mib,
                hdd_runs=args.hdd_runs,
                root_only=data["root_only_skipped"],
                allow_tmpfs=args.allow_tmpfs,
                phase=phase,
                emit=log,
            )
            data["benchmark"] = bench_res
            note = bench_res.get("fs_note", "")
            if isinstance(note, str) and note.startswith("WARNING:"):
                log(note)

        phase("Сохранение результатов")
        t0 = time.monotonic()
        json_path, txt_path = save_results(data)
        done(time.monotonic() - t0)
        log(f"Готово за {time.monotonic() - started:.1f} с: {json_path}, {txt_path}")
        return 0
    except SystemExit as exc:
        if exc.code == 130:
            log("Прервано (SIGINT/SIGTERM); временные файлы удалены.")
            return 130
        raise
    except (RuntimeError, OSError) as exc:
        log(f"ОШИБКА: {exc}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
