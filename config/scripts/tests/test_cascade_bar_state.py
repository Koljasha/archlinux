#!/usr/bin/env python3
"""Offline tests for the red cascade bar indicator across all five WMs."""

from __future__ import annotations

import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

SCRIPTS = Path(__file__).resolve().parents[1]
CONFIG = Path(__file__).resolve().parents[2]
for path in (str(SCRIPTS), str(CONFIG / "qtile")):
    if path not in sys.path:
        sys.path.insert(0, path)

import wm_cascade.bar_state as cbs
import wm_cascade.state as cs

ENV_KEYS = ("XDG_RUNTIME_DIR", "NIRI_SOCKET", "SWAYSOCK", "I3SOCK", "HYPRLAND_INSTANCE_SIGNATURE")
ICON = ""


def polybar_label(color: str) -> str:
    """Expected Polybar label: 3-space padding and icon underlined in one color."""
    return f"%{{F{color}}}%{{u{color}}}%{{+u}}   {ICON}   %{{-u}}%{{F-}}"


def i3_tree(focused_id: int = 500, other_id: int = 600) -> dict:
    """Minimal i3/sway get_tree fixture with two workspaces on two outputs."""
    return {
        "type": "root",
        "nodes": [
            {
                "type": "output",
                "nodes": [
                    {
                        "type": "workspace",
                        "id": 9401,
                        "name": "1: term",
                        "nodes": [
                            {
                                "type": "con",
                                "id": focused_id,
                                "con_id": focused_id,
                                "window": 0x1234,
                                "app_id": "term",
                                "focused": True,
                            }
                        ],
                        "floating_nodes": [],
                    }
                ],
            },
            {
                "type": "output",
                "nodes": [
                    {
                        "type": "workspace",
                        "id": 9402,
                        "name": "2: web",
                        "nodes": [
                            {
                                "type": "con",
                                "id": other_id,
                                "con_id": other_id,
                                "window": 0x5678,
                                "app_id": "firefox",
                            }
                        ],
                        "floating_nodes": [],
                    }
                ],
            },
        ],
    }


NIRI_WORKSPACES = [{"id": 7, "is_focused": True}, {"id": 8, "is_focused": False}]
NIRI_WINDOWS = [
    {"id": 101, "workspace_id": 7},
    {"id": 102, "workspace_id": 8},
]
HYPR_ACTIVE = {"id": 3, "name": "3"}
HYPR_CLIENTS = [
    {"address": "0xabc", "workspace": {"id": 3}},
    {"address": "0xdef", "workspace": {"id": 4}},
]


def fake_runner(
    wm: str, *, windows: list | None = None, tree: dict | None = None, clients: list | None = None
):
    """Return an injectable JSON runner plus the expected live ids."""
    live = {"niri": ["101"], "hyprland": ["0xabc"], "i3": ["500"], "sway": ["500"]}[wm]
    win_data = NIRI_WINDOWS if windows is None else windows
    tree_data = i3_tree() if tree is None else tree
    clients_data = HYPR_CLIENTS if clients is None else clients

    def run(cmd: list[str]):
        if wm == "niri" and cmd[:3] == ["niri", "msg", "-j"]:
            return NIRI_WORKSPACES if cmd[3] == "workspaces" else win_data
        if wm == "hyprland" and cmd[:2] == ["hyprctl", "-j"]:
            return HYPR_ACTIVE if cmd[2] == "activeworkspace" else clients_data
        if wm in ("i3", "sway") and cmd == [
            "swaymsg" if wm == "sway" else "i3-msg",
            "-t",
            "get_tree",
        ]:
            return tree_data
        return None

    return run, live


