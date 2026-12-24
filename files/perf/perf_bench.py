#!/usr/bin/env python3
"""HDD benchmark workload for perf_measure.py: plain stdlib, read-only except temp files.

Two workloads run in the script's work directory, expected to be on the real
HDD (keep the script directory in a work directory on the real HDD, e.g. ~/tmp/perf):
  * hdd_write_fdatasync: buffered 1 MiB writes + fdatasync;
  * hdd_read_under_write: 4 MiB O_DIRECT probe reads under buffered writes.
No configs or services are modified. drop_caches is invoked only when running
as root, before each benchmark write/read round.
"""

import ctypes
import math
import os
import random
import re
import signal
import statistics
import subprocess
import threading
import time
from datetime import datetime
from pathlib import Path

WORK_DIR = Path(__file__).resolve().parent
PSI_PATH = "/proc/pressure/io"
VMSTAT_PATH = "/proc/vmstat"
HDD_MIN_FREE_BYTES = 3 * 1024**3
HDD_PROBE_MIB = 64
PROBE_READ_MIB = 4
PROBE_SAMPLES = 20
PROBE_INTERVAL_S = 0.2
CHUNK_BYTES = 1024**2
VMSTAT_WB_KEYS = (
    "nr_dirty",
    "nr_writeback",
    "nr_unstable",
    "nr_dirty_threshold",
    "nr_dirty_background_threshold",
)


def log(msg):
    """Print progress immediately, never buffered behind the final result."""
    print(msg, flush=True)


def plural_runs(n):
    mod10, mod100 = n % 10, n % 100
    if mod10 == 1 and mod100 != 11:
        return "прогон"
    if 2 <= mod10 <= 4 and not 12 <= mod100 <= 14:
        return "прогона"
    return "прогонов"


def read_text(path):
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as fh:
            return fh.read().strip()
    except OSError:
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
        return {"rc": res.returncode, "out": res.stdout.strip(), "err": res.stderr.strip()}
    except (OSError, subprocess.TimeoutExpired) as exc:
        return {"rc": -1, "out": "", "err": str(exc)}


def fs_info(path):
    """Return mount device/fstype for path and whether it is tmpfs/RAM (fail closed)."""
    res = run_cmd(
        ["findmnt", "--noheadings", "-o", "SOURCE,FSTYPE,OPTIONS", "--target", str(path)], 10
    )
    if res["rc"] != 0:
        raise RuntimeError(
            f"findmnt failed for {path}: rc={res['rc']}, {res['err'] or 'no stderr'}"
        )
    cols = res["out"].split(None, 2) if res["out"] else []
    if len(cols) < 2 or not cols[0] or not cols[1]:
        raise RuntimeError(
            f"cannot determine device/fstype for {path}: findmnt output={res['out']!r}"
        )
    source, fstype = cols[0], cols[1]
    options = cols[2] if len(cols) >= 3 else None
    is_tmpfs = fstype.lower() in ("tmpfs", "ramfs") or source.startswith("tmpfs")
    return {
        "device": source,
        "source": source,
        "fstype": fstype,
        "options": options,
        "is_tmpfs": is_tmpfs,
    }


def parse_psi(text):
    result = {}
    if not text:
        return result
    for line in text.splitlines():
        match = re.match(r"^(some|full)\s+(.*)$", line.strip())
        if not match:
            continue
        result[match.group(1)] = {
            k: float(v)
            for k, v in re.findall(r"(avg10|avg60|avg300|total)=([0-9.]+)", match.group(2))
        }
    return result


def stats(values):
    if not values:
        return None
    ordered = sorted(values)
    p95_idx = max(0, math.ceil(0.95 * len(ordered)) - 1)
    return {
        "n": len(values),
        "min": round(min(values), 4),
        "mean": round(statistics.mean(values), 4),
        "median": round(statistics.median(values), 4),
        "p95": round(ordered[p95_idx], 4),
        "max": round(max(values), 4),
        "stdev": round(statistics.stdev(values), 4) if len(values) > 1 else 0.0,
    }


