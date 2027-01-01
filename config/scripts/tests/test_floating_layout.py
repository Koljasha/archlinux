#!/usr/bin/env python3
"""Offline tests for i3/sway cascade layout preservation and W-w while floating."""

from __future__ import annotations

import json
import os
import shutil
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
import wm_floating.i3 as wfi3

TAB_GLYPH = "\uf0c9"
SPLIT_GLYPH = "\uf0db"


def make_window(
    con_id: int,
    sway: bool,
    *,
    focused: bool = False,
    floating: bool = False,
    fullscreen: bool = False,
    excluded: bool = False,
    app: str | None = None,
) -> dict[str, Any]:
    """Build a fake i3/sway window node."""
    app = app or ("gnome-calculator" if excluded else "Alacritty")
    node: dict[str, Any] = {
        "type": "floating_con" if floating else "con",
        "id": con_id,
        "name": "~",
        # i3 leaf windows carry "splith"; Sway uses "none".
        "layout": "none" if sway else "splith",
        "floating": "user_on" if floating else "auto_off",
        "focused": focused,
        "fullscreen_mode": 1 if fullscreen else 0,
        "window_properties": {"class": app, "instance": app, "title": "~"},
    }
    if sway:
        node["app_id"] = app
    else:
        node["window"] = 1000 + con_id
    return node


def make_tree(
    tool: str,
    layout: str = "tabbed",
    extras: list[tuple[dict[str, Any], str]] | None = None,
) -> dict[str, Any]:
    """Build a fake tree with two tiled windows in a container of the given layout."""
    sway = tool == "swaymsg"
    w1 = make_window(30, sway, focused=True)
    w2 = make_window(31, sway)
    container = {
        "type": "con",
        "id": 32,
        "name": None,
        "layout": layout,
        "floating": "auto_off",
        "focused": True,
        "nodes": [w1, w2],
    }
    ws: dict[str, Any] = {
        "type": "workspace",
        "id": 4,
        "name": "1:  ",
        "layout": "splith",
        "output": "eDP-1",
        "focused": False,
        "nodes": [container],
        "floating_nodes": [],
    }
    for extra, where in extras or []:
        ws.setdefault(where, []).append(extra)
    output = {
        "type": "output",
        "name": "eDP-1",
        "rect": {"x": 0, "y": 0, "width": 1920, "height": 1080},
        "nodes": [ws],
    }
    return {"type": "root", "layout": "none", "nodes": [output]}


def make_direct_tree(tool: str, layout: str = "tabbed") -> dict[str, Any]:
    """Build a tree where windows are direct children of the workspace."""
    sway = tool == "swaymsg"
    ws: dict[str, Any] = {
        "type": "workspace",
        "id": 4,
        "name": "1:  ",
        "layout": layout,
        "output": "eDP-1",
        "focused": False,
        "nodes": [make_window(30, sway, focused=True), make_window(31, sway)],
        "floating_nodes": [],
    }
    output = {
        "type": "output",
        "name": "eDP-1",
        "rect": {"x": 0, "y": 0, "width": 1920, "height": 1080},
        "nodes": [ws],
    }
    return {"type": "root", "layout": "none", "nodes": [output]}


def make_multi_tree(
    tool: str,
    *,
    excluded_layout: str = "splitv",
    focused_excluded: bool = False,
    fullscreen_focus: bool = False,
) -> dict[str, Any]:
    """Build a multi-container tree with excluded, fullscreen and normal windows."""
    sway = tool == "swaymsg"
    calc = make_window(40, sway, excluded=True, app="gnome-calculator", focused=focused_excluded)
    w1 = make_window(30, sway, focused=not (focused_excluded or fullscreen_focus))
    w2 = make_window(31, sway)
    fs = make_window(41, sway, fullscreen=True, focused=fullscreen_focus)
    ws: dict[str, Any] = {
        "type": "workspace",
        "id": 4,
        "name": "1:  ",
        "layout": "splitv",
        "output": "eDP-1",
        "focused": False,
        "nodes": [
            {
                "type": "con",
                "id": 50,
                "layout": excluded_layout,
                "floating": "auto_off",
                "nodes": [calc],
            },
            {
                "type": "con",
                "id": 51,
                "layout": "tabbed",
                "floating": "auto_off",
                "nodes": [w1, w2],
            },
            fs,
        ],
        "floating_nodes": [],
    }
    output = {
        "type": "output",
        "name": "eDP-1",
        "rect": {"x": 0, "y": 0, "width": 1920, "height": 1080},
        "nodes": [ws],
    }
    return {"type": "root", "layout": "none", "nodes": [output]}


