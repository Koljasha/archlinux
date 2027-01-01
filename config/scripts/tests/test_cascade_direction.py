#!/usr/bin/env python3
"""Offline tests for cascade direction driven by durable cascade state."""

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

ENV_KEYS = (
    "XDG_RUNTIME_DIR",
    "NIRI_SOCKET",
    "SWAYSOCK",
    "I3SOCK",
    "HYPRLAND_INSTANCE_SIGNATURE",
    "FAKE_WM_STATE",
    "FAKE_WM_FAIL",
    "FAKE_HYPR_STATE",
    "FAKE_HYPR_FAIL",
    "FAKE_HYPR_UNSAFE_STATE",
    "FAKE_NIRI_STATE",
    "FAKE_NIRI_FAIL",
    "PYTHONDONTWRITEBYTECODE",
)

HYPR_CLI = """#!/usr/bin/env python3
import json, os, sys
path = os.environ["FAKE_HYPR_STATE"]
with open(path, encoding="utf-8") as handle:
    data = json.load(handle)
args = sys.argv[1:]
if args and args[0] in ("clients", "activeworkspace", "activewindow", "monitors") and "-j" in args:
    print(json.dumps(data[args[0]]))
    sys.exit(0)
if args[:1] == ["eval"]:
    lua = " ".join(args[1:])
    data.setdefault("log", []).append(lua)
    unsafe = os.environ.get("FAKE_HYPR_UNSAFE_STATE")
    if unsafe and 'action = "disable"' in lua and os.path.isfile(unsafe):
        os.chmod(unsafe, 0o644)
    fail = os.environ.get("FAKE_HYPR_FAIL", "")
    print(f"error: {fail}" if fail and fail in lua else "ok")
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(data, handle)
    sys.exit(0)
sys.exit(2)
"""

NIRI_CLI = """#!/usr/bin/env python3
import json, os, sys
path = os.environ["FAKE_NIRI_STATE"]
with open(path, encoding="utf-8") as handle:
    data = json.load(handle)
args = sys.argv[1:]
if args[:2] == ["msg", "--json"]:
    print(json.dumps(data.get(args[2], {})))
    sys.exit(0)
if args[:2] == ["msg", "action"]:
    action = " ".join(args[2:])
    data.setdefault("log", []).append(action)
    fail = os.environ.get("FAKE_NIRI_FAIL", "")
    if fail and fail in action:
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(data, handle)
        sys.stderr.write("fake niri action failure\\n")
        sys.exit(1)
    rest = args[2:]
    wid = rest[rest.index("--id") + 1] if "--id" in rest else None
    for win in data.get("windows", []):
        if wid is not None and str(win.get("id")) == str(wid):
            if "move-window-to-floating" in action:
                win["is_floating"] = True
            elif "move-window-to-tiling" in action:
                win["is_floating"] = False
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(data, handle)
    sys.exit(0)
sys.exit(2)
"""


def i3_window(
    con_id: int, sway: bool, *, floating: bool = False, focused: bool = False
) -> dict[str, Any]:
    """Build a participating i3/sway window node."""
    app = "Alacritty"
    node: dict[str, Any] = {
        "type": "floating_con" if floating else "con",
        "id": con_id,
        "name": "~",
        "layout": "none" if sway else "splith",
        "floating": "user_on" if floating else "auto_off",
        "focused": focused,
        "fullscreen_mode": 0,
        "window_properties": {"class": app, "instance": app, "title": "~"},
    }
    if sway:
        node["app_id"] = app
    else:
        node["window"] = 1000 + con_id
    return node


def i3_tree(
    tool: str, tiled: list[int], floating: list[int], *, layout: str = "tabbed"
) -> dict[str, Any]:
    """Build an i3/sway tree with the given tiled and floating window ids."""
    sway = tool == "swaymsg"
    container = {
        "type": "con",
        "id": 90,
        "layout": layout,
        "floating": "auto_off",
        "focused": bool(tiled),
        "nodes": [i3_window(cid, sway, focused=idx == 0) for idx, cid in enumerate(tiled)],
    }
    ws: dict[str, Any] = {
        "type": "workspace",
        "id": 4,
        "name": "1:  ",
        "layout": "splith",
        "output": "eDP-1",
        "focused": False,
        "nodes": [container],
        "floating_nodes": [
            i3_window(cid, sway, floating=True, focused=not tiled and idx == 0)
            for idx, cid in enumerate(floating)
        ],
    }
    output = {
        "type": "output",
        "name": "eDP-1",
        "rect": {"x": 0, "y": 0, "width": 1920, "height": 1080},
        "nodes": [ws],
    }
    return {"type": "root", "layout": "none", "nodes": [output]}