class PsiSampler(threading.Thread):
    def __init__(self, interval=0.2, path=PSI_PATH):
        super().__init__(daemon=True)
        self.interval = interval
        self.path = path
        self.stop_evt = threading.Event()
        self.samples = []
        self.t0 = 0.0

    def run(self):
        self.t0 = time.monotonic()
        while not self.stop_evt.is_set():
            try:
                with open(self.path, "r", encoding="utf-8") as fh:
                    parsed = parse_psi(fh.read())
                if parsed:
                    sample = {"t": round(time.monotonic() - self.t0, 3)}
                    for line in ("some", "full"):
                        vals = parsed.get(line, {})
                        for key in ("avg10", "avg60", "avg300", "total"):
                            sample[f"{line}_{key}"] = vals.get(key)
                    self.samples.append(sample)
            except OSError:
                pass
            self.stop_evt.wait(self.interval)

    def stop(self):
        self.stop_evt.set()
        self.join(timeout=2.0)
        return self.summary()

    def summary(self):
        if not self.samples:
            return {"samples": 0}
        duration = max(self.samples[-1]["t"], 1e-3)
        out = {"samples": len(self.samples), "duration_s": round(duration, 3)}
        for line in ("some", "full"):
            for key in ("avg10", "avg60", "avg300"):
                avgs = [s[f"{line}_{key}"] for s in self.samples if s[f"{line}_{key}"] is not None]
                if avgs:
                    out[f"{line}_{key}_max"] = round(max(avgs), 2)
                    out[f"{line}_{key}_mean"] = round(statistics.mean(avgs), 2)
            totals = [s[f"{line}_total"] for s in self.samples if s[f"{line}_total"] is not None]
            if len(totals) >= 2:
                delta = totals[-1] - totals[0]
                out[f"{line}_total_delta_us"] = round(delta, 1)
                out[f"{line}_us_per_s"] = round(delta / duration, 1)
        return out


def read_vmstat():
    text = read_text(VMSTAT_PATH)
    result = {}
    if not text:
        return result
    for line in text.splitlines():
        key, _, val = line.partition(" ")
        if key in VMSTAT_WB_KEYS or key.startswith("writeback"):
            try:
                result[key] = int(val)
            except ValueError:
                pass
    return result


def vmstat_delta(before, after):
    return {
        key: {
            "before": before[key],
            "after": after[key],
            "delta": after[key] - before[key],
        }
        for key in sorted(set(before) & set(after))
    }


def psi_aggregate(rounds, key):
    return stats([r["psi_io"].get(key) for r in rounds if r["psi_io"].get(key) is not None])


def drop_caches():
    if os.geteuid() != 0:
        return "skipped (non-root)"
    try:
        with open("/proc/sys/vm/drop_caches", "w", encoding="utf-8") as fh:
            fh.write("3\n")
        time.sleep(0.15)
        return "done"
    except OSError as exc:
        return f"failed: {exc}"


def flush_and_drop_caches(drop_state, emit=None):
    if os.geteuid() != 0:
        return
    if emit:
        emit("    sync + drop_caches...")
    sync_res = run_cmd(["sync"], timeout=120)
    if sync_res["rc"] != 0:
        reason = sync_res["err"] or f"rc={sync_res['rc']}"
        prefix = "timeout: sync" if "timed out" in reason.lower() else "failed: sync"
        drop_state.append(f"{prefix}: {reason}")
        return
    drop_state.append(drop_caches())


def fdatasync_fd(fd):
    sync_fn = getattr(os, "fdatasync", os.fsync)
    sync_fn(fd)


