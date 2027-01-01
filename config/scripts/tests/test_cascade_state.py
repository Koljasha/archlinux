#!/usr/bin/env python3
"""Offline tests for the private per-workspace cascade state store."""

from __future__ import annotations

import json
import os
import shutil
import socket
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from typing import Any

SCRIPTS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SCRIPTS))
import wm_cascade.state as cs
import wm_floating.common as wf

ENV_KEYS = ("XDG_RUNTIME_DIR", "NIRI_SOCKET", "SWAYSOCK", "I3SOCK", "HYPRLAND_INSTANCE_SIGNATURE")


class CascadeStateTest(unittest.TestCase):
    """Exercise cascade_state entirely inside an isolated XDG_RUNTIME_DIR."""

    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="cascade-state-test-"))
        self.runtime = self.tmp / "runtime"
        self.runtime.mkdir(mode=0o700)
        self.saved_env = {key: os.environ.get(key) for key in ENV_KEYS}
        for key in ENV_KEYS:
            os.environ.pop(key, None)
        os.environ["XDG_RUNTIME_DIR"] = str(self.runtime)

    def tearDown(self) -> None:
        for key, value in self.saved_env.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value
        shutil.rmtree(self.tmp, ignore_errors=True)

    def fake_socket(self, name: str) -> str:
        """Bind a private Unix socket to serve as a stable session fingerprint."""
        path = str(self.runtime / name)
        sock = socket.socket(socket.AF_UNIX)
        sock.bind(path)
        sock.close()
        return path

    def put_json(self, path: Path, payload: Any, mode: int = 0o600) -> None:
        """Create a private JSON state file directly (for legacy/corrupt fixtures)."""
        path.write_text(json.dumps(payload), encoding="utf-8")
        path.chmod(mode)

    def assert_private(self, path: Path) -> None:
        """Assert 0600 regular file owned by the current user inside the test runtime."""
        info = path.lstat()
        self.assertTrue(str(path).startswith(str(self.runtime)))
        self.assertTrue(stat.S_ISREG(info.st_mode))
        self.assertEqual(stat.S_IMODE(info.st_mode), 0o600)
        self.assertEqual(info.st_uid, os.getuid())

    def test_roundtrip_all_wms(self) -> None:
        os.environ["NIRI_SOCKET"] = self.fake_socket("niri.sock")
        os.environ["SWAYSOCK"] = self.fake_socket("sway.sock")
        os.environ["I3SOCK"] = self.fake_socket("i3.sock")
        os.environ["HYPRLAND_INSTANCE_SIGNATURE"] = "sig-123"
        sessions = {
            "niri": None,
            "hyprland": "sig-123",
            "sway": None,
            "i3": None,
            "qtile": "qtile-tok",
        }
        ws = "1_term"
        for wm, token in sessions.items():
            with self.subTest(wm=wm):
                rec = cs.commit(
                    wm, ws, ["30", "31"], session=token, layout="tabbed", split="splitv"
                )
                path = Path(cs.state_path(wm, ws))
                prefix = cs.FLOAT_LAYOUT_PREFIX if wm in cs.LAYOUT_WMS else cs.CASCADE_PREFIX
                self.assertEqual(path.name, f"{prefix}{wm}-{ws}.json")
                self.assert_private(path)
                self.assertEqual(rec["version"], 1)
                self.assertEqual(rec["wm"], wm)
                self.assertEqual(rec["ws_id"], ws)
                self.assertEqual(rec["ids"], ["30", "31"])
                self.assertEqual(rec["session"], cs.session_fingerprint(wm, token))
                self.assertTrue(rec["session"])
                self.assertEqual(cs.load_state(wm, ws), rec)
                self.assertTrue(cs.is_active(wm, ws, session=rec["session"]))
                self.assertFalse(cs.is_active(wm, ws, session="other-session"))
                self.assertEqual(json.loads(path.read_text(encoding="utf-8"))["version"], 1)
                cs.clear(wm, ws)
                self.assertFalse(path.exists())
                self.assertIsNone(cs.load_state(wm, ws))
                self.assertFalse(cs.is_active(wm, ws))
                cs.clear(wm, ws)

    def test_socket_fingerprints(self) -> None:
        for wm, var in (("niri", "NIRI_SOCKET"), ("sway", "SWAYSOCK"), ("i3", "I3SOCK")):
            with self.subTest(wm=wm):
                path = self.fake_socket(f"{wm}.sock")
                os.environ[var] = path
                info = os.stat(path)
                self.assertEqual(cs.session_fingerprint(wm), f"{path}:{info.st_dev}:{info.st_ino}")
                os.environ.pop(var)
                self.assertEqual(cs.session_fingerprint(wm), "")
        os.environ["HYPRLAND_INSTANCE_SIGNATURE"] = "abc_123"
        self.assertEqual(cs.session_fingerprint("hyprland"), "abc_123")
        self.assertEqual(cs.session_fingerprint("qtile"), "")
        self.assertEqual(cs.session_fingerprint("qtile", "tok"), "tok")

    def test_layout_fields_preserved_on_write(self) -> None:
        for wm in ("i3", "sway"):
            with self.subTest(wm=wm):
                cs.commit(wm, "4", ["30", "31"], session="sess", layout="tabbed", split="splitv")
                saved = cs.read_float_layout_state(wm, "4")
                assert saved is not None
                self.assertEqual((saved["version"], saved["session"]), (1, "sess"))
                # W-w style legacy caller omits version/session; they must survive.
                cs.write_float_layout_state(wm, "4", "splith", "splitv", ["30", "31"])
                state = cs.load_state(wm, "4")
                assert state is not None
                self.assertEqual((state["layout"], state["split"]), ("splith", "splitv"))
                self.assertEqual((state["version"], state["session"]), (1, "sess"))
                with self.assertRaises(ValueError):
                    cs.commit(wm, "4", ["30"])

    def test_legacy_layout_file_compat(self) -> None:
        for wm in ("i3", "sway"):
            with self.subTest(wm=wm):
                path = Path(cs.state_path(wm, "4"))
                self.put_json(
                    path,
                    {
                        "wm": wm,
                        "ws_id": "4",
                        "layout": "stacked",
                        "split": "splitv",
                        "ids": [30, 31],
                        "ts": 1,
                    },
                )
                state = cs.load_state(wm, "4")
                assert state is not None
                self.assertEqual((state["version"], state["session"]), (1, ""))
                self.assertEqual((state["layout"], state["split"]), ("stacked", "splitv"))
                self.assertEqual(state["ids"], ["30", "31"])
                self.assertTrue(cs.is_active(wm, "4"))
                self.assertIsNotNone(cs.read_float_layout_state(wm, "4"))
                cs.commit(wm, "4", ["30", "31"], session="stamped")
                raw = json.loads(path.read_text(encoding="utf-8"))
                self.assertEqual((raw["version"], raw["session"]), (1, "stamped"))
                self.assertEqual((raw["layout"], raw["split"]), ("stacked", "splitv"))

    def test_unsafe_and_corrupt_rejected(self) -> None:
        target = self.tmp / "outside.json"
        target.write_text('{"ids":["99"]}', encoding="utf-8")
        path = Path(cs.state_path("niri", "4"))
        path.symlink_to(target)
        self.assertIsNone(cs.load_state("niri", "4"))
        self.assertFalse(cs.is_active("niri", "4"))
        with self.assertRaises(wf.ToggleError):
            cs.commit("niri", "4", ["30"], session="tok")
        with self.assertRaises(wf.ToggleError):
            cs.clear("niri", "4")
        self.assertTrue(path.is_symlink())
        self.assertEqual(target.read_text(encoding="utf-8"), '{"ids":["99"]}')
        path.unlink()

        # Same symlink protection for shared i3/sway layout files.
        layout_path = Path(cs.state_path("sway", "4"))
        layout_path.symlink_to(target)
        self.assertIsNone(cs.load_state("sway", "4"))
        with self.assertRaises(wf.ToggleError):
            cs.commit("sway", "4", ["30"], session="tok", layout="tabbed", split="splith")
        self.assertTrue(layout_path.is_symlink())
        layout_path.unlink()

        valid = {"version": 1, "wm": "niri", "ws_id": "4", "session": "tok", "ids": ["30"], "ts": 1}
        cases: list[Any] = [
            "not-json",
            [1, 2, 3],
            valid | {"version": 2},
            valid | {"version": True},
            valid | {"session": 123},
            valid | {"ids": "30"},
            valid | {"ids": ["bad/id"]},
            valid | {"wm": "sway"},
            valid | {"ws_id": "5"},
        ]
        for idx, payload in enumerate(cases):
            with self.subTest(case=idx):
                if isinstance(payload, str):
                    path.write_text(payload, encoding="utf-8")
                else:
                    self.put_json(path, payload)
                self.assertIsNone(cs.load_state("niri", "4"))
                self.assertFalse(cs.is_active("niri", "4"))
        cs.clear("niri", "4")
        self.assertFalse(path.exists())

        self.put_json(path, valid, mode=0o644)
        self.assertIsNone(cs.load_state("niri", "4"))
        self.assertFalse(cs.is_active("niri", "4"))
        with self.assertRaises(wf.ToggleError):
            cs.clear("niri", "4")
        self.assertEqual(stat.S_IMODE(path.lstat().st_mode), 0o644)

    def test_append_prune_reconcile_clear(self) -> None:
        os.environ["NIRI_SOCKET"] = self.fake_socket("niri.sock")
        cs.commit("niri", "3", ["10", "11"])
        first = cs.append_id("niri", "3", "12")
        assert first is not None
        self.assertEqual(first["ids"], ["10", "11", "12"])
        second = cs.append_id("niri", "3", "12")
        assert second is not None
        self.assertEqual(second["ids"], ["10", "11", "12"])
        pruned = cs.reconcile("niri", "3", ["11", "12", "99"])
        assert pruned is not None
        self.assertEqual(pruned["ids"], ["11", "12"])
        self.assertTrue(cs.is_active("niri", "3", live=lambda ids: ["12"]))
        self.assertFalse(cs.is_active("niri", "3", live=set()))
        self.assertIsNone(cs.reconcile("niri", "3", []))
        self.assertFalse(Path(cs.state_path("niri", "3")).exists())
        self.assertIsNone(cs.append_id("niri", "3", "13"))
        self.assertIsNone(cs.reconcile("niri", "3", ["13"]))
        self.assertFalse(cs.is_active("niri", "3"))

    def test_session_mismatch_invalidation(self) -> None:
        sock = self.fake_socket("niri.sock")
        os.environ["NIRI_SOCKET"] = sock
        cs.commit("niri", "4", ["10"])
        self.assertTrue(cs.is_active("niri", "4"))
        old = cs.load_state("niri", "4")
        assert old is not None
        os.unlink(sock)
        self.fake_socket("niri.sock")
        self.assertNotEqual(cs.session_fingerprint("niri"), old["session"])
        self.assertFalse(cs.is_active("niri", "4"))
        self.assertIsNone(cs.reconcile("niri", "4", ["10"]))
        self.assertEqual(cs.load_state("niri", "4"), old)

        os.environ["HYPRLAND_INSTANCE_SIGNATURE"] = "sig-A"
        cs.commit("hyprland", "4", ["20"])
        os.environ["HYPRLAND_INSTANCE_SIGNATURE"] = "sig-B"
        self.assertFalse(cs.is_active("hyprland", "4"))

        cs.commit("qtile", "4", ["30"], session="q-tok")
        self.assertTrue(cs.is_active("qtile", "4", session="q-tok"))
        self.assertFalse(cs.is_active("qtile", "4", session="other"))

    def test_empty_missing_ids_inactive(self) -> None:
        self.assertIsNone(cs.load_state("niri", "4"))
        self.assertFalse(cs.is_active("niri", "4"))
        path = Path(cs.state_path("niri", "4"))
        self.put_json(path, {"version": 1, "wm": "niri", "ws_id": "4", "session": "tok", "ids": []})
        state = cs.load_state("niri", "4")
        assert state is not None
        self.assertEqual(state["ids"], [])
        self.assertFalse(cs.is_active("niri", "4"))
        self.assertIsNone(cs.reconcile("niri", "4", ["10"]))
        with self.assertRaises(ValueError):
            cs.commit("niri", "4", ["bad/id"], session="tok")
        with self.assertRaises(ValueError):
            cs.commit("openbox", "4", ["10"])
        self.assertEqual(cs.ws_key({"id": 4, "name": "1:  "}), "4")
        self.assertEqual(cs.ws_key("2: web-dev"), "2_web-dev")
        with self.assertRaises(ValueError):
            cs.ws_key("///")

    def test_invalid_utf8_reads(self) -> None:
        bad = b"\xff\xfe\x80not-json"
        niri_path = Path(cs.state_path("niri", "4"))
        sway_path = Path(cs.state_path("sway", "4"))
        for path in (niri_path, sway_path):
            path.write_bytes(bad)
            path.chmod(0o600)
        self.assertIsNone(cs.load_state("niri", "4"))
        self.assertIsNone(cs.load_state("sway", "4"))
        self.assertIsNone(cs.read_float_layout_state("sway", "4"))
        self.assertFalse(cs.is_active("niri", "4", session="tok"))
        self.assertFalse(cs.is_active("sway", "4", session="tok"))
        self.assertIsNone(cs.append_id("niri", "4", "10", session="tok"))
        self.assertIsNone(cs.prune("sway", "4", ["10"], session="tok"))
        self.assertIsNone(cs.reconcile("niri", "4", ["10"], session="tok"))
        cs.write_float_layout_state("sway", "4", "tabbed", "splith", ["10"], session="tok")
        sway_state = cs.read_float_layout_state("sway", "4")
        assert sway_state is not None
        self.assertEqual(sway_state["ids"], ["10"])
        cs.commit("niri", "4", ["10"], session="tok")
        niri_state = cs.load_state("niri", "4")
        assert niri_state is not None
        self.assertEqual(niri_state["ids"], ["10"])

    def test_append_id_honors_session_mismatch(self) -> None:
        path = Path(cs.state_path("niri", "4"))
        cs.commit("niri", "4", ["10"], session="tok-A")
        before = path.read_text(encoding="utf-8")
        self.assertIsNone(cs.append_id("niri", "4", "11", session="tok-B"))
        self.assertIsNone(cs.append_id("niri", "4", "11"))
        self.assertEqual(path.read_text(encoding="utf-8"), before)
        updated = cs.append_id("niri", "4", "11", session="tok-A")
        assert updated is not None
        self.assertEqual(updated["ids"], ["10", "11"])
        self.assertEqual(json.loads(path.read_text(encoding="utf-8"))["session"], "tok-A")

    def test_prune_api(self) -> None:
        cs.commit("niri", "4", ["10", "11", "12"], session="tok")
        before = Path(cs.state_path("niri", "4")).read_text(encoding="utf-8")
        self.assertIsNone(cs.prune("niri", "4", ["11", "12"], session="other"))
        self.assertEqual(Path(cs.state_path("niri", "4")).read_text(encoding="utf-8"), before)
        kept = cs.prune("niri", "4", ["11", "12", "99"], session="tok")
        assert kept is not None
        self.assertEqual(kept["ids"], ["11", "12"])
        after = cs.load_state("niri", "4")
        assert after is not None
        self.assertEqual(after["ids"], ["11", "12"])
        self.assertIsNone(cs.prune("niri", "4", [], session="tok"))
        self.assertFalse(Path(cs.state_path("niri", "4")).exists())
        self.assertIsNone(cs.prune("niri", "4", ["10"], session="tok"))

    def test_layout_write_rejects_invalid_prior_metadata(self) -> None:
        for wm in ("i3", "sway"):
            with self.subTest(wm=wm):
                path = Path(cs.state_path(wm, "4"))
                base = {
                    "wm": wm,
                    "ws_id": "4",
                    "layout": "tabbed",
                    "split": "splith",
                    "ids": ["30"],
                    "ts": 1,
                }
                for prior in (
                    base | {"version": 2, "session": "s1"},
                    base | {"version": True, "session": 123},
                    base | {"version": 2, "session": "\x01"},
                ):
                    self.put_json(path, prior)
                    self.assertIsNone(cs.load_state(wm, "4"))
                    self.assertIsNone(cs.read_float_layout_state(wm, "4"))
                    cs.write_float_layout_state(wm, "4", "splith", "splitv", ["30"])
                    raw = json.loads(path.read_text(encoding="utf-8"))
                    self.assertEqual(raw["version"], 1)
                    if prior.get("session") == "s1":
                        self.assertEqual(raw.get("session"), "s1")
                    else:
                        self.assertNotIn("session", raw)
                    loaded = cs.load_state(wm, "4")
                    layout_state = cs.read_float_layout_state(wm, "4")
                    assert loaded is not None and layout_state is not None
                    self.assertEqual(loaded["version"], 1)
                    self.assertEqual(layout_state["layout"], "splith")
                with self.assertRaises(wf.ToggleError):
                    cs.write_float_layout_state(wm, "4", "splith", "splitv", ["30"], version=2)
                with self.assertRaises(wf.ToggleError):
                    cs.write_float_layout_state(
                        wm, "4", "splith", "splitv", ["30"], session="bad\x01"
                    )

    def test_session_fallback_rules(self) -> None:
        with self.assertRaises(ValueError):
            cs.commit("niri", "4", ["10"])
        with self.assertRaises(ValueError):
            cs.commit("qtile", "4", ["10"])
        cs.commit("qtile", "4", ["10"], session="q-tok")
        self.assertTrue(cs.is_active("qtile", "4", session="q-tok"))

        # Legacy unstamped state may be rewritten without a fingerprint; it stays unstamped.
        sway_path = Path(cs.state_path("sway", "4"))
        self.put_json(
            sway_path,
            {"wm": "sway", "ws_id": "4", "layout": "tabbed", "split": "splith", "ids": ["10"]},
        )
        kept = cs.prune("sway", "4", ["10", "99"])
        assert kept is not None
        self.assertEqual(kept["session"], "")
        self.assertNotIn("session", json.loads(sway_path.read_text(encoding="utf-8")))

        # Stamped state with no current fingerprint: no hidden fallback, no mutation.
        niri_path = Path(cs.state_path("niri", "4"))
        cs.commit("niri", "4", ["10"], session="tok")
        before = niri_path.read_text(encoding="utf-8")
        self.assertFalse(cs.is_active("niri", "4"))
        self.assertIsNone(cs.append_id("niri", "4", "11"))
        self.assertIsNone(cs.prune("niri", "4", ["10"]))
        with self.assertRaises(ValueError):
            cs.commit("niri", "4", ["10", "11"])
        self.assertEqual(niri_path.read_text(encoding="utf-8"), before)

    def test_fifo_state_rejected_without_hang(self) -> None:
        """A FIFO at state paths must be rejected immediately, never block on open."""
        probe = """
import sys
import wm_cascade.state as cs
import wm_floating.common as wf
wm, ws = sys.argv[1], sys.argv[2]
assert cs.load_state(wm, ws) is None
assert cs.is_active(wm, ws, session="tok") is False
assert cs.append_id(wm, ws, "10", session="tok") is None
assert cs.prune(wm, ws, ["10"], session="tok") is None
assert cs.reconcile(wm, ws, ["10"], session="tok") is None
try:
    cs.clear(wm, ws)
except wf.ToggleError:
    pass
else:
    raise AssertionError("clear did not reject FIFO")
try:
    cs.commit(wm, ws, ["10"], session="tok", layout="tabbed", split="splith")
except wf.ToggleError:
    pass
else:
    raise AssertionError("commit did not reject FIFO")
if wm in cs.LAYOUT_WMS:
    for fn in (cs.read_float_layout_state, cs.clear_float_layout_state):
        try:
            fn(wm, ws)
        except wf.ToggleError:
            pass
        else:
            raise AssertionError(f"{fn.__name__} did not reject FIFO")
    try:
        cs.write_float_layout_state(wm, ws, "tabbed", "splith", ["10"])
    except wf.ToggleError:
        pass
    else:
        raise AssertionError("write_float_layout_state did not reject FIFO")
"""
        env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1"}
        for wm in ("niri", "sway"):
            with self.subTest(wm=wm):
                path = Path(cs.state_path(wm, "4"))
                os.mkfifo(path, 0o600)
                result = subprocess.run(
                    [sys.executable, "-B", "-c", probe, wm, "4"],
                    cwd=SCRIPTS,
                    env=env,
                    capture_output=True,
                    text=True,
                    timeout=3,
                    check=False,
                )
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertTrue(stat.S_ISFIFO(path.lstat().st_mode))
                path.unlink()

    def test_extracted_layout_helpers(self) -> None:
        self.assertFalse(hasattr(wf, "read_float_layout_state"))
        self.assertFalse(hasattr(wf, "_safe_state_file"))
        self.assertEqual(cs.float_layout_ws_id({"id": 4, "name": "1: term"}), "4")
        self.assertEqual(cs.float_layout_ids({"ids": [10, "x"]}), {"10", "x"})
        cs.commit("sway", "4", ["30"], session="s1", layout="tabbed", split="splith")
        self.assertEqual(
            cs.float_layout_state_files("sway"), [str(Path(cs.state_path("sway", "4")))]
        )
        self.assertEqual(cs.float_layout_state_files("i3"), [])


if __name__ == "__main__":
    unittest.main()