def hypr_client(
    address: str, *, ws: int = 2, floating: bool = False, cls: str = "Alacritty"
) -> dict[str, Any]:
    """Build a participating Hyprland client."""
    return {
        "address": address,
        "workspace": {"id": ws, "type": "normal"},
        "floating": floating,
        "class": cls,
        "initialClass": cls,
        "title": "~",
        "initialTitle": "~",
        "hidden": False,
        "fullscreen": False,
        "fullscreenClient": False,
        "monitor": 0,
        "size": [100, 100],
        "at": [0, 0],
    }


def niri_window(
    win_id: int, *, ws: int = 3, floating: bool = False, focused: bool = False
) -> dict[str, Any]:
    """Build a participating Niri window."""
    return {
        "id": win_id,
        "workspace_id": ws,
        "is_floating": floating,
        "is_focused": focused,
        "app_id": "Alacritty",
        "title": "~",
    }


class DirectionTest(unittest.TestCase):
    """Run wm-floating.sh toggle-all against fake CLIs inside an isolated runtime."""

    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="cascade-direction-test-"))
        self.runtime = self.tmp / "runtime"
        self.runtime.mkdir(mode=0o700)
        self.bin = self.tmp / "bin"
        self.bin.mkdir()
        self.saved_env = {key: os.environ.get(key) for key in ENV_KEYS}
        for key in ENV_KEYS:
            os.environ.pop(key, None)
        os.environ["XDG_RUNTIME_DIR"] = str(self.runtime)
        os.environ["PYTHONDONTWRITEBYTECODE"] = "1"
        self.env = os.environ.copy()
        self.env["PATH"] = f"{self.bin}{os.pathsep}{self.env.get('PATH', '')}"
        self.install_wrappers()

    def tearDown(self) -> None:
        for key, value in self.saved_env.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value
        shutil.rmtree(self.tmp, ignore_errors=True)

    def install_wrappers(self) -> None:
        """Install fake swaymsg/i3-msg wrappers over tests/fake_wmmsg.py."""
        fake = SCRIPTS / "tests" / "fake_wmmsg.py"
        for tool in ("swaymsg", "i3-msg"):
            path = self.bin / tool
            path.write_text(
                f'#!/usr/bin/env bash\nexec python3 -B "{fake}" "{tool}" "$FAKE_WM_STATE" "$@"\n',
                encoding="utf-8",
            )
            path.chmod(0o700)
        for name, source in (("hyprctl", HYPR_CLI), ("niri", NIRI_CLI)):
            path = self.bin / name
            path.write_text(source, encoding="utf-8")
            path.chmod(0o700)

    def set_env(self, key: str, value: str) -> None:
        """Set an env var for both in-process helpers and subprocesses."""
        os.environ[key] = value
        self.env[key] = value

    def fake_socket(self, name: str) -> str:
        """Bind a private Unix socket to serve as a stable session fingerprint."""
        path = str(self.runtime / name)
        sock = socket.socket(socket.AF_UNIX)
        try:
            sock.bind(path)
        finally:
            sock.close()
        return path

    def put_json(self, path: Path, payload: Any) -> None:
        path.write_text(json.dumps(payload), encoding="utf-8")

    def script(
        self, *args: str, extra_env: dict[str, str] | None = None
    ) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [str(SCRIPTS / "wm-floating.sh"), "toggle-all", *args],
            env={**self.env, **(extra_env or {})},
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )

    def read_json(self, path: Path) -> dict[str, Any]:
        return json.loads(path.read_text(encoding="utf-8"))

    def atomic_cmds(self, log: list[list[str]]) -> list[str]:
        return [part.strip() for _, joined in log for part in joined.split(";") if part.strip()]