def buffered_write_fdatasync(path, size_mib, stop_evt=None):
    """Buffered 1 MiB sequential chunk writes followed by fdatasync."""
    chunk = b"\x00" * CHUNK_BYTES
    target = size_mib * 1024**2
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    try:
        written = 0
        while written < target:
            if stop_evt is not None and stop_evt.is_set():
                break
            size = min(CHUNK_BYTES, target - written)
            view = memoryview(chunk if size == CHUNK_BYTES else chunk[:size])
            while view:
                n = os.write(fd, view)
                view = view[n:]
            written += size
        sync_s = 0.0
        if written == target:
            t0 = time.monotonic()
            fdatasync_fd(fd)
            sync_s = time.monotonic() - t0
        return written, sync_s
    finally:
        os.close(fd)


def run_hdd_write_fdatasync(bench_path, size_mib, runs, drop_state, emit=None):
    emit = emit or log
    rounds = []
    for idx in range(1, runs + 1):
        emit(f"    запись {idx}/{runs}: старт ({size_mib} MiB)...")
        round_t0 = time.monotonic()
        flush_and_drop_caches(drop_state, emit)
        vm_before = read_vmstat()
        sampler = PsiSampler()
        sampler.start()
        t0 = time.monotonic()
        try:
            written, sync_s = buffered_write_fdatasync(bench_path, size_mib)
            elapsed = time.monotonic() - t0
        finally:
            psi = sampler.stop()
        vm_after = read_vmstat()
        size_written = written / 1024**2
        mib_per_s = round(size_written / elapsed, 2) if elapsed > 0 else None
        rounds.append(
            {
                "run": idx,
                "size_mib": round(size_written, 2),
                "seconds": round(elapsed, 3),
                "write_seconds": round(elapsed - sync_s, 3),
                "fdatasync_seconds": round(sync_s, 3),
                "mib_per_s": mib_per_s,
                "psi_io": psi,
                "vmstat_writeback": vmstat_delta(vm_before, vm_after),
            }
        )
        speed = f"{mib_per_s} MiB/s" if mib_per_s is not None else "n/a"
        emit(
            f"    запись {idx}/{runs}: {elapsed:.1f} с ({speed}), "
            f"запись {elapsed - sync_s:.1f} с, fdatasync {sync_s:.1f} с "
            f"[этап {time.monotonic() - round_t0:.1f} с]"
        )
        try:
            os.unlink(bench_path)
        except FileNotFoundError:
            pass
    return rounds


class AlignedBuffer:
    """4096-byte aligned buffer required for O_DIRECT reads."""

    def __init__(self, size, alignment=4096):
        self.libc = ctypes.CDLL(None)
        self.libc.posix_memalign.argtypes = [
            ctypes.POINTER(ctypes.c_void_p),
            ctypes.c_size_t,
            ctypes.c_size_t,
        ]
        self.libc.posix_memalign.restype = ctypes.c_int
        self.libc.free.argtypes = [ctypes.c_void_p]
        self.ptr = ctypes.c_void_p()
        rc = self.libc.posix_memalign(ctypes.byref(self.ptr), alignment, size)
        if rc != 0 or not self.ptr.value:
            raise MemoryError(f"posix_memalign failed (rc={rc})")
        self.buf = (ctypes.c_char * size).from_address(self.ptr.value)

    def close(self):
        if self.ptr.value:
            self.libc.free(self.ptr)
            self.ptr.value = None


def create_probe_file(path, size_mib):
    chunk = b"\x00" * CHUNK_BYTES
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "wb") as fh:
        fh.writelines([chunk] * size_mib)
        fh.flush()
        fdatasync_fd(fh.fileno())


def probe_once(fd, buf, offset):
    t0 = time.monotonic()
    n = os.preadv(fd, [buf], offset)
    elapsed = time.monotonic() - t0
    if n != len(buf):
        raise OSError(f"short probe read: {n} != {len(buf)} bytes")
    return elapsed