class FloatingLayoutTest(unittest.TestCase):
    """Exercise the real scripts against stateful fake swaymsg/i3-msg CLIs."""

    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="floating-layout-test-"))
        self.runtime = self.tmp / "runtime"
        self.runtime.mkdir(mode=0o700)
        self.bin = self.tmp / "bin"
        self.bin.mkdir()
        self.state_file = self.tmp / "wm.json"
        fake = SCRIPTS / "tests" / "fake_wmmsg.py"
        for name, tool in (("swaymsg", "swaymsg"), ("i3-msg", "i3-msg")):
            path = self.bin / name
            path.write_text(
                f'#!/usr/bin/env bash\nexec python3 -B "{fake}" "{tool}" "$FAKE_WM_STATE" "$@"\n',
                encoding="utf-8",
            )
            path.chmod(0o700)
        self.orig_runtime = os.environ.get("XDG_RUNTIME_DIR")
        os.environ["XDG_RUNTIME_DIR"] = str(self.runtime)
        self.env = os.environ.copy()
        self.env.update(
            {
                "XDG_RUNTIME_DIR": str(self.runtime),
                "PATH": f"{self.bin}{os.pathsep}{self.env.get('PATH', '')}",
                "FAKE_WM_STATE": str(self.state_file),
                "PYTHONDONTWRITEBYTECODE": "1",
            }
        )
        for key in ("SWAYSOCK", "I3SOCK", "FAKE_WM_FAIL"):
            self.env.pop(key, None)

    def tearDown(self) -> None:
        if self.orig_runtime is None:
            os.environ.pop("XDG_RUNTIME_DIR", None)
        else:
            os.environ["XDG_RUNTIME_DIR"] = self.orig_runtime
        shutil.rmtree(self.tmp, ignore_errors=True)

    def set_state(self, tool: str, layout: str = "tabbed", extras=None) -> None:
        self.state_file.write_text(
            json.dumps(
                {
                    "tree": make_tree(tool, layout, extras),
                    "outputs": [
                        {"name": "eDP-1", "rect": {"x": 0, "y": 0, "width": 1920, "height": 1080}}
                    ],
                    "log": [],
                    "next_id": 100,
                }
            ),
            encoding="utf-8",
        )

    def read_state(self) -> dict[str, Any]:
        return json.loads(self.state_file.read_text(encoding="utf-8"))

    def call_cmd(
        self, *args: str, extra_env: dict[str, str] | None = None
    ) -> subprocess.CompletedProcess[str]:
        env = {**self.env, **(extra_env or {})}
        return subprocess.run(
            [str(args[0]), *args[1:]],
            env=env,
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )

    def script(self, name: str, *args: str, extra_env=None) -> subprocess.CompletedProcess[str]:
        return self.call_cmd(str(SCRIPTS / name), *args, extra_env=extra_env)

    def icon(self, bar: str, wm: str) -> str:
        script = "layout.sh" if bar == "waybar" else "i3-layout.sh"
        path = SCRIPTS.parents[0] / ("waybar" if bar == "waybar" else "polybar") / script
        result = (
            self.call_cmd(str(path), "icon", wm) if bar == "waybar" else self.call_cmd(str(path))
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        return result.stdout

    def cmds(self) -> list[str]:
        """Return every atomic WM command sent, splitting ';'-joined batches."""
        return [
            part.strip()
            for _, joined in self.read_state()["log"]
            for part in joined.split(";")
            if part.strip()
        ]

    def last_cmds(self) -> list[str]:
        """Return atomic commands of the most recent WM call."""
        log = self.read_state()["log"]
        return [part.strip() for part in log[-1][1].split(";") if part.strip()] if log else []

    def saved(self, wm: str, ws_id: str = "4") -> dict[str, Any]:
        state = cs.read_float_layout_state(wm, ws_id)
        self.assertIsNotNone(state)
        assert state is not None
        return state

    def state_path(self, wm: str, ws_id: str = "4") -> Path:
        return Path(cs.float_layout_state_path(wm, ws_id))

    def test_sway_tabbed_preserved_across_cascade(self) -> None:
        self.set_state("swaymsg", "tabbed")
        first = self.script("wm-floating.sh", "toggle-all", "sway")
        self.assertEqual(first.returncode, 0, first.stderr)
        saved = self.saved("sway")
        self.assertEqual((saved["layout"], saved["split"]), ("tabbed", "splith"))
        self.assertEqual(set(cs.float_layout_ids(saved)), {"30", "31"})
        self.assertEqual(
            self.script("wm-floating.sh", "layout", "sway", "state").stdout, "tabbed\n"
        )
        self.assertEqual(self.icon("waybar", "sway"), TAB_GLYPH)

        second = self.script("wm-floating.sh", "toggle-all", "sway")
        self.assertEqual(second.returncode, 0, second.stderr)
        commands = self.cmds()
        self.assertIn("layout tabbed", commands)
        self.assertEqual(commands[-1], "layout tabbed")
        self.assertTrue(commands[-2].endswith("focus"))
        self.assertFalse(self.state_path("sway").exists())
        container = self.read_state()["tree"]["nodes"][0]["nodes"][0]["nodes"][0]
        self.assertEqual(container["layout"], "tabbed")
        self.assertEqual(self.icon("waybar", "sway"), TAB_GLYPH)

    def test_i3_tabbed_preserved_across_cascade(self) -> None:
        self.set_state("i3-msg", "tabbed")
        self.assertEqual(self.script("wm-floating.sh", "toggle-all", "i3").returncode, 0)
        self.assertEqual(self.script("wm-floating.sh", "layout", "i3", "state").stdout, "tabbed\n")
        self.assertEqual(self.icon("polybar", "i3"), TAB_GLYPH)
        self.assertEqual(self.script("wm-floating.sh", "toggle-all", "i3").returncode, 0)
        commands = self.cmds()
        self.assertEqual(commands[-1], "layout tabbed")
        self.assertFalse(self.state_path("i3").exists())
        self.assertEqual(self.icon("polybar", "i3"), TAB_GLYPH)

    def test_sway_w_w_while_floating_toggles_stored_layout_and_icon(self) -> None:
        for wm, bar, tool in (("sway", "waybar", "swaymsg"), ("i3", "polybar", "i3-msg")):
            with self.subTest(wm=wm):
                self.set_state(tool, "tabbed")
                self.assertEqual(self.script("wm-floating.sh", "toggle-all", wm).returncode, 0)
                click = SCRIPTS.parents[0] / "waybar" / "layout.sh"
                args = (
                    [str(click), "click", "sway"]
                    if wm == "sway"
                    else [str(SCRIPTS / "wm-floating.sh"), "layout", "i3", "toggle"]
                )
                first = self.call_cmd(*args)
                self.assertEqual(first.returncode, 0, first.stderr)
                self.assertEqual(first.stdout.strip(), "splith")
                self.assertEqual(self.icon(bar, wm), SPLIT_GLYPH)
                self.assertEqual(self.saved(wm)["layout"], "splith")
                second = self.script("wm-floating.sh", "layout", wm, "toggle")
                self.assertEqual(second.stdout.strip(), "tabbed")
                self.assertEqual(self.icon(bar, wm), TAB_GLYPH)
                # Leave it on split and confirm the second cascade tiles into split.
                self.assertEqual(
                    self.script("wm-floating.sh", "layout", wm, "toggle").stdout.strip(), "splith"
                )
                self.assertEqual(self.script("wm-floating.sh", "toggle-all", wm).returncode, 0)
                self.assertEqual(self.cmds()[-1], "layout splith")
                self.assertFalse(self.state_path(wm).exists())

    def test_split_orientation_preserved_and_toggle_back(self) -> None:
        for tool, wm in (("swaymsg", "sway"), ("i3-msg", "i3")):
            with self.subTest(wm=wm):
                self.set_state(tool, "splitv")
                self.assertEqual(self.script("wm-floating.sh", "toggle-all", wm).returncode, 0)
                saved = self.saved(wm)
                self.assertEqual((saved["layout"], saved["split"]), ("splitv", "splitv"))
                self.assertEqual(
                    self.script("wm-floating.sh", "layout", wm, "toggle").stdout.strip(), "tabbed"
                )
                self.assertEqual(
                    self.script("wm-floating.sh", "layout", wm, "toggle").stdout.strip(), "splitv"
                )
                self.assertEqual(self.script("wm-floating.sh", "toggle-all", wm).returncode, 0)
                self.assertEqual(self.cmds()[-1], "layout splitv")
                self.assertFalse(self.state_path(wm).exists())

    def test_w_w_tiled_mode_unchanged(self) -> None:
        for tool, wm, expected in (
            ("swaymsg", "sway", "layout toggle split tabbed"),
            ("i3-msg", "i3", "layout toggle tabbed split"),
        ):
            with self.subTest(wm=wm):
                self.set_state(tool, "splith")
                result = self.script("wm-floating.sh", "layout", wm, "toggle")
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(result.stdout, "")
                self.assertEqual(self.cmds(), [expected])
                self.assertFalse(self.state_path(wm).exists())
                self.assertEqual(self.script("wm-floating.sh", "layout", wm, "state").stdout, "")

    def test_floating_without_state_uses_tiled_criteria_or_fails(self) -> None:
        self.set_state("swaymsg", "tabbed")
        state_dict = self.read_state()
        tree = state_dict["tree"]
        ws = tree["nodes"][0]["nodes"][0]
        win = ws["nodes"][0]["nodes"].pop(0)
        win["floating"] = "user_on"
        win["type"] = "floating_con"
        win["focused"] = True
        ws["floating_nodes"].append(win)
        self.state_file.write_text(json.dumps(state_dict), encoding="utf-8")
        result = self.script("wm-floating.sh", "layout", "sway", "toggle")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(
            self.cmds(),
            ['[con_id="31"] layout toggle split tabbed'],
        )
        failed = self.script(
            "wm-floating.sh",
            "layout",
            "sway",
            "toggle",
            extra_env={"FAKE_WM_FAIL": "layout toggle"},
        )
        self.assertEqual(failed.returncode, 1)
        # No tiled windows left: rc1 as before.
        other = ws["nodes"][0]["nodes"].pop(0)
        other["floating"] = "user_on"
        other["type"] = "floating_con"
        ws["floating_nodes"].append(other)
        self.state_file.write_text(json.dumps(state_dict), encoding="utf-8")
        self.assertEqual(self.script("wm-floating.sh", "layout", "sway", "toggle").returncode, 1)
        self.assertEqual(self.script("wm-floating.sh", "layout", "sway", "state").stdout, "")

    def test_excluded_and_fullscreen_untouched(self) -> None:
        self.set_state(
            "swaymsg",
            "tabbed",
            [
                (make_window(40, True, excluded=True, floating=True), "floating_nodes"),
                (make_window(41, True, fullscreen=True), "nodes"),
            ],
        )
        self.assertEqual(self.script("wm-floating.sh", "toggle-all", "sway").returncode, 0)
        commands = self.cmds()
        self.assertFalse(any('con_id="40"' in cmd or 'con_id="41"' in cmd for cmd in commands))
        self.assertEqual(set(cs.float_layout_ids(self.saved("sway"))), {"30", "31"})
        self.assertEqual(self.script("wm-floating.sh", "toggle-all", "sway").returncode, 0)
        unfloat = [cmd for cmd in self.cmds() if "floating disable" in cmd]
        self.assertEqual(len(unfloat), 2)
        self.assertFalse(any('con_id="40"' in cmd or 'con_id="41"' in cmd for cmd in unfloat))

    def test_lock_serializes_parallel_toggles(self) -> None:
        self.set_state("swaymsg", "tabbed")
        self.assertEqual(self.script("wm-floating.sh", "toggle-all", "sway").returncode, 0)
        script = str(SCRIPTS / "wm-floating.sh")
        procs = [
            subprocess.Popen(
                [script, "layout", "sway", "toggle"],
                env=self.env,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
            )
            for _ in range(2)
        ]
        outs = [proc.communicate(timeout=10)[0].strip() for proc in procs]
        self.assertEqual([proc.returncode for proc in procs], [0, 0])
        self.assertEqual(sorted(outs), ["splith", "tabbed"])
        self.assertEqual(self.saved("sway")["layout"], "tabbed")

    def test_unfloat_failure_clears_state(self) -> None:
        for tool, wm in (("swaymsg", "sway"), ("i3-msg", "i3")):
            with self.subTest(wm=wm):
                self.set_state(tool, "tabbed")
                self.assertEqual(self.script("wm-floating.sh", "toggle-all", wm).returncode, 0)
                self.assertTrue(self.state_path(wm).exists())
                failed = self.script(
                    "wm-floating.sh",
                    "toggle-all",
                    wm,
                    extra_env={"FAKE_WM_FAIL": "floating disable"},
                )
                self.assertNotEqual(failed.returncode, 0)
                self.assertFalse(self.state_path(wm).exists())
                # Retry without the stored layout: tile back, no stale `layout` command.
                retry = self.script("wm-floating.sh", "toggle-all", wm)
                self.assertEqual(retry.returncode, 0, retry.stderr)
                self.assertFalse(any(cmd.startswith("layout ") for cmd in self.last_cmds()))
                self.assertFalse(self.state_path(wm).exists())

    def test_float_failure_clears_state(self) -> None:
        self.set_state("swaymsg", "tabbed")
        failed = self.script(
            "wm-floating.sh", "toggle-all", "sway", extra_env={"FAKE_WM_FAIL": "floating enable"}
        )
        self.assertNotEqual(failed.returncode, 0)
        self.assertFalse(self.state_path("sway").exists())
        # No stale state: tiled W-w still runs the normal WM command.
        self.assertEqual(self.script("wm-floating.sh", "layout", "sway", "toggle").returncode, 0)
        self.assertEqual(self.last_cmds(), ["layout toggle split tabbed"])
        self.assertFalse(self.state_path("sway").exists())

    def test_multi_container_layout_detection(self) -> None:
        for tool, wm in (("swaymsg", "sway"), ("i3-msg", "i3")):
            with self.subTest(wm=wm):
                self.set_state(tool)
                state_dict = self.read_state()
                state_dict["tree"] = make_multi_tree(tool)
                self.state_file.write_text(json.dumps(state_dict), encoding="utf-8")
                ws = state_dict["tree"]["nodes"][0]["nodes"][0]
                self.assertEqual(
                    wfi3.i3_tiled_layout_state(ws, sway=tool == "swaymsg"), ("tabbed", "splitv")
                )
                self.assertEqual(self.script("wm-floating.sh", "toggle-all", wm).returncode, 0)
                saved = self.saved(wm)
                self.assertEqual((saved["layout"], saved["split"]), ("tabbed", "splitv"))
                self.assertEqual(set(cs.float_layout_ids(saved)), {"30", "31"})
                self.assertEqual(
                    self.script("wm-floating.sh", "layout", wm, "toggle").stdout.strip(), "splitv"
                )
                self.assertEqual(self.script("wm-floating.sh", "toggle-all", wm).returncode, 0)
                self.assertEqual(self.cmds()[-1], "layout splitv")
                self.assertFalse(self.state_path(wm).exists())

    def test_focused_excluded_or_fullscreen_fallback(self) -> None:
        for tool in ("swaymsg", "i3-msg"):
            sway = tool == "swaymsg"
            with self.subTest(tool=tool):
                self.set_state(tool, "tabbed")
                state_dict = self.read_state()
                state_dict["tree"] = make_multi_tree(
                    tool, excluded_layout="stacked", focused_excluded=True
                )
                self.state_file.write_text(json.dumps(state_dict), encoding="utf-8")
                ws = state_dict["tree"]["nodes"][0]["nodes"][0]
                self.assertEqual(wfi3.i3_tiled_layout_state(ws, sway=sway), ("tabbed", "splitv"))
                state_dict["tree"] = make_multi_tree(tool, fullscreen_focus=True)
                self.state_file.write_text(json.dumps(state_dict), encoding="utf-8")
                ws = state_dict["tree"]["nodes"][0]["nodes"][0]
                self.assertEqual(wfi3.i3_tiled_layout_state(ws, sway=sway), ("tabbed", "splitv"))
                # No participating tiled windows: no state can be derived.
                ws["nodes"] = []
                self.assertIsNone(wfi3.i3_tiled_layout_state(ws, sway=sway))

    def test_i3_leaf_layout_and_workspace_direct_layouts(self) -> None:
        for tool, sway in (("i3-msg", False), ("swaymsg", True)):
            for ws_layout, expected in (
                ("tabbed", ("tabbed", "splith")),
                ("stacked", ("stacked", "splith")),
                ("splitv", ("splitv", "splitv")),
            ):
                with self.subTest(tool=tool, ws_layout=ws_layout):
                    self.set_state(tool)
                    state_dict = self.read_state()
                    state_dict["tree"] = make_direct_tree(tool, ws_layout)
                    self.state_file.write_text(json.dumps(state_dict), encoding="utf-8")
                    ws = state_dict["tree"]["nodes"][0]["nodes"][0]
                    self.assertEqual(wfi3.i3_tiled_layout_state(ws, sway=sway), expected)
        # Realistic i3 tree: leaf layout is "splith" under a tabbed container.
        self.set_state("i3-msg", "tabbed")
        self.assertEqual(
            make_tree("i3-msg", "tabbed")["nodes"][0]["nodes"][0]["nodes"][0]["nodes"][0]["layout"],
            "splith",
        )
        ws = self.read_state()["tree"]["nodes"][0]["nodes"][0]
        self.assertEqual(wfi3.i3_tiled_layout_state(ws, sway=False), ("tabbed", "splith"))
        self.assertEqual(self.script("wm-floating.sh", "toggle-all", "i3").returncode, 0)
        saved = self.saved("i3")
        self.assertEqual((saved["layout"], saved["split"]), ("tabbed", "splith"))
        self.assertEqual(self.icon("polybar", "i3"), TAB_GLYPH)
        self.assertEqual(
            self.script("wm-floating.sh", "layout", "i3", "toggle").stdout.strip(), "splith"
        )
        self.assertEqual(self.icon("polybar", "i3"), SPLIT_GLYPH)
        self.assertEqual(
            self.script("wm-floating.sh", "layout", "i3", "toggle").stdout.strip(), "tabbed"
        )
        self.assertEqual(self.script("wm-floating.sh", "toggle-all", "i3").returncode, 0)
        self.assertEqual(self.cmds()[-1], "layout tabbed")
        self.assertFalse(self.state_path("i3").exists())

    def test_state_security(self) -> None:
        path = self.state_path("sway")
        cs.write_float_layout_state("sway", "4", "tabbed", "splith", ["30", "31"])
        info = path.lstat()
        self.assertTrue(stat.S_ISREG(info.st_mode))
        self.assertEqual(stat.S_IMODE(info.st_mode), 0o600)
        self.assertEqual(info.st_uid, os.getuid())
        self.assertEqual(self.saved("sway")["layout"], "tabbed")
        cs.clear_float_layout_state("sway", "4")
        self.assertFalse(path.exists())

        # Reject symlink, loose permissions, wrong wm and malformed JSON.
        target = self.tmp / "outside.json"
        target.write_text("{}", encoding="utf-8")
        path.symlink_to(target)
        with self.assertRaises(wf.ToggleError):
            cs.read_float_layout_state("sway", "4")
        path.unlink()
        path.write_text(
            json.dumps(
                {"wm": "sway", "ws_id": "4", "layout": "tabbed", "split": "splith", "ids": ["30"]}
            ),
            encoding="utf-8",
        )
        path.chmod(0o644)
        with self.assertRaises(wf.ToggleError):
            cs.read_float_layout_state("sway", "4")
        path.chmod(0o600)
        self.assertIsNone(cs.read_float_layout_state("i3", "4"))
        path.write_text("not-json", encoding="utf-8")
        self.assertIsNone(cs.read_float_layout_state("sway", "4"))
        cs.clear_float_layout_state("sway", "4")


if __name__ == "__main__":
    unittest.main()