class CascadeBarStateTest(unittest.TestCase):
    """Exercise helper logic with isolated XDG_RUNTIME_DIR and fake WM JSON."""

    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="cascade-bar-test-"))
        self.runtime = self.tmp / "runtime"
        self.runtime.mkdir(mode=0o700)
        self.saved_env = {key: os.environ.get(key) for key in ENV_KEYS}
        for key in ENV_KEYS:
            os.environ.pop(key, None)
        os.environ["XDG_RUNTIME_DIR"] = str(self.runtime)
        for var in ("NIRI_SOCKET", "SWAYSOCK", "I3SOCK"):
            path = self.runtime / f"{var.lower()}.sock"
            sock = socket.socket(socket.AF_UNIX)
            sock.bind(str(path))
            sock.close()
            os.environ[var] = str(path)
        os.environ["HYPRLAND_INSTANCE_SIGNATURE"] = "sig-test"

    def tearDown(self) -> None:
        for key, value in self.saved_env.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value
        shutil.rmtree(self.tmp, ignore_errors=True)

    def commit(self, wm: str, ws: str | int, ids: list[str], *, session: str | None = None) -> None:
        if wm in ("i3", "sway"):
            cs.commit(wm, ws, ids, session=session, layout="tabbed", split="splitv")
        else:
            cs.commit(wm, ws, ids, session=session)

    def test_waybar_active_inactive_per_wm(self) -> None:
        for wm, ws in (("niri", 7), ("hyprland", 3), ("sway", 9401)):
            with self.subTest(wm=wm):
                runner, live = fake_runner(wm)
                self.assertEqual(
                    cbs.waybar_output(wm, runner=runner),
                    {"text": ICON, "class": "cascade-inactive"},
                )
                self.commit(wm, ws, live)
                out = cbs.waybar_output(wm, runner=runner)
                self.assertEqual(json.loads(json.dumps(out, ensure_ascii=False)), out)
                self.assertEqual(out, {"text": ICON, "class": "cascade-active"})

    def test_waybar_session_mismatch_and_stale_ids(self) -> None:
        for wm, ws in (("niri", 7), ("hyprland", 3), ("sway", 9401)):
            with self.subTest(wm=wm, case="session"):
                runner, live = fake_runner(wm)
                self.commit(wm, ws, live, session="other-session")
                self.assertEqual(
                    cbs.waybar_output(wm, runner=runner),
                    {"text": ICON, "class": "cascade-inactive"},
                )
                cs.clear(wm, ws)
            with self.subTest(wm=wm, case="stale"):
                runner, _ = fake_runner(wm)
                self.commit(wm, ws, ["99999"])
                self.assertEqual(
                    cbs.waybar_output(wm, runner=runner),
                    {"text": ICON, "class": "cascade-inactive"},
                )

    def test_waybar_missing_or_broken_wm_data(self) -> None:
        for wm, ws in (("niri", 7), ("hyprland", 3), ("sway", 9401)):
            _, live = fake_runner(wm)
            self.commit(wm, ws, live)
            with self.subTest(wm=wm, case="no-data"):
                self.assertEqual(
                    cbs.waybar_output(wm, runner=lambda cmd: None),
                    {"text": ICON, "class": "cascade-inactive"},
                )
            with self.subTest(wm=wm, case="empty-live"):
                if wm == "niri":
                    broken, _ = fake_runner(wm, windows=[])
                elif wm == "hyprland":
                    broken, _ = fake_runner(wm, clients=[])
                else:
                    broken, _ = fake_runner(wm, tree={"type": "root", "nodes": []})
                self.assertEqual(
                    cbs.waybar_output(wm, runner=broken),
                    {"text": ICON, "class": "cascade-inactive"},
                )
            with self.subTest(wm=wm, case="exception"):

                def boom(cmd):
                    raise OSError("socket gone")

                self.assertEqual(
                    cbs.waybar_output(wm, runner=boom), {"text": ICON, "class": "cascade-inactive"}
                )

    def test_malformed_i3_sway_trees(self) -> None:
        malformed = [
            {
                "type": "root",
                "nodes": [
                    {
                        "type": "output",
                        "nodes": [
                            {
                                "type": "workspace",
                                "id": 9401,
                                "name": "1: term",
                                "nodes": [{"window": 123, "focused": True}],
                                "floating_nodes": [],
                            }
                        ],
                    }
                ],
            },
            {
                "type": "root",
                "nodes": "not-a-list",
                "floating_nodes": [
                    {
                        "type": "workspace",
                        "id": 9401,
                        "name": "1: term",
                        "nodes": [{"type": "con", "window": 123, "focused": True}],
                    }
                ],
            },
            [1, 2, 3],
        ]
        for wm in ("i3", "sway"):
            self.commit(wm, 9401, ["500"])
            for bad in malformed:
                with self.subTest(wm=wm, bad=str(bad)[:40]):
                    self.assertEqual(
                        cbs.waybar_output(wm, runner=lambda cmd, b=bad: b),
                        {"text": ICON, "class": "cascade-inactive"},
                    )

    def test_deadline_budget_direct(self) -> None:
        """Deterministic clock: deadline gate blocks query 2 after first query's delay."""
        start = 1000.0
        budget = 0.55
        calls: list[list[str]] = []

        def valid_runner(cmd):
            calls.append(cmd)
            return NIRI_WORKSPACES if cmd[-1] == "workspaces" else NIRI_WINDOWS

        # monotonic calls: deadline start, run #1 start, run #2 after deadline
        clock = SimpleNamespace(
            monotonic=mock.Mock(side_effect=[start, start, start + budget + 0.01])
        )
        with mock.patch.object(cbs, "time", clock):
            self.assertFalse(cbs.cascade_active("niri", runner=valid_runner, budget=budget))
        self.assertEqual(calls, [["niri", "msg", "-j", "workspaces"]])
        self.assertEqual(clock.monotonic.call_count, 3)

        # Default runner: each subprocess timeout is the remaining budget, never a fresh one.
        captured: list[float] = []

        def fake_run(cmd, **kwargs):
            captured.append(kwargs["timeout"])
            return subprocess.CompletedProcess(
                cmd, 0, stdout=json.dumps(NIRI_WORKSPACES), stderr=""
            )

        clock2 = SimpleNamespace(
            monotonic=mock.Mock(side_effect=[start, start + 0.05, start + budget + 0.01])
        )
        with (
            mock.patch.object(cbs, "time", clock2),
            mock.patch.object(cbs.subprocess, "run", side_effect=fake_run),
        ):
            self.assertFalse(cbs.cascade_active("niri", budget=budget))
        self.assertEqual(len(captured), 1)
        self.assertAlmostEqual(captured[0], budget - 0.05, places=6)
        self.assertLessEqual(captured[0], budget)

    def test_i3_and_sway_focused_workspace_from_deepest_node(self) -> None:
        for wm in ("i3", "sway"):
            with self.subTest(wm=wm):
                runner, live = fake_runner(wm)
                self.commit(wm, 9402, ["600"])  # active state on the OTHER workspace
                self.assertEqual(
                    cbs.waybar_output(wm, runner=runner),
                    {"text": ICON, "class": "cascade-inactive"},
                )
                cs.clear(wm, 9402)
                self.commit(wm, 9401, live)
                self.assertEqual(
                    cbs.waybar_output(wm, runner=runner),
                    {"text": ICON, "class": "cascade-active"},
                )

    def test_polybar_markup_from_palette(self) -> None:
        self.assertEqual(cbs._palette_color("red", cbs.DEFAULT_RED), "#bd2c40")
        self.assertEqual(cbs._palette_color("yellow", cbs.DEFAULT_YELLOW), "#ffb52a")
        self.assertEqual(cbs.polybar_output(active=False), polybar_label("#ffb52a"))
        self.assertEqual(cbs.polybar_output(active=True), polybar_label("#bd2c40"))
        custom = self.runtime / "palette.ini"
        custom.write_text("[colors]\nred = #112233\nyellow = #445566\n", encoding="utf-8")
        self.assertEqual(
            cbs.polybar_output(active=True, palette_path=str(custom)),
            polybar_label("#112233"),
        )
        self.assertEqual(
            cbs.polybar_output(active=False, palette_path=str(custom)),
            polybar_label("#445566"),
        )

    def test_polybar_i3_active_inactive_and_session(self) -> None:
        runner, live = fake_runner("i3")
        inactive = polybar_label("#ffb52a")
        active = polybar_label("#bd2c40")
        self.assertEqual(cbs.polybar_output(active=False), inactive)
        self.commit("i3", 9401, live, session="other-session")
        self.assertEqual(
            cbs.polybar_output(active=cbs.cascade_active("i3", runner=runner)), inactive
        )
        cs.clear("i3", 9401)
        self.commit("i3", 9401, ["99999"])  # stale id: no live window survives
        self.assertEqual(
            cbs.polybar_output(active=cbs.cascade_active("i3", runner=runner)), inactive
        )
        cs.clear("i3", 9401)
        self.commit("i3", 9401, live)
        self.assertEqual(cbs.polybar_output(active=cbs.cascade_active("i3", runner=runner)), active)


