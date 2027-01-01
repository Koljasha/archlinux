#!/usr/bin/env python3
"""Offline tests for wm_cascade.ipc framing, singleton locks and stale holders."""

from __future__ import annotations

import contextlib
import os
import socket
import stat
import subprocess
import sys
import threading
import time
import unittest
import unittest.mock
from pathlib import Path
from typing import Any

from listener_support import (
    HOLDER_CODE,
    SCRIPTS,
    ListenerFixture,
    cipc,
    cl,
    make_probe_socket,
    spawn_holder,
    wait_until,
)


class CascadeIpcTest(ListenerFixture):
    """Exercise IPC framing, socket discovery, singleton locks and handover."""

    def test_single_instance_lock_and_pid(self) -> None:
        self.start_server("sway")
        fd, pid_path = cipc.acquire_singleton("sway")
        self.assertIsNotNone(fd)
        assert pid_path is not None
        try:
            self.assertEqual(Path(pid_path).read_text(encoding="utf-8").strip(), str(os.getpid()))
            self.assertEqual(stat.S_IMODE(Path(pid_path).lstat().st_mode), 0o600)
            other_fd, other_pid = cipc.acquire_singleton("sway")
            self.assertIsNone(other_fd)
            self.assertIsNone(other_pid)
        finally:
            cipc.release_singleton(fd, pid_path)
        self.assertFalse(Path(pid_path).exists())
        again_fd, again_pid = cipc.acquire_singleton("sway")
        self.assertIsNotNone(again_fd)
        cipc.release_singleton(again_fd, again_pid)
        import io

        with contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(cl.main(["bad"]), 2)

    def test_window_event_type_matches_i3_sway_protocol(self) -> None:
        """0x80000002 is the mode event; real window events are 0x80000003."""
        self.assertEqual(cipc.WINDOW_EVENT, 0x80000003)

    def test_stale_listener_pid_classification(self) -> None:
        """Healthy holders (same or different connectable socket) are never killed."""
        self.start_server("i3")
        live_a = make_probe_socket(str(self.runtime / "probe-a.sock"))
        live_b = make_probe_socket(str(self.runtime / "probe-b.sock"))
        dead_path = str(self.runtime / "probe-dead.sock")
        try:
            cases = (
                (live_a.getsockname(), "", live_a.getsockname(), False),
                (live_a.getsockname(), "", live_b.getsockname(), False),
                (dead_path, "", live_a.getsockname(), True),
                (dead_path, "", None, True),
                (dead_path, live_a.getsockname(), live_a.getsockname(), False),
            )
            for holder_sock, active_sock, live_sock, expected in cases:
                with self.subTest(holder=holder_sock, active=active_sock, live=live_sock):
                    env = dict(self.env)
                    env["I3SOCK"] = holder_sock
                    holder = spawn_holder("i3", env)
                    try:
                        self.assertTrue(
                            wait_until(lambda: Path(cipc.singleton_paths("i3")[1]).exists())
                        )
                        if active_sock:
                            cipc._write_active_socket("i3", active_sock, pid=holder.pid)
                        self.assertEqual(
                            cipc.stale_listener_pid("i3", live_sock) is not None,
                            expected,
                        )
                        # Unreadable environ only (cmdline still readable) => healthy.
                        raw = cipc._proc_field(holder.pid, "environ")
                        real_field = cipc._proc_field

                        def unreadable_environ(
                            pid: int, field: str, _real: Any = real_field
                        ) -> bytes | None:
                            return None if field == "environ" else _real(pid, field)

                        with unittest.mock.patch.object(
                            cipc, "_proc_field", side_effect=unreadable_environ
                        ):
                            self.assertIsNone(cipc.stale_listener_pid("i3", live_sock))
                            self.assertIsNone(cipc.stale_listener_pid("i3", None))
                        self.assertIsNotNone(raw)
                    finally:
                        holder.terminate()
                        holder.wait(timeout=2)
                        cipc._remove_active_socket("i3", holder.pid)
        finally:
            cipc._remove_active_socket("i3", os.getpid())
            live_a.close()
            live_b.close()

    def test_legacy_and_packaged_cmdlines_and_pid_reuse_safety(self) -> None:
        """Recognize legacy cascade_listener.py holders too; reject unrelated PID reuse."""
        self.start_server("i3")
        live = make_probe_socket(str(self.runtime / "probe-live.sock"))
        dead = str(self.runtime / "probe-dead.sock")
        legacy = "/home/testuser/.config/scripts/cascade_listener.py"
        pid_path = Path(cipc.singleton_paths("i3")[1])

        def spawn_with_tail(tail: list[str]) -> subprocess.Popen[bytes]:
            return subprocess.Popen(
                [
                    sys.executable,
                    "-B",
                    "-c",
                    HOLDER_CODE,
                    str(SCRIPTS),
                    "i3",
                    "0",
                    "0",
                    *tail,
                ],
                env=dict(self.env, I3SOCK=dead),
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )

        try:
            # Legacy listener with dead env -> stale.
            holder = spawn_with_tail([legacy, "i3"])
            try:
                self.assertTrue(wait_until(lambda: pid_path.exists()))
                self.assertEqual(cipc.stale_listener_pid("i3", None), holder.pid)
                # Unreadable environ on legacy cmdline stays conservative healthy.
                real_field = cipc._proc_field

                def unreadable_environ(pid: int, field: str) -> bytes | None:
                    return None if field == "environ" else real_field(pid, field)

                with unittest.mock.patch.object(
                    cipc, "_proc_field", side_effect=unreadable_environ
                ):
                    self.assertIsNone(cipc.stale_listener_pid("i3", None))
            finally:
                holder.terminate()
                holder.wait(timeout=2)

            # Legacy listener with connectable env socket -> healthy.
            env_live = dict(self.env, I3SOCK=live.getsockname())
            holder = subprocess.Popen(
                [
                    sys.executable,
                    "-B",
                    "-c",
                    HOLDER_CODE,
                    str(SCRIPTS),
                    "i3",
                    "0",
                    "0",
                    legacy,
                    "i3",
                ],
                env=env_live,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            try:
                self.assertTrue(
                    wait_until(
                        lambda: (
                            pid_path.exists() and int(pid_path.read_text().strip()) == holder.pid
                        )
                    )
                )
                self.assertIsNone(cipc.stale_listener_pid("i3", dead))
            finally:
                holder.terminate()
                holder.wait(timeout=2)

            # Packaged invocation still recognized as stale on dead env.
            holder = spawn_with_tail(["wm_cascade", "listen", "i3"])
            try:
                self.assertTrue(
                    wait_until(
                        lambda: (
                            pid_path.exists() and int(pid_path.read_text().strip()) == holder.pid
                        )
                    )
                )
                self.assertEqual(cipc.stale_listener_pid("i3", None), holder.pid)
            finally:
                holder.terminate()
                holder.wait(timeout=2)

            # PID reuse safety: unrelated command containing the wm token is rejected.
            unrelated = spawn_with_tail(["i3"])
            try:
                self.assertTrue(
                    wait_until(
                        lambda: (
                            pid_path.exists() and int(pid_path.read_text().strip()) == unrelated.pid
                        )
                    )
                )
                self.assertIsNone(cipc.stale_listener_pid("i3", None))
            finally:
                unrelated.terminate()
                unrelated.wait(timeout=2)
        finally:
            live.close()

    def test_handover_slow_exiting_holder_and_natural_exit_race(self) -> None:
        """Handover waits for a slow (~1.2s) holder to release the flock."""
        server = self.start_server("i3")
        self.set_wm_state("i3-msg")
        env_holder = dict(self.env)
        env_holder["I3SOCK"] = str(self.runtime / "i3" / "ipc-socket.999999")
        holder = spawn_holder("i3", env_holder, delay=1.2)
        pid_path = Path(cipc.singleton_paths("i3")[1])
        try:
            self.assertTrue(
                wait_until(
                    lambda: pid_path.exists() and int(pid_path.read_text().strip()) == holder.pid
                )
            )
            os.environ["I3SOCK"] = server.path
            listener = subprocess.Popen(
                [str(SCRIPTS / "wm-cascade.sh"), "listen", "i3"],
                env=self.env,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            try:
                self.assertTrue(
                    wait_until(
                        lambda: (
                            pid_path.exists() and int(pid_path.read_text().strip()) == listener.pid
                        ),
                        timeout=4.0,
                    )
                )
                holder.wait(timeout=1.0)
                self.assertEqual(holder.returncode, 0)
                self.assertTrue(server.accept(timeout=2))
            finally:
                listener.terminate()
                listener.wait(timeout=2)
            self.assertFalse(pid_path.exists())
        finally:
            if holder.poll() is None:
                holder.kill()
                holder.wait(timeout=2)

    def test_handover_natural_exit_race(self) -> None:
        """A holder exiting on its own between acquire/PID read must not block takeover."""
        server = self.start_server("i3")
        env_holder = dict(self.env)
        env_holder["I3SOCK"] = str(self.runtime / "i3" / "ipc-socket.999999")
        holder = spawn_holder("i3", env_holder, auto_exit=0.15)
        pid_path = Path(cipc.singleton_paths("i3")[1])
        try:
            self.assertTrue(wait_until(lambda: pid_path.exists()))
            os.environ["I3SOCK"] = server.path
            listener = subprocess.Popen(
                [str(SCRIPTS / "wm-cascade.sh"), "listen", "i3"],
                env=self.env,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            try:
                self.assertTrue(
                    wait_until(
                        lambda: (
                            pid_path.exists() and int(pid_path.read_text().strip()) == listener.pid
                        ),
                        timeout=3.0,
                    )
                )
                self.assertIsNotNone(holder.wait(timeout=1.0))
            finally:
                listener.terminate()
                listener.wait(timeout=2)
        finally:
            if holder.poll() is None:
                holder.kill()
                holder.wait(timeout=2)

    def test_reconnected_sway_holder_not_killed(self) -> None:
        """Real sway listener with stale initial env recovers and must survive duplicates."""
        server = self.start_server("sway")
        live = self.runtime / f"sway-ipc.{os.getuid()}.100001.sock"
        os.symlink(server.path, live)
        stale = str(self.runtime / f"sway-ipc.{os.getuid()}.999999.sock")
        os.environ["SWAYSOCK"] = stale
        self.env["SWAYSOCK"] = stale
        script = SCRIPTS / "wm-cascade.sh"
        holder = subprocess.Popen(
            [str(script), "listen", "sway"],
            env=self.env,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        pid_path = Path(cipc.singleton_paths("sway")[1])
        try:
            self.assertTrue(server.accept(timeout=2))
            self.assertTrue(
                wait_until(lambda: cipc._read_active_socket("sway", holder.pid) == str(live))
            )
            self.assertEqual(int(pid_path.read_text().strip()), holder.pid)
            raw_env = cipc._proc_field(holder.pid, "environ") or b""
            self.assertIn(f"SWAYSOCK={stale}".encode(), raw_env)
            self.assertEqual(cipc.stale_listener_pid("sway", str(live)), None)
            duplicate = subprocess.Popen(
                [str(script), "listen", "sway"],
                env=self.env,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            try:
                self.assertEqual(duplicate.wait(timeout=3), 0)
            except subprocess.TimeoutExpired:
                duplicate.kill()
                duplicate.wait(timeout=2)
                self.fail("duplicate listener hung instead of yielding to healthy holder")
            self.assertIsNone(holder.poll())
            self.assertEqual(int(pid_path.read_text().strip()), holder.pid)
        finally:
            holder.terminate()
            holder.wait(timeout=2)

    def test_natural_exit_during_probe_still_acquires(self) -> None:
        """A slow probe returning None while the holder exits must not strand main."""
        self.start_server("sway")
        env_holder = dict(self.env)
        env_holder["SWAYSOCK"] = str(self.runtime / "sway-ipc.999999.sock")
        holder = spawn_holder("sway", env_holder, auto_exit=0.12)
        pid_path = Path(cipc.singleton_paths("sway")[1])
        original = cipc.stale_listener_pid
        try:
            self.assertTrue(wait_until(lambda: pid_path.exists()))

            def slow_probe(*args: Any, **kwargs: Any) -> int | None:
                time.sleep(0.2)
                return original(*args, **kwargs)

            with unittest.mock.patch.object(cipc, "stale_listener_pid", side_effect=slow_probe):
                fd, path = cipc._handover_stale("sway")
            self.assertIsNotNone(fd)
            assert path is not None
            holder.wait(timeout=1.0)
            cipc.release_singleton(fd, path)
        finally:
            if holder.poll() is None:
                holder.kill()
                holder.wait(timeout=2)

    def test_sway_slow_holder_handover(self) -> None:
        """Sway duplicate handover waits for a slow-exiting stale holder."""
        server = self.start_server("sway")
        self.set_wm_state("swaymsg")
        env_holder = dict(self.env)
        env_holder["SWAYSOCK"] = str(self.runtime / "sway-ipc.999999.sock")
        holder = spawn_holder("sway", env_holder, delay=1.0)
        pid_path = Path(cipc.singleton_paths("sway")[1])
        try:
            self.assertTrue(
                wait_until(
                    lambda: pid_path.exists() and int(pid_path.read_text().strip()) == holder.pid
                )
            )
            os.environ["SWAYSOCK"] = server.path
            listener = subprocess.Popen(
                [str(SCRIPTS / "wm-cascade.sh"), "listen", "sway"],
                env=self.env,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            try:
                self.assertTrue(
                    wait_until(
                        lambda: (
                            pid_path.exists() and int(pid_path.read_text().strip()) == listener.pid
                        ),
                        timeout=3.0,
                    )
                )
                self.assertEqual(holder.wait(timeout=1.0), 0)
                self.assertTrue(server.accept(timeout=2))
            finally:
                listener.terminate()
                listener.wait(timeout=2)
        finally:
            if holder.poll() is None:
                holder.kill()
                holder.wait(timeout=2)

    def test_healthy_holder_on_different_live_socket_not_killed(self) -> None:
        """A connectable holder is never killed even when env points at another socket."""
        live_a = make_probe_socket(str(self.runtime / "probe-a.sock"))
        live_b = make_probe_socket(str(self.runtime / "probe-b.sock"))
        env_holder = dict(self.env)
        env_holder["I3SOCK"] = live_a.getsockname()
        holder = spawn_holder("i3", env_holder)
        try:
            pid_path = Path(cipc.singleton_paths("i3")[1])
            self.assertTrue(
                wait_until(
                    lambda: pid_path.exists() and int(pid_path.read_text().strip()) == holder.pid
                )
            )
            os.environ["I3SOCK"] = live_b.getsockname()
            self.assertEqual(cl.main(["i3"]), 0)
            self.assertIsNone(holder.poll())
            self.assertEqual(int(pid_path.read_text().strip()), holder.pid)
        finally:
            holder.terminate()
            holder.wait(timeout=2)
            live_a.close()
            live_b.close()

    def test_connected_client_fd_identifies_holder(self) -> None:
        """A real connected client with dead env/no record is healthy; a non-client is stale."""
        self.start_server("i3")
        live = str(self.runtime / "connected-live.sock")
        other = str(self.runtime / "connected-other.sock")
        link = str(self.runtime / "connected-link.sock")
        with contextlib.suppress(FileNotFoundError):
            os.unlink(link)
        for path in (live, other):
            with contextlib.suppress(FileNotFoundError):
                os.unlink(path)
        sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        sock.bind(live)
        sock.listen(4)
        other_sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        other_sock.bind(other)
        other_sock.listen(4)
        stop = threading.Event()
        accepted: list[socket.socket] = []

        def serve(listener: socket.socket) -> None:
            listener.settimeout(0.2)
            while not stop.is_set():
                try:
                    conn, _ = listener.accept()
                except (OSError, TimeoutError):
                    continue
                accepted.append(conn)
                while not stop.is_set():
                    time.sleep(0.02)
                conn.close()
                return

        threads = [
            threading.Thread(target=serve, args=(s,), daemon=True) for s in (sock, other_sock)
        ]
        for thread in threads:
            thread.start()
        connect_code = (
            "import signal, socket, sys, time\n"
            "signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))\n"
            "s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)\n"
            "s.connect(sys.argv[1])\n"
            "time.sleep(30)\n"
        )
        stale_env = dict(self.env, I3SOCK=str(self.runtime / "ipc-socket.999999"))
        lock_path, pid_path = cipc.singleton_paths("i3")
        Path(lock_path).touch(mode=0o600)
        client = subprocess.Popen(
            [sys.executable, "-B", "-c", connect_code, live, "wm_cascade", "listen", "i3"],
            env=stale_env,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        negative = subprocess.Popen(
            [sys.executable, "-B", "-c", connect_code, other, "wm_cascade", "listen", "i3"],
            env=stale_env,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        try:
            Path(pid_path).write_text(f"{client.pid}\n", encoding="utf-8")

            def connected() -> bool:
                fds = cipc._proc_fds(client.pid) or []
                clients = cipc._connected_client_inodes(live)
                return bool(clients is not None and set(fds) & clients)

            self.assertTrue(wait_until(connected, timeout=2.0))
            self.assertTrue(cipc._holder_uses_live_fd(client.pid, live))
            # Dead env + no active record, but established client fd proves health.
            self.assertIsNone(cipc.stale_listener_pid("i3", live))
            self.assertFalse(cipc._connected_client_inodes(live) is None)
            # Symlinked live path is canonicalized before matching ss's bound path.
            os.symlink(live, link)
            self.assertEqual(
                cipc._connected_client_inodes(link), cipc._connected_client_inodes(live)
            )
            self.assertTrue(cipc._holder_uses_live_fd(client.pid, link))
            self.assertIsNone(cipc.stale_listener_pid("i3", link))
            # A child connected to a different socket has no live fd -> stale.
            Path(pid_path).write_text(f"{negative.pid}\n", encoding="utf-8")
            self.assertEqual(cipc.stale_listener_pid("i3", live), negative.pid)
            # Unavailable ss / unreadable fds stay conservative healthy.
            with unittest.mock.patch.object(cipc.subprocess, "run", side_effect=OSError("no ss")):
                self.assertTrue(cipc._holder_uses_live_fd(negative.pid, live))
            with unittest.mock.patch.object(cipc, "_proc_fds", return_value=None):
                self.assertTrue(cipc._holder_uses_live_fd(negative.pid, live))
        finally:
            stop.set()
            for proc in (client, negative):
                proc.terminate()
                proc.wait(timeout=2)
            for thread in threads:
                thread.join(timeout=1)
            for conn in accepted:
                conn.close()
            sock.close()
            other_sock.close()
            for path in (live, other, link):
                with contextlib.suppress(OSError):
                    os.unlink(path)

    def test_unreadable_environ_is_conservative_healthy(self) -> None:
        """Readable cmdline + unreadable environ must never SIGTERM a healthy holder."""
        self.start_server("i3")
        live = make_probe_socket(str(self.runtime / "probe-live.sock"))
        dead = str(self.runtime / "probe-dead.sock")
        holder = spawn_holder("i3", dict(self.env, I3SOCK=dead))
        try:
            pid_path = Path(cipc.singleton_paths("i3")[1])
            self.assertTrue(wait_until(lambda: pid_path.exists()))
            real_field = cipc._proc_field

            def unreadable_environ(pid: int, field: str) -> bytes | None:
                return None if field == "environ" else real_field(pid, field)

            with unittest.mock.patch.object(cipc, "_proc_field", side_effect=unreadable_environ):
                self.assertIsNone(cipc.stale_listener_pid("i3", None))
                self.assertIsNone(cipc.stale_listener_pid("i3", live.getsockname()))
        finally:
            holder.terminate()
            holder.wait(timeout=2)
            cipc._remove_active_socket("i3", holder.pid)
            live.close()

    def test_active_record_security_and_pid_scoping(self) -> None:
        """Reject symlink/FIFO records, ignore wrong-pid records, clean own/dead records."""
        live = make_probe_socket(str(self.runtime / "probe-live.sock"))
        dead = str(self.runtime / "probe-dead.sock")
        live_pid = os.getpid()
        dead_pid = 999999
        own_record = cipc.active_socket_path("i3", live_pid)
        other_record = cipc.active_socket_path("i3", dead_pid)
        fifo = str(self.runtime / "record.fifo")
        os.mkfifo(fifo, 0o600)
        try:
            # Symlink to FIFO and a FIFO itself must be rejected without hanging.
            os.symlink(fifo, own_record)
            start = time.monotonic()
            self.assertEqual(cipc._read_active_socket("i3", live_pid), "")
            self.assertLess(time.monotonic() - start, 0.5)
            os.unlink(own_record)
            os.unlink(fifo)
            os.mkfifo(own_record, 0o600)
            start = time.monotonic()
            self.assertEqual(cipc._read_active_socket("i3", live_pid), "")
            self.assertLess(time.monotonic() - start, 0.5)
            os.unlink(own_record)

            # Leftover record for a different (dead) PID must not rescue a stale holder.
            cipc._write_active_socket("i3", live.getsockname(), pid=dead_pid)
            env_holder = dict(self.env, I3SOCK=dead)
            holder = spawn_holder("i3", env_holder)
            try:
                holder_pid_path = Path(cipc.singleton_paths("i3")[1])
                self.assertTrue(wait_until(lambda: holder_pid_path.exists()))
                self.assertEqual(cipc.stale_listener_pid("i3", live.getsockname()), holder.pid)
                cipc._cleanup_stale_active_records("i3")
                self.assertFalse(Path(other_record).exists())
                # Record scoped to the live holder PID is honored.
                cipc._write_active_socket("i3", live.getsockname(), pid=holder.pid)
                self.assertIsNone(cipc.stale_listener_pid("i3", live.getsockname()))
                self.assertTrue(Path(cipc.active_socket_path("i3", holder.pid)).exists())
            finally:
                holder.terminate()
                holder.wait(timeout=2)
                cipc._remove_active_socket("i3", holder.pid)

            # remove only our own record; release skips active removal if pidfile mismatches.
            fd, pid_path = cipc.acquire_singleton("i3")
            assert fd is not None and pid_path is not None
            cipc._write_active_socket("i3", live.getsockname(), pid=live_pid)
            cipc._write_active_socket("i3", dead, pid=dead_pid)
            Path(pid_path).write_text("987654\n", encoding="utf-8")
            cipc.release_singleton(fd, pid_path)
            self.assertTrue(Path(own_record).exists())
            self.assertTrue(Path(other_record).exists())
            cipc._remove_active_socket("i3", live_pid)
            cipc._remove_active_socket("i3", dead_pid)
            self.assertFalse(Path(own_record).exists())
            self.assertFalse(Path(other_record).exists())
        finally:
            live.close()
            with contextlib.suppress(OSError):
                os.unlink(fifo)


if __name__ == "__main__":
    unittest.main()