class I3SwayDirectionTest(DirectionTest):
    """Direction decisions for i3/sway over the shared fake get_tree/command CLI."""

    def setUp(self) -> None:
        super().setUp()
        self.state_file = self.tmp / "wm.json"
        self.env["FAKE_WM_STATE"] = str(self.state_file)

    def set_tree(
        self, tool: str, tiled: list[int], floating: list[int], layout: str = "tabbed"
    ) -> None:
        self.put_json(
            self.state_file,
            {
                "tree": i3_tree(tool, tiled, floating, layout=layout),
                "outputs": [
                    {"name": "eDP-1", "rect": {"x": 0, "y": 0, "width": 1920, "height": 1080}}
                ],
                "log": [],
                "next_id": 100,
            },
        )

    def assert_no_state(self, wm: str) -> None:
        self.assertFalse(Path(cs.state_path(wm, "4")).exists())

    def test_active_state_with_new_tiled_window_unfloats_all_and_clears(self) -> None:
        sock = self.fake_socket("sway.sock")
        self.set_env("SWAYSOCK", sock)
        self.set_tree("swaymsg", [30, 31], [])
        first = self.script("sway")
        self.assertEqual(first.returncode, 0, first.stderr)
        saved = cs.load_state("sway", "4")
        assert saved is not None
        self.assertEqual(
            (saved["version"], saved["session"], saved["layout"], saved["split"]),
            (1, cs.session_fingerprint("sway"), "tabbed", "splith"),
        )
        self.assertEqual(set(saved["ids"]), {"30", "31"})

        # A new tiled window appeared while cascade state is active.
        data = self.read_json(self.state_file)
        ws = data["tree"]["nodes"][0]["nodes"][0]
        ws["nodes"].append(i3_window(40, True))
        self.put_json(self.state_file, data)
        data = self.read_json(self.state_file)
        data["log"] = []
        self.put_json(self.state_file, data)

        second = self.script("sway")
        self.assertEqual(second.returncode, 0, second.stderr)
        cmds = self.atomic_cmds(self.read_json(self.state_file)["log"])
        disables = [cmd for cmd in cmds if "floating disable" in cmd]
        self.assertEqual(len(disables), 3)
        self.assertFalse(any("floating enable" in cmd for cmd in cmds))
        self.assertTrue(any('con_id="40"] floating disable' in cmd for cmd in disables))
        self.assertEqual(cmds[-1], "layout tabbed")
        self.assert_no_state("sway")

    def test_no_state_with_tiled_window_cascades_and_writes_state(self) -> None:
        sock = self.fake_socket("i3.sock")
        self.set_env("I3SOCK", sock)
        self.set_tree("i3-msg", [30, 31], [])
        result = self.script("i3")
        self.assertEqual(result.returncode, 0, result.stderr)
        cmds = self.atomic_cmds(self.read_json(self.state_file)["log"])
        self.assertEqual(sum("floating enable" in cmd for cmd in cmds), 2)
        saved = cs.load_state("i3", "4")
        assert saved is not None
        self.assertEqual(saved["version"], 1)
        self.assertEqual(saved["session"], cs.session_fingerprint("i3"))
        self.assertEqual((saved["layout"], saved["split"]), ("tabbed", "splith"))
        self.assertEqual(set(saved["ids"]), {"30", "31"})
        self.assertEqual(stat.S_IMODE(Path(cs.state_path("i3", "4")).lstat().st_mode), 0o600)

    def test_no_state_all_floating_unfloats_without_writing_state(self) -> None:
        self.set_tree("swaymsg", [], [30, 31])
        result = self.script("sway")
        self.assertEqual(result.returncode, 0, result.stderr)
        cmds = self.atomic_cmds(self.read_json(self.state_file)["log"])
        self.assertEqual(sum("floating disable" in cmd for cmd in cmds), 2)
        self.assertFalse(any("floating enable" in cmd for cmd in cmds))
        self.assertFalse(any(cmd.startswith("layout ") for cmd in cmds))
        self.assert_no_state("sway")

    def test_failure_clears_state_for_both_directions(self) -> None:
        sock = self.fake_socket("sway.sock")
        self.set_env("SWAYSOCK", sock)
        # Activation failure clears state.
        self.set_tree("swaymsg", [30, 31], [])
        failed = self.script("sway", extra_env={"FAKE_WM_FAIL": "floating enable"})
        self.assertNotEqual(failed.returncode, 0)
        self.assert_no_state("sway")

        # Deactivation failure clears state even with a newly opened tiled window.
        self.set_tree("swaymsg", [30, 31], [])
        self.assertEqual(self.script("sway").returncode, 0)
        data = self.read_json(self.state_file)
        data["tree"]["nodes"][0]["nodes"][0]["nodes"].append(i3_window(40, True))
        data["log"] = []
        self.put_json(self.state_file, data)
        failed = self.script("sway", extra_env={"FAKE_WM_FAIL": "floating disable"})
        self.assertNotEqual(failed.returncode, 0)
        self.assert_no_state("sway")