def open_direct_probe(path):
    aligned = AlignedBuffer(PROBE_READ_MIB * 1024**2)
    fd = None
    try:
        for flags in (
            os.O_RDONLY | os.O_DIRECT | os.O_CLOEXEC,
            os.O_RDONLY | os.O_CLOEXEC,
        ):
            try:
                fd = os.open(path, flags)
            except OSError:
                continue
            direct = bool(flags & os.O_DIRECT)
            try:
                probe_once(fd, aligned.buf, 0)
                return fd, direct, aligned
            except OSError:
                os.close(fd)
                fd = None
        raise RuntimeError("cannot read probe file (O_DIRECT or buffered)")
    except Exception:
        aligned.close()
        if fd is not None:
            os.close(fd)
        raise


def run_hdd_read_under_write(bench_path, probe_path, size_mib, runs, drop_state, medium, emit=None):
    """4 MiB O_DIRECT probe latency while buffered writes run on the real HDD."""
    emit = emit or log
    probe_bytes = PROBE_READ_MIB * 1024**2
    offsets = [i * probe_bytes for i in range(HDD_PROBE_MIB // PROBE_READ_MIB)]
    result = {
        "medium": medium,
        "probe_size_mib": HDD_PROBE_MIB,
        "probe_read_mib": PROBE_READ_MIB,
        "samples_per_run": PROBE_SAMPLES,
        "sample_interval_s": PROBE_INTERVAL_S,
        "cache_flush": (
            "root: sync + drop_caches before each run; non-root: O_DIRECT + posix_fadvise(DONTNEED)"
        ),
        "runs": [],
    }
    fd, direct, aligned = open_direct_probe(probe_path)
    result["direct"] = direct
    all_latencies = []
    try:
        emit("    холостой зонд: 10×4 MiB O_DIRECT...")
        flush_and_drop_caches(drop_state, emit)
        os.posix_fadvise(fd, 0, 0, os.POSIX_FADV_DONTNEED)
        idle = []
        for off in random.Random(42).sample(offsets, min(10, len(offsets))):
            idle.append(probe_once(fd, aligned.buf, off))
            time.sleep(PROBE_INTERVAL_S)
        idle_st = stats(idle)
        result["idle_probe_seconds"] = idle_st
        if idle_st:
            emit(f"    холостой зонд: медиана {idle_st['median']} с p95 {idle_st['p95']} с")

        for run_idx in range(1, runs + 1):
            emit(f"    прогон {run_idx}/{runs}: старт (нагрузка {size_mib} MiB buffered write)...")
            run_t0 = time.monotonic()
            flush_and_drop_caches(drop_state, emit)
            os.posix_fadvise(fd, 0, 0, os.POSIX_FADV_DONTNEED)
            stop_evt = threading.Event()
            started_evt = threading.Event()
            rounds_done = [0]
            partial_rounds = [0]
            bytes_written = [0]
            writer_errors = []
            target_bytes = size_mib * 1024**2

            def background_write(
                stop_evt=stop_evt,
                started_evt=started_evt,
                bytes_written=bytes_written,
                rounds_done=rounds_done,
                partial_rounds=partial_rounds,
                writer_errors=writer_errors,
                target_bytes=target_bytes,
            ):
                try:
                    while not stop_evt.is_set():
                        started_evt.set()
                        written, _ = buffered_write_fdatasync(bench_path, size_mib, stop_evt)
                        bytes_written[0] += written
                        if written == target_bytes:
                            rounds_done[0] += 1
                        else:
                            partial_rounds[0] += 1
                except Exception as exc:  # noqa: BLE001 - surface any writer failure to main
                    writer_errors.append(exc)
                    stop_evt.set()

            worker = threading.Thread(target=background_write, daemon=True)
            sampler = PsiSampler()
            sampler.start()
            worker.start()
            rng = random.Random(1000 + run_idx)
            sequence = []
            while len(sequence) < PROBE_SAMPLES:
                shuffled = offsets[:]
                rng.shuffle(shuffled)
                sequence.extend(shuffled)
            samples = []
            active = 0
            join_timeout = max(120.0, size_mib / 2)
            try:
                if not started_evt.wait(timeout=10):
                    raise RuntimeError(
                        f"run {run_idx}: background writer did not start"
                        + (f": {writer_errors[0]!r}" if writer_errors else "")
                    )
                for off in sequence[:PROBE_SAMPLES]:
                    if writer_errors:
                        break
                    samples.append(probe_once(fd, aligned.buf, off))
                    if worker.is_alive():
                        active += 1
                    time.sleep(PROBE_INTERVAL_S)
            finally:
                stop_evt.set()
                psi = sampler.stop()
                if worker.is_alive():
                    emit(
                        f"    ожидание завершения текущей записи... "
                        f"(до {join_timeout:.0f} с; повторный Ctrl-C прервёт)"
                    )
                worker.join(timeout=join_timeout)
                try:
                    os.unlink(bench_path)
                except FileNotFoundError:
                    pass
                if worker.is_alive():
                    raise RuntimeError(
                        f"run {run_idx}: background writer still alive after {join_timeout:.0f} s"
                    )
                if writer_errors:
                    raise RuntimeError(
                        f"run {run_idx}: background writer failed: {writer_errors[0]!r}"
                    )
            st = stats(samples)
            all_latencies.extend(samples)
            result["runs"].append(
                {
                    "run": run_idx,
                    "count": st["n"],
                    "median_s": st["median"],
                    "p95_s": st["p95"],
                    "max_s": st["max"],
                    "latency_seconds": st,
                    "active_samples": active,
                    "write_rounds_during_probes": rounds_done[0],
                    "write_partial_rounds": partial_rounds[0],
                    "write_mib_during_run": round(bytes_written[0] / 1024**2, 2),
                    "load_active_during_probes": active > 0,
                    "psi_io": psi,
                }
            )
            emit(
                f"    прогон {run_idx}/{runs}: медиана {st['median']} с "
                f"p95 {st['p95']} с max {st['max']} с [этап {time.monotonic() - run_t0:.1f} с]"
            )
        overall = stats(all_latencies)
        idle_st = result["idle_probe_seconds"]
        result["overall"] = overall
        if idle_st and overall and idle_st["median"] > 0:
            result["median_ratio_loaded_to_idle"] = round(overall["median"] / idle_st["median"], 3)
            result["p95_ratio_loaded_to_idle"] = round(overall["p95"] / idle_st["median"], 3)
        else:
            result["median_ratio_loaded_to_idle"] = None
            result["p95_ratio_loaded_to_idle"] = None
        return result
    finally:
        aligned.close()
        os.close(fd)


def collect_benchmark(
    hdd_size_mib=768,
    hdd_runs=3,
    root_only=None,
    allow_tmpfs=False,
    phase=None,
    emit=None,
):
    root_only = root_only if root_only is not None else []
    phase = phase or log
    emit = emit or log
    info = fs_info(WORK_DIR)
    st = os.statvfs(WORK_DIR)
    free_bytes = st.f_bavail * st.f_frsize
    same_fs_as_root = os.stat(WORK_DIR).st_dev == os.stat("/").st_dev
    medium = "tmpfs/RAM" if info["is_tmpfs"] else f"real HDD ({info['device']}, {info['fstype']})"
    required_bytes = (
        (hdd_size_mib + HDD_PROBE_MIB + 64) * 1024**2 if info["is_tmpfs"] else HDD_MIN_FREE_BYTES
    )

    bench = {
        "timestamp": datetime.now().astimezone().isoformat(timespec="seconds"),
        "root": os.geteuid() == 0,
        "drop_caches": [],
        "hdd_dir": str(WORK_DIR),
        "hdd_device": info["device"],
        "hdd_mount": " ".join(v for v in (info["source"], info["fstype"], info["options"]) if v)
        or None,
        "hdd_same_fs_as_root": same_fs_as_root,
        "hdd_free_bytes": free_bytes,
        "hdd_required_bytes": required_bytes,
        "hdd_size_mib": hdd_size_mib,
        "hdd_runs_requested": hdd_runs,
        "hdd_cache_note": (
            "root: sync + drop_caches before each HDD run"
            if os.geteuid() == 0
            else "non-root: drop_caches unavailable (O_DIRECT + fadvise DONTNEED used); "
            "without cache drops values are less reliable"
        ),
    }
    if info["is_tmpfs"]:
        warning = (
            f"WARNING: {WORK_DIR} is on {info['fstype']} ({info['device']}) = tmpfs/RAM; "
            "all benchmark numbers below do NOT exercise the HDD. "
            "Move the scripts to the real-HDD work dir or pass --allow-tmpfs to override."
        )
        if not allow_tmpfs:
            raise RuntimeError(warning)
        bench["fs_note"] = warning
    else:
        bench["fs_note"] = ""
    if free_bytes < required_bytes:
        need = (
            f"{required_bytes / 1024**2:.0f} MiB (tmpfs + --allow-tmpfs)"
            if info["is_tmpfs"]
            else f"{required_bytes / 1024**3:.0f} GiB (real HDD, not tmpfs)"
        )
        raise RuntimeError(
            f"{WORK_DIR} needs >= {need} free: "
            f"device='{info['device']}', fstype='{info['fstype']}', "
            f"free={free_bytes / 1024**3:.2f} GiB"
        )

    pid = os.getpid()
    hdd_bench_file = WORK_DIR / f".perf_hdd_bench_{pid}.bin"
    hdd_probe_file = WORK_DIR / f".perf_hdd_probe_{pid}.bin"

    def handler(signum, _frame):
        raise SystemExit(130)

    signal.signal(signal.SIGINT, handler)
    signal.signal(signal.SIGTERM, handler)

    try:
        phase(f"HDD запись+fdatasync: {hdd_size_mib} MiB x{hdd_runs}")
        hdd_w_rounds = run_hdd_write_fdatasync(
            hdd_bench_file, hdd_size_mib, hdd_runs, bench["drop_caches"], emit
        )
        bench["hdd_write_fdatasync"] = {
            "medium": medium,
            "size_mib": hdd_size_mib,
            "runs_requested": hdd_runs,
            "rounds": hdd_w_rounds,
            "seconds": stats([r["seconds"] for r in hdd_w_rounds]),
            "write_seconds": stats([r["write_seconds"] for r in hdd_w_rounds]),
            "fdatasync_seconds": stats([r["fdatasync_seconds"] for r in hdd_w_rounds]),
            "mib_per_s": stats([r["mib_per_s"] for r in hdd_w_rounds]),
            "psi_io_some_avg10": psi_aggregate(hdd_w_rounds, "some_avg10_max"),
            "psi_io_full_avg10": psi_aggregate(hdd_w_rounds, "full_avg10_max"),
        }

        phase(f"HDD чтение под нагрузкой: {hdd_runs} {plural_runs(hdd_runs)}")
        emit(f"    подготовка зонда {HDD_PROBE_MIB} MiB...")
        create_probe_file(hdd_probe_file, HDD_PROBE_MIB)
        bench["hdd_read_under_write"] = run_hdd_read_under_write(
            hdd_bench_file,
            hdd_probe_file,
            hdd_size_mib,
            hdd_runs,
            bench["drop_caches"],
            medium,
            emit,
        )

        if not bench["root"]:
            note = "drop_caches (root-only)"
            if note not in root_only:
                root_only.append(note)
        bench["root_only_skipped"] = list(root_only)
        return bench
    finally:
        for path in (hdd_bench_file, hdd_probe_file):
            try:
                path.unlink(missing_ok=True)
            except OSError:
                pass