class CascadeBarCliTest(unittest.TestCase):
    """Run the helper CLI end-to-end with fake WM executables on PATH."""

    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="cascade-bar-cli-"))
        self.runtime = self.tmp / "runtime"
        self.runtime.mkdir(mode=0o700)
        self.bin = self.tmp / "bin"
        self.bin.mkdir()
        self.fixture = self.tmp / "fixture.json"
        self.fixture.write_text("{}", encoding="utf-8")
        stub = self.bin / "wm-stub"
        stub.write_text(
            "#!/usr/bin/env python3\n"
            "import json, os, sys\n"
            "with open(os.environ['FAKE_WM_FIXTURE'], encoding='utf-8') as f:\n"
            "    data = json.load(f)\n"
            "key = os.path.basename(sys.argv[0]) + ' ' + ' '.join(sys.argv[1:])\n"
            "sleep = data.get('sleep', 0)\n"
            "if isinstance(sleep, dict):\n"
            "    sleep = sleep.get(key, 0)\n"
            "if sleep:\n"
            "    import time; time.sleep(sleep)\n"
            "print(json.dumps(data.get(key, {})))\n",
            encoding="utf-8",
        )
        stub.chmod(0o755)
        for name in ("niri", "hyprctl", "i3-msg", "swaymsg"):
            os.symlink(stub, self.bin / name)
        self.saved_env = {
            key: os.environ.get(key) for key in (*ENV_KEYS, "PATH", "FAKE_WM_FIXTURE")
        }
        for key in ENV_KEYS:
            os.environ.pop(key, None)
        os.environ["XDG_RUNTIME_DIR"] = str(self.runtime)
        os.environ["PATH"] = f"{self.bin}:{self.saved_env['PATH'] or ''}"
        os.environ["FAKE_WM_FIXTURE"] = str(self.fixture)
        for var in ("NIRI_SOCKET", "SWAYSOCK", "I3SOCK"):
            path = self.runtime / f"{var.lower()}.sock"
            sock = socket.socket(socket.AF_UNIX)
            sock.bind(str(path))
            sock.close()
            os.environ[var] = str(path)
        os.environ["HYPRLAND_INSTANCE_SIGNATURE"] = "sig-test"
        self.script = str(SCRIPTS / "wm-cascade.sh")

    def tearDown(self) -> None:
        for key, value in self.saved_env.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value
        shutil.rmtree(self.tmp, ignore_errors=True)

    def call(self, *args: str) -> subprocess.CompletedProcess:
        return subprocess.run(
            [self.script, "bar-state", *args],
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )

    def test_cli_all_waybar_wms_and_polybar(self) -> None:
        tree = i3_tree()
        self.fixture.write_text(
            json.dumps(
                {
                    "niri msg -j workspaces": NIRI_WORKSPACES,
                    "niri msg -j windows": NIRI_WINDOWS,
                    "hyprctl -j activeworkspace": HYPR_ACTIVE,
                    "hyprctl -j clients": HYPR_CLIENTS,
                    "i3-msg -t get_tree": tree,
                    "swaymsg -t get_tree": tree,
                }
            ),
            encoding="utf-8",
        )
        cases = {
            "niri": (7, "101", ("waybar", "niri")),
            "hyprland": (3, "0xabc", ("waybar", "hyprland")),
            "i3": (9401, "500", ("polybar", "i3")),
            "sway": (9401, "500", ("waybar", "sway")),
        }
        active_waybar = {"text": ICON, "class": "cascade-active"}
        inactive_waybar = json.dumps(
            {"text": ICON, "class": "cascade-inactive"}, ensure_ascii=False
        )
        active_polybar = polybar_label("#bd2c40")
        inactive_polybar = polybar_label("#ffb52a")
        for wm, (ws, win_id, args) in cases.items():
            with self.subTest(wm=wm):
                extra = {"layout": "tabbed", "split": "splitv"} if wm in ("i3", "sway") else {}
                cs.commit(wm, ws, [win_id], **extra)
                result = self.call(*args)
                self.assertEqual(result.returncode, 0, result.stderr)
                if args[0] == "polybar":
                    self.assertEqual(result.stdout.strip(), active_polybar)
                else:
                    self.assertEqual(json.loads(result.stdout), active_waybar)
                cs.clear(wm, ws)
                result = self.call(*args)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(
                    result.stdout.strip(),
                    inactive_polybar if args[0] == "polybar" else inactive_waybar,
                )
                if wm == "i3":
                    cs.commit("i3", ws, ["99999"], layout="tabbed", split="splitv")
                    result = self.call("polybar", "i3")
                    self.assertEqual(result.returncode, 0, result.stderr)
                    self.assertEqual(result.stdout.strip(), inactive_polybar)
                    cs.clear("i3", ws)

    def test_cli_timeout_and_bad_args(self) -> None:
        inactive_waybar = {"text": ICON, "class": "cascade-inactive"}
        # Load-robust CLI sanity bound; tight deadline is asserted directly in
        # CascadeBarStateTest.test_deadline_budget_direct.
        self.fixture.write_text(json.dumps({"sleep": 5}), encoding="utf-8")
        for args in (("waybar", "niri"), ("waybar", "hyprland"), ("waybar", "sway")):
            with self.subTest(args=args):
                start = time.monotonic()
                result = self.call(*args)
                elapsed = time.monotonic() - start
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(json.loads(result.stdout), inactive_waybar)
                self.assertLess(elapsed, 2.5)
        # First query succeeds slowly; second hangs -> remaining budget still bounds it.
        self.fixture.write_text(
            json.dumps(
                {
                    "sleep": {"hyprctl -j activeworkspace": 0.2, "hyprctl -j clients": 5},
                    "hyprctl -j activeworkspace": HYPR_ACTIVE,
                }
            ),
            encoding="utf-8",
        )
        start = time.monotonic()
        result = self.call("waybar", "hyprland")
        elapsed = time.monotonic() - start
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout), inactive_waybar)
        self.assertLess(elapsed, 2.5)
        self.assertEqual(self.call("waybar", "openbox").returncode, 2)
        self.assertEqual(self.call("polybar", "sway").returncode, 2)

    def test_cli_missing_executable(self) -> None:
        empty = self.tmp / "empty-bin"
        empty.mkdir()
        # Keep system tools for the wrapper interpreter, but hide fake WM CLIs.
        os.environ["PATH"] = "/usr/bin"
        self.assertIsNone(cbs._run_json(["nonexistent-wm-cli-for-test"], 0.1))
        for args in (("polybar", "i3"), ("waybar", "niri"), ("waybar", "sway")):
            with self.subTest(args=args):
                result = self.call(*args)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(
                    result.stdout.strip(),
                    polybar_label("#ffb52a")
                    if args[0] == "polybar"
                    else json.dumps(
                        {"text": ICON, "class": "cascade-inactive"}, ensure_ascii=False
                    ),
                )