class HyprlandDirectionTest(DirectionTest):
    """Direction decisions for Hyprland over a fake hyprctl CLI."""

    def setUp(self) -> None:
        super().setUp()
        self.state_file = self.tmp / "hypr.json"
        self.set_env("FAKE_HYPR_STATE", str(self.state_file))
        self.set_env("HYPRLAND_INSTANCE_SIGNATURE", "sig-hypr-test")
        self.set_clients([hypr_client("0xaaa"), hypr_client("0xbbb")], active="0xaaa")

    def set_clients(
        self,
        clients: list[dict[str, Any]],
        *,
        active: str = "0xaaa",
        ws: int = 2,
        log: list[str] | None = None,
    ) -> None:
        active_win = next((c for c in clients if c["address"] == active), {})
        self.put_json(
            self.state_file,
            {
                "clients": clients,
                "activeworkspace": {"id": ws, "name": "2"},
                "activewindow": active_win,
                "monitors": [{"id": 0, "name": "DP-1", "width": 1920, "height": 1080}],
                "log": log or [],
            },
        )

    def evals(self) -> list[str]:
        return self.read_json(self.state_file)["log"]

    def test_active_state_with_new_tiled_window_unfloats_all_and_clears(self) -> None:
        session = cs.session_fingerprint("hyprland")
        record = cs.commit("hyprland", 2, ["0xaaa", "0xbbb"], session=session)
        self.assertEqual(record["ws_id"], "2")
        self.assertEqual(Path(cs.state_path("hyprland", 2)).name, "cascade-state-hyprland-2.json")
        self.set_clients(
            [
                hypr_client("0xaaa", floating=True),
                hypr_client("0xbbb", floating=True),
                hypr_client("0xccc", floating=False),
            ],
            log=[],
        )
        result = self.script("hyprland")
        self.assertEqual(result.returncode, 0, result.stderr)
        evals = self.evals()
        disables = sum(lua.count('action = "disable"') for lua in evals)
        self.assertEqual(disables, 3)
        self.assertFalse(any('action = "enable"' in lua for lua in evals))
        self.assertTrue(
            any('action = "disable"' in lua and "address:0xccc" in lua for lua in evals)
        )
        self.assertFalse(Path(cs.state_path("hyprland", 2)).exists())

    def test_no_state_with_tiled_window_cascades_and_writes_state(self) -> None:
        self.set_clients(
            [
                hypr_client("0xaaa"),
                hypr_client("0xbbb"),
                hypr_client("0xexc", cls="gnome-calculator"),
            ],
            log=[],
        )
        result = self.script("hyprland")
        self.assertEqual(result.returncode, 0, result.stderr)
        evals = self.evals()
        self.assertTrue(any('action = "enable"' in lua for lua in evals))
        self.assertFalse(any("0xexc" in lua for lua in evals))
        saved = cs.load_state("hyprland", 2)
        assert saved is not None
        self.assertEqual(saved["version"], 1)
        self.assertEqual(saved["session"], "sig-hypr-test")
        self.assertEqual(set(saved["ids"]), {"0xaaa", "0xbbb"})
        self.assertIn("ts", json.loads(Path(cs.state_path("hyprland", 2)).read_text()))

    def test_failure_clears_state(self) -> None:
        self.set_clients([hypr_client("0xaaa", floating=True)], log=[])
        cs.commit("hyprland", 2, ["0xaaa"], session="sig-hypr-test")
        result = self.script("hyprland", extra_env={"FAKE_HYPR_FAIL": "disable"})
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse(Path(cs.state_path("hyprland", 2)).exists())

    def test_cascade_publishes_lua_global(self) -> None:
        self.set_clients([hypr_client("0xaaa"), hypr_client("0xbbb")], log=[])
        result = self.script("hyprland")
        self.assertEqual(result.returncode, 0, result.stderr)
        syncs = [lua for lua in self.evals() if "_G.hypr_cascade" in lua and "session" in lua]
        self.assertEqual(len(syncs), 1)
        self.assertIn('session == "sig-hypr-test"', syncs[0])
        self.assertIn('["0xaaa"] = true', syncs[0])
        self.assertIn('["0xbbb"] = true', syncs[0])

    def test_unfloat_clears_lua_global(self) -> None:
        self.set_clients([hypr_client("0xaaa", floating=True)], log=[])
        cs.commit("hyprland", 2, ["0xaaa"], session="sig-hypr-test")
        result = self.script("hyprland")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue(any('_G.hypr_cascade.ids["2"] = nil' in lua for lua in self.evals()))
        self.assertFalse(Path(cs.state_path("hyprland", 2)).exists())

    def test_clear_eval_runs_even_if_state_clear_raises(self) -> None:
        self.set_clients([hypr_client("0xaaa", floating=True)], log=[])
        cs.commit("hyprland", 2, ["0xaaa"], session="sig-hypr-test")
        state_path = Path(cs.state_path("hyprland", 2))
        result = self.script(
            "hyprland",
            extra_env={
                "FAKE_HYPR_FAIL": "disable",
                "FAKE_HYPR_UNSAFE_STATE": str(state_path),
            },
        )
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("unsafe state file", result.stderr)
        self.assertTrue(any('_G.hypr_cascade.ids["2"] = nil' in lua for lua in self.evals()))


class NiriDirectionTest(DirectionTest):
    """Direction decisions for Niri over a fake niri CLI."""

    def setUp(self) -> None:
        super().setUp()
        self.niri_sock = self.fake_socket("niri.sock")
        self.set_env("NIRI_SOCKET", self.niri_sock)
        self.state_file = self.tmp / "niri.json"
        self.set_env("FAKE_NIRI_STATE", str(self.state_file))
        self.set_windows([niri_window(10, focused=True), niri_window(11)])

    def set_windows(self, windows: list[dict[str, Any]], *, log: list[str] | None = None) -> None:
        self.put_json(
            self.state_file,
            {
                "windows": windows,
                "workspaces": [{"id": 3, "is_focused": True}],
                "focused-output": {"logical": {"width": 1920, "height": 1080}},
                "log": log or [],
            },
        )

    def actions(self) -> list[str]:
        return self.read_json(self.state_file)["log"]

    def test_active_state_with_new_tiled_window_unfloats_all_and_clears(self) -> None:
        cs.commit("niri", 3, ["10", "11"], session=cs.session_fingerprint("niri"))
        self.set_windows(
            [
                niri_window(10, floating=True, focused=True),
                niri_window(11, floating=True),
                niri_window(12),
            ],
            log=[],
        )
        result = self.script("niri")
        self.assertEqual(result.returncode, 0, result.stderr)
        actions = self.actions()
        self.assertFalse(any("move-window-to-floating" in action for action in actions))
        tiles = [action for action in actions if "move-window-to-tiling" in action]
        self.assertTrue(any("--id 10" in action for action in tiles))
        self.assertTrue(any("--id 11" in action for action in tiles))
        self.assertTrue(any("--id 12" in action for action in tiles))
        self.assertFalse(Path(cs.state_path("niri", 3)).exists())

    def test_no_state_with_tiled_window_cascades_and_writes_state(self) -> None:
        result = self.script("niri")
        self.assertEqual(result.returncode, 0, result.stderr)
        actions = self.actions()
        self.assertEqual(sum("move-window-to-floating" in action for action in actions), 2)
        saved = cs.load_state("niri", 3)
        assert saved is not None
        self.assertEqual(saved["version"], 1)
        self.assertEqual(saved["session"], cs.session_fingerprint("niri"))
        self.assertEqual(set(saved["ids"]), {"10", "11"})

    def test_failure_clears_state(self) -> None:
        self.set_windows([niri_window(10), niri_window(11)], log=[])
        failed = self.script("niri", extra_env={"FAKE_NIRI_FAIL": "move-floating-window"})
        self.assertNotEqual(failed.returncode, 0)
        self.assertFalse(Path(cs.state_path("niri", 3)).exists())


if __name__ == "__main__":
    unittest.main()