class QtileIndicatorTest(unittest.TestCase):
    """Offline checks for the Qtile bar indicator helper and markup."""

    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="cascade-qtile-bar-"))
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

    def test_qtile_helper_and_markup(self) -> None:
        import bar  # ty: ignore[import-not-found]
        import common  # ty: ignore[import-not-found]

        group = SimpleNamespace(name="group-a", windows=[SimpleNamespace(wid=77)])
        qtile_obj = SimpleNamespace(current_group=group)
        with (
            mock.patch.object(common, "_QTILE_SESSION", "qtile-test"),
            mock.patch.object(common, "qtile", qtile_obj),
            mock.patch.object(bar, "cascade_active_now", common.cascade_active_now),
        ):
            self.assertFalse(common.cascade_active_now())  # real no-arg path
            self.assertEqual(bar._cascade_indicator(), f"<span color='#ffb52a'>{ICON}</span>")
            cs.commit("qtile", group.name, ["77"], session="qtile-test")
            self.assertTrue(common.cascade_active_now())
            self.assertEqual(bar._cascade_indicator(), f"<span color='#bd2c40'>{ICON}</span>")
            cs.clear("qtile", group.name)
            cs.commit("qtile", group.name, ["77"], session="other-session")
            self.assertFalse(common.cascade_active_now())
            self.assertEqual(bar._cascade_indicator(), f"<span color='#ffb52a'>{ICON}</span>")
            cs.clear("qtile", group.name)
            cs.commit("qtile", group.name, ["999"], session="qtile-test")
            self.assertFalse(common.cascade_active_now())
            self.assertEqual(bar._cascade_indicator(), f"<span color='#ffb52a'>{ICON}</span>")

    def test_qtile_bar_widget_config(self) -> None:
        """Plain MyGenPollText, no custom draw/underline, click and sizing intact."""
        import bar  # ty: ignore[import-not-found]

        widgets = [
            w for w in bar.my_bar.widgets if getattr(w, "func", None) is bar._cascade_indicator
        ]
        self.assertEqual(len(widgets), 1)
        widget_obj = widgets[0]
        self.assertIs(type(widget_obj), bar.MyGenPollText)
        self.assertEqual(widget_obj.update_interval, 0.5)
        self.assertEqual(widget_obj.padding, 1)
        self.assertIn("Button1", widget_obj.mouse_callbacks)
        self.assertNotIn("draw", type(widget_obj).__dict__)
        with mock.patch.object(bar, "cascade_active_now", return_value=True):
            self.assertEqual(widget_obj.poll(), f"<span color='#bd2c40'>{ICON}</span>")
        with mock.patch.object(bar, "cascade_active_now", return_value=False):
            self.assertEqual(widget_obj.poll(), f"<span color='#ffb52a'>{ICON}</span>")


if __name__ == "__main__":
    unittest.main()
