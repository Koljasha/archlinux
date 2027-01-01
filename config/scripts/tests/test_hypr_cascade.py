#!/usr/bin/env python3
"""Offline tests for the flash-free Hyprland new-window cascade hook."""

from __future__ import annotations

import importlib.util
import json
import os
import shutil
import stat
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from typing import Any

SCRIPTS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SCRIPTS))
import wm_cascade.state as cs
import wm_floating.common as wf

HELPER = SCRIPTS / "wm-cascade.sh"
APPS_LUA = SCRIPTS.parent / "hypr" / "apps.lua"

ENV_KEYS = (
    "PATH",
    "XDG_RUNTIME_DIR",
    "HYPRLAND_INSTANCE_SIGNATURE",
    "CASCADE_HYPR_APPS",
    "CASCADE_HYPR_FIXTURE",
    "FAKE_HYPR_EVAL_LOG",
    "HYPRCTL_CALLED",
)

# Fake hyprctl: only Lua eval (state sync) is allowed; any query/poll fails the test.
FAKE_HYPRCTL = """#!/usr/bin/env python3
import os, sys
args = sys.argv[1:]
if args[:1] == ["eval"]:
    with open(os.environ["FAKE_HYPR_EVAL_LOG"], "a", encoding="utf-8") as fh:
        fh.write(args[1] + "\\n")
    print("ok")
    sys.exit(0)
with open(os.environ["HYPRCTL_CALLED"], "a", encoding="utf-8") as fh:
    fh.write(" ".join(args) + "\\n")
print("unexpected hyprctl query", file=sys.stderr)
sys.exit(99)
"""

LUA_HARNESS = """
local fixture = dofile(os.getenv("CASCADE_HYPR_FIXTURE"))
_G.hypr_cascade = fixture.hypr_cascade
local handlers = {}
local function dispatch(d)
    local parts = { "dispatch", d.kind }
    for _, key in ipairs({ "action", "x", "y", "mode", "window" }) do
        if d.opts[key] ~= nil then
            local value = type(d.opts[key]) == "table" and "preview" or tostring(d.opts[key])
            parts[#parts + 1] = key .. "=" .. value
        end
    end
    print(table.concat(parts, " "))
end
local function dispatcher(kind)
    return function(opts) return { kind = kind, opts = opts } end
end
hl = {
    window_rule = function() end,
    get_active_window = function() return fixture.active_window or nil end,
    get_last_window = function() return fixture.last_window or nil end,
    get_workspace_windows = function(ws)
        print("ws_selector " .. tostring(ws and ws.id))
        return fixture.live or {}
    end,
    get_active_workspace = function() return fixture.active_ws or nil end,
    dispatch = dispatch,
    dsp = {
        window = {
            float = dispatcher("window.float"),
            resize = dispatcher("window.resize"),
            move = dispatcher("window.move"),
            alter_zorder = dispatcher("window.alter_zorder"),
        },
        focus = dispatcher("focus"),
    },
    on = function(event, cb) handlers[event] = cb end,
    exec_cmd = function(cmd) print("exec_cmd " .. cmd) end,
}
dofile(os.getenv("CASCADE_HYPR_APPS"))
assert(handlers["window.open_early"] == nil, "pre-map window.open_early hook is unsafe")
assert(handlers["window.open"], "missing window.open handler")
assert(handlers["config.reloaded"], "missing config.reloaded handler")
handlers["window.open"](fixture.win)
if fixture.call_reloaded then
    handlers["config.reloaded"]()
end
"""


def lua_value(value: Any) -> str:
    """Render a Python fixture value as a Lua literal."""
    if value is None:
        return "nil"
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (int, float)):
        return str(value)
    if isinstance(value, str):
        return json.dumps(value)
    if isinstance(value, (list, tuple)):
        return "{" + ", ".join(lua_value(item) for item in value) + "}"
    if isinstance(value, dict):
        return (
            "{"
            + ", ".join(
                f"[{json.dumps(str(key))}] = {lua_value(item)}" for key, item in value.items()
            )
            + "}"
        )
    raise TypeError(f"unsupported fixture value: {value!r}")


class HyprCascadeBase(unittest.TestCase):
    """Shared isolated runtime dir and fake hyprctl for offline Hyprland tests."""

    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="hypr-cascade-test-"))
        self.runtime = self.tmp / "runtime"
        self.runtime.mkdir(mode=0o700)
        self.fake_bin = self.tmp / "bin"
        self.fake_bin.mkdir()
        (self.fake_bin / "hyprctl").write_text(FAKE_HYPRCTL, encoding="utf-8")
        (self.fake_bin / "hyprctl").chmod(0o755)
        self.hyprctl_calls = self.tmp / "hyprctl.calls"
        self.eval_log = self.tmp / "eval.log"
        self.fixture_lua = self.tmp / "fixture.lua"
        self.harness_lua = self.tmp / "harness.lua"
        self.harness_lua.write_text(LUA_HARNESS, encoding="utf-8")

        self.saved_env = {key: os.environ.get(key) for key in ENV_KEYS}
        for key in ENV_KEYS:
            os.environ.pop(key, None)
        os.environ["PATH"] = f"{self.fake_bin}{os.pathsep}{self.saved_env['PATH'] or ''}"
        os.environ["XDG_RUNTIME_DIR"] = str(self.runtime)
        os.environ["HYPRLAND_INSTANCE_SIGNATURE"] = "sig-test"
        os.environ["FAKE_HYPR_EVAL_LOG"] = str(self.eval_log)
        os.environ["HYPRCTL_CALLED"] = str(self.hyprctl_calls)
        os.environ["CASCADE_HYPR_APPS"] = str(APPS_LUA)
        os.environ["CASCADE_HYPR_FIXTURE"] = str(self.fixture_lua)

    def tearDown(self) -> None:
        for key, value in self.saved_env.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value
        shutil.rmtree(self.tmp, ignore_errors=True)

    def commit_cascade(self, ws: Any = 1, ids: list[str] | None = None) -> Path:
        cs.commit("hyprland", ws, ids or ["0xaaa"], session="sig-test")
        path = Path(cs.state_path("hyprland", ws))
        info = path.lstat()
        self.assertEqual(stat.S_IMODE(info.st_mode), 0o600)
        self.assertEqual(info.st_uid, os.getuid())
        return path

    def evals(self) -> list[str]:
        if not self.eval_log.exists():
            return []
        return self.eval_log.read_text(encoding="utf-8").splitlines()

    def assert_no_hyprctl_queries(self) -> None:
        self.assertFalse(self.hyprctl_calls.exists(), "hyprctl must not query/poll")

    def assert_no_hyprctl(self) -> None:
        self.assert_no_hyprctl_queries()
        self.assertEqual(self.evals(), [], "pre-map hook must not call hyprctl at all")

    def invoke_helper(self, *args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [str(HELPER), "hypr-open", *args],
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )

    def invoke_lua(self, fixture: dict[str, Any]) -> list[str]:
        self.fixture_lua.write_text("return " + lua_value(fixture) + "\n", encoding="utf-8")
        result = subprocess.run(
            ["lua", str(self.harness_lua)],
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        return result.stdout.splitlines()


def make_window(**overrides: Any) -> dict[str, Any]:
    win: dict[str, Any] = {
        "address": "0xbbb",
        "class": "Alacritty",
        "initial_class": "Alacritty",
        "title": "term",
        "initial_title": "term",
        "hidden": False,
        "fullscreen": 0,
        "fullscreen_client": 0,
        "workspace": {"id": 1, "active": True, "special": False},
        "monitor": {"id": 0, "x": 0, "y": 0, "width": 1920, "height": 1080},
    }
    win.update(overrides)
    return win


GEOMETRY = [
    "dispatch window.float action=enable window=address:0xbbb",
    "dispatch window.resize x=1440 y=810 window=address:0xbbb",
    "dispatch window.move x=240 y=135 window=address:0xbbb",
    "dispatch window.resize x=1440 y=810 window=address:0xbbb",
    "dispatch window.move x=240 y=135 window=address:0xbbb",
    "dispatch window.alter_zorder mode=top window=address:0xbbb",
]
FOCUS = "dispatch focus window=address:0xbbb"
APPEND_CMD = "exec_cmd $HOME/.config/scripts/wm-cascade.sh hypr-open --append-only 0xbbb 1"
VALID_GLOBAL = {"session": "sig-test", "ids": {"1": {"0xaaa": True}}}


class HyprAppendOnlyTest(HyprCascadeBase):
    """Strict state validation and Lua-global sync; never queries hyprctl."""

    def test_append_only_updates_state_and_syncs_lua(self) -> None:
        path = self.commit_cascade()
        result = self.invoke_helper("--append-only", "0xbbb", "1")
        self.assertEqual(result.returncode, 0, result.stderr)
        state = cs.load_state("hyprland", 1)
        assert state is not None
        self.assertEqual(state["ids"], ["0xaaa", "0xbbb"])
        self.assertEqual(state["session"], "sig-test")
        self.assertEqual(state["version"], 1)
        self.assertEqual(state["wm"], "hyprland")
        self.assertEqual(state["ws_id"], "1")
        info = path.lstat()
        self.assertEqual(stat.S_IMODE(info.st_mode), 0o600)
        self.assertEqual(info.st_uid, os.getuid())
        self.assertEqual(len(self.evals()), 1)
        self.assertIn('_G.hypr_cascade.session == "sig-test"', self.evals()[0])
        self.assertIn('["0xaaa"] = true, ["0xbbb"] = true', self.evals()[0])
        self.assert_no_hyprctl_queries()

    def test_append_only_preserves_order(self) -> None:
        self.commit_cascade(ids=["0xaaa", "0xccc"])
        self.assertEqual(self.invoke_helper("--append-only", "0xbbb", "1").returncode, 0)
        state = cs.load_state("hyprland", 1)
        self.assertEqual(state["ids"] if state else [], ["0xaaa", "0xccc", "0xbbb"])
        self.assert_no_hyprctl_queries()

    def test_append_only_inactive_duplicate_or_session_mismatch_is_noop(self) -> None:
        result = self.invoke_helper("--append-only", "0xbbb", "1")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.evals(), [])
        self.assertEqual(list(self.runtime.glob("cascade-state-hyprland-*.json")), [])

        self.commit_cascade()
        self.assertEqual(self.invoke_helper("--append-only", "0xaaa", "1").returncode, 0)
        self.assertEqual(self.evals(), [])
        os.environ["HYPRLAND_INSTANCE_SIGNATURE"] = "sig-other"
        self.assertEqual(self.invoke_helper("--append-only", "0xbbb", "1").returncode, 0)
        self.assertEqual(self.evals(), [])
        state = cs.load_state("hyprland", 1)
        self.assertEqual(state["ids"] if state else [], ["0xaaa"])
        self.assert_no_hyprctl_queries()

    def test_append_only_rejects_invalid_args(self) -> None:
        self.commit_cascade()
        cases = (
            ("--append-only", "0xbad;touch /tmp/pwned", "1"),
            ("--append-only", "0xbbb", "../escape"),
            ("--append-only", "0xbbb"),
            ("0xbbb",),
            ("--unknown",),
        )
        for args in cases:
            with self.subTest(args=args):
                self.assertEqual(self.invoke_helper(*args).returncode, 2)
        self.assertEqual(self.evals(), [])
        state = cs.load_state("hyprland", 1)
        self.assertEqual(state["ids"] if state else [], ["0xaaa"])
        self.assert_no_hyprctl_queries()

    def test_strict_schema_rejects_invalid_state(self) -> None:
        path = self.commit_cascade()
        valid = json.loads(path.read_text(encoding="utf-8"))
        mutations: dict[str, Any] = {
            "malformed": "{not json",
            "trailing": json.dumps(valid) + " garbage",
            "version_2": valid | {"version": 2},
            "version_str": valid | {"version": "1"},
            "version_missing": {k: v for k, v in valid.items() if k != "version"},
            "wrong_wm": valid | {"wm": "sway"},
            "wrong_ws_id": valid | {"ws_id": "2"},
            "numeric_ws_id": valid | {"ws_id": 1},
            "numeric_session": valid | {"session": 123},
            "empty_session": valid | {"session": ""},
            "other_session": valid | {"session": "sig-other"},
            "empty_ids": valid | {"ids": []},
            "numeric_ids": valid | {"ids": [1]},
            "duplicate_ids": valid | {"ids": ["0xaaa", "0xaaa"]},
            "unsafe_id": valid | {"ids": ["0xaaa", "../x"]},
            "string_ts": valid | {"ts": "now"},
            "bool_ts": valid | {"ts": True},
        }
        for name, payload in mutations.items():
            with self.subTest(name=name):
                if isinstance(payload, str):
                    path.write_text(payload, encoding="utf-8")
                else:
                    path.write_text(json.dumps(payload), encoding="utf-8")
                result = self.invoke_helper("--append-only", "0xbbb", "1")
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(self.evals(), [])
                self.assert_no_hyprctl_queries()
        # Sync also skips all invalid states.
        self.assertEqual(self.invoke_helper("--sync").returncode, 0)
        self.assertEqual(self.evals(), ["_G.hypr_cascade = nil"])

    def test_unsafe_state_files_are_rejected_without_hanging(self) -> None:
        path = self.commit_cascade()
        content = path.read_text(encoding="utf-8")
        path.unlink()
        cases = ("symlink", "fifo", "world_readable")
        for kind in cases:
            with self.subTest(kind=kind):
                self.eval_log.unlink(missing_ok=True)
                if kind == "world_readable":
                    path.write_text(content, encoding="utf-8")
                    path.chmod(0o644)
                elif kind == "symlink":
                    target = self.tmp / "outside.json"
                    target.write_text(content, encoding="utf-8")
                    path.symlink_to(target)
                else:
                    os.mkfifo(path, 0o600)
                result = self.invoke_helper("--append-only", "0xbbb", "1")
                self.assertEqual(result.returncode, 1, result.stderr)
                self.assertIn("unsafe state file", result.stderr)
                self.assertEqual(self.evals(), [])
                self.assert_no_hyprctl_queries()
                path.unlink()
                if kind == "symlink":
                    (self.tmp / "outside.json").unlink()

    def test_sync_rebuilds_valid_workspaces_only(self) -> None:
        self.commit_cascade(1, ids=["0xaaa"])
        self.commit_cascade(5, ids=["0xccc"])
        self.assertEqual(self.invoke_helper("--sync").returncode, 0)
        self.assertEqual(len(self.evals()), 1)
        expr = self.evals()[0]
        self.assertIn('session = "sig-test"', expr)
        self.assertIn('["1"] = {["0xaaa"] = true}', expr)
        self.assertIn('["5"] = {["0xccc"] = true}', expr)
        self.assert_no_hyprctl_queries()

        # Invalid extra state file must not pollute the synced global.
        bad = self.runtime / "cascade-state-hyprland-9.json"
        bad.write_text(json.dumps({"version": 9}), encoding="utf-8")
        bad.chmod(0o600)
        self.eval_log.unlink()
        self.assertEqual(self.invoke_helper("--sync").returncode, 0)
        self.assertNotIn('["9"]', self.evals()[0])

        for state_file in self.runtime.glob("cascade-state-hyprland-*.json"):
            state_file.unlink()
        self.eval_log.unlink()
        self.assertEqual(self.invoke_helper("--sync").returncode, 0)
        self.assertEqual(self.evals(), ["_G.hypr_cascade = nil"])

    def test_invalid_session_bounds_and_control_chars_are_rejected(self) -> None:
        path = self.commit_cascade()
        valid = json.loads(path.read_text(encoding="utf-8"))
        sessions = {
            "too_long": "s" * 513,
            "newline": "sig\ntest",
            "control": "sig\x01test",
            "delete": "sig\x7ftest",
            "unicode_separator": "sig\u2028test",
        }
        for name, session in sessions.items():
            with self.subTest(name=name):
                os.environ["HYPRLAND_INSTANCE_SIGNATURE"] = session
                path.write_text(json.dumps(valid | {"session": session}), encoding="utf-8")
                self.assertEqual(self.invoke_helper("--append-only", "0xbbb", "1").returncode, 0)
                self.assertEqual(self.invoke_helper("--sync").returncode, 0)
                self.assertEqual(self.evals(), [])
                self.assert_no_hyprctl_queries()

    def test_lua_quote_roundtrip_and_injection_safety(self) -> None:
        spec = importlib.util.spec_from_file_location(
            "cho", SCRIPTS / "wm_cascade" / "hypr_open.py"
        )
        assert spec is not None and spec.loader is not None
        cho = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cho)
        toggle = SCRIPTS / "wm_floating" / "toggle_all.py"
        tspec = importlib.util.spec_from_file_location("tfa_sync", toggle)
        assert tspec is not None and tspec.loader is not None
        tfa = importlib.util.module_from_spec(tspec)
        tspec.loader.exec_module(tfa)
        cases = (
            "",
            'a"b\\c',
            "line\nbreak\r\t\x00\x1b\x7f",
            "\u2028\u2029",
            "x" * 600,
            "']; os.execute('touch /tmp/pwned'); _G['",
        )
        lua_check = """
local s = _G.hypr_test
local bytes = {}
for i = 1, #s do bytes[#bytes + 1] = string.byte(s, i) end
print(table.concat(bytes, ","))
"""
        for text in cases:
            with self.subTest(text=text[:20]):
                self.assertEqual(tfa.hypr_lua_quote(text), cho.lua_quote(text))
                expr = "_G.hypr_test = " + cho.lua_quote(text)
                self.assertNotIn("\n", expr)
                self.assertNotIn("\r", expr)
                self.assertTrue(all(ord(c) >= 0x20 or c == "\t" for c in expr))
                chunk = self.tmp / "quote_check.lua"
                chunk.write_text(expr + "\n", encoding="utf-8")
                result = subprocess.run(
                    ["luac", "-p", str(chunk)], capture_output=True, text=True, check=False
                )
                self.assertEqual(result.returncode, 0, result.stderr)
                out = subprocess.run(
                    ["lua", "-e", expr + " " + lua_check],
                    capture_output=True,
                    text=True,
                    check=False,
                )
                self.assertEqual(out.returncode, 0, out.stderr)
                expected = ",".join(str(b) for b in text.encode("utf-8"))
                self.assertEqual(out.stdout.strip(), expected)

    def test_generated_eval_expressions_parse_with_luac(self) -> None:
        session = 'sig-valid "escaped" \\x'
        os.environ["HYPRLAND_INSTANCE_SIGNATURE"] = session
        cs.commit("hyprland", 1, ["0xaaa"], session=session)
        self.assertEqual(self.invoke_helper("--append-only", "0xbbb", "1").returncode, 0)
        self.assertEqual(self.invoke_helper("--sync").returncode, 0)
        for expr in self.evals():
            chunk = self.tmp / "eval_check.lua"
            chunk.write_text(expr + "\n", encoding="utf-8")
            result = subprocess.run(
                ["luac", "-p", str(chunk)], capture_output=True, text=True, check=False
            )
            self.assertEqual(result.returncode, 0, (expr, result.stderr))
        self.assertGreaterEqual(len(self.evals()), 2)

    def test_sync_serializes_with_wm_lock(self) -> None:
        self.commit_cascade()
        lock_held = threading.Event()
        release = threading.Event()

        def hold_lock() -> None:
            with wf.wm_lock("hyprland"):
                lock_held.set()
                release.wait(timeout=5)

        holder = threading.Thread(target=hold_lock)
        holder.start()
        try:
            self.assertTrue(lock_held.wait(timeout=2))
            proc = subprocess.Popen(
                [str(HELPER), "hypr-open", "--sync"],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
            )
            time.sleep(0.2)
            self.assertIsNone(proc.poll(), "--sync must wait for wm_lock")
            release.set()
            _, stderr = proc.communicate(timeout=5)
            self.assertEqual(proc.returncode, 0, stderr)
        finally:
            release.set()
            holder.join(timeout=2)
        self.assertEqual(len(self.evals()), 1)


class HyprLuaHookTest(HyprCascadeBase):
    """Exercise apps.lua's post-map window.open handler with a mock hl API."""

    def base_fixture(self, **win_overrides: Any) -> dict[str, Any]:
        return {
            "win": make_window(**win_overrides),
            "live": [{"address": "0xaaa"}],
            "active_ws": {"id": 1},
            "hypr_cascade": VALID_GLOBAL,
        }

    def test_lua_syntax(self) -> None:
        if shutil.which("luac") is None:
            self.skipTest("luac unavailable")
        result = subprocess.run(
            ["luac", "-p", str(APPS_LUA)], capture_output=True, text=True, check=False
        )
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_active_cascade_dispatches_inline_before_state_append(self) -> None:
        calls = self.invoke_lua(self.base_fixture())
        self.assertEqual(calls, ["ws_selector 1", *GEOMETRY, FOCUS, APPEND_CMD])
        self.assert_no_hyprctl()

    def test_background_workspace_does_not_steal_focus(self) -> None:
        fixture = self.base_fixture()
        fixture["win"]["workspace"] = {"id": 1, "active": False, "special": False}
        fixture["active_ws"] = {"id": 2}
        self.assertEqual(self.invoke_lua(fixture), ["ws_selector 1", *GEOMETRY, APPEND_CMD])
        self.assert_no_hyprctl()

    def test_invalid_synced_global_states_are_noop(self) -> None:
        bad_globals: dict[str, Any] = {
            "missing": None,
            "string": "active",
            "session_number": {"session": 123, "ids": {"1": {"0xaaa": True}}},
            "session_empty": {"session": "", "ids": {"1": {"0xaaa": True}}},
            "session_mismatch": {"session": "sig-other", "ids": {"1": {"0xaaa": True}}},
            "ids_string": {"session": "sig-test", "ids": "1"},
            "ws_entry_string": {"session": "sig-test", "ids": {"1": "0xaaa"}},
            "ws_entry_empty": {"session": "sig-test", "ids": {"1": {}}},
            "id_not_true": {"session": "sig-test", "ids": {"1": {"0xaaa": 1}}},
            "id_invalid": {"session": "sig-test", "ids": {"1": {"../x": True}}},
            "wrong_ws": {"session": "sig-test", "ids": {"2": {"0xaaa": True}}},
        }
        for name, state in bad_globals.items():
            with self.subTest(name=name):
                fixture = self.base_fixture()
                if state is None:
                    fixture.pop("hypr_cascade")
                else:
                    fixture["hypr_cascade"] = state
                self.assertEqual(self.invoke_lua(fixture), [])
        self.assert_no_hyprctl()

    def test_no_state_file_io_in_pre_map_hook(self) -> None:
        # A FIFO at the old durable-state path would block any Lua io.open.
        self.commit_cascade()
        (self.runtime / "cascade-state-hyprland-1.json").unlink()
        os.mkfifo(self.runtime / "cascade-state-hyprland-1.json", 0o600)
        self.assertEqual(
            self.invoke_lua(self.base_fixture()), ["ws_selector 1", *GEOMETRY, FOCUS, APPEND_CMD]
        )
        self.assert_no_hyprctl()

    def test_stale_state_without_live_ids_is_noop(self) -> None:
        for live in ([], [{"address": "0xbbb"}]):
            with self.subTest(live=live):
                fixture = self.base_fixture()
                fixture["live"] = live
                self.assertEqual(self.invoke_lua(fixture), ["ws_selector 1"])
        self.assert_no_hyprctl()

    def test_excluded_identifiers_are_noop(self) -> None:
        cases = (
            {"class": "pinentry-gtk-2"},
            {"class": "gnome-calculator"},
            {"class": "org.gnome.Screenshot"},
            {"class": "ueberzugpp_42"},
            {"class": "flameshot"},
            {"title": "Pinentry-gtk"},
        )
        for override in cases:
            with self.subTest(override=override):
                self.assertEqual(self.invoke_lua(self.base_fixture(**override)), [])
        self.assert_no_hyprctl()

    def test_static_place_and_float_class_parity(self) -> None:
        # Case-sensitive RE2 rules: exact matches are skipped, others cascade.
        skipped = (
            "firefox",
            "pcmanfm",
            "Pcmanfm",
            "md.obsidian.Obsidian",
            "Obsidian",
            "vlc",
            "com.transmissionbt.transmission",
            "transmission-gtk",
            "VirtualBox",
            "org.gnome.Boxes",
            "Gnome-boxes",
            "org.telegram.desktop",
            "TelegramDesktop",
            "org.remmina.Remmina",
            "remmina",
            "xfreerdp",
            "gvncviewer",
            "Gvncviewer",
            "google-chrome",
            "Google-chrome",
            "Terminator",
            "terminator",
            "Gnome-screenshot",
            "Pinentry",
            "pinentry",
            "Pinentry-gtk",
            "pinentry-gtk-2",
        )
        for name in skipped:
            with self.subTest(skip=name):
                self.assertEqual(
                    self.invoke_lua(self.base_fixture(**{"class": name, "initial_class": name})),
                    [],
                )
        cascaded = (
            "Firefox",
            "FIREFOX",
            "PCMANFM",
            "obsidian",
            "GOOGLE-CHROME",
            "TERMINATOR",
            "Pinentryfoo",
            "pinentryfoo",
        )
        for name in cascaded:
            with self.subTest(cascade=name):
                self.assertEqual(
                    self.invoke_lua(self.base_fixture(**{"class": name, "initial_class": name})),
                    ["ws_selector 1", *GEOMETRY, FOCUS, APPEND_CMD],
                )
        self.assert_no_hyprctl()

    def test_fullscreen_hidden_special_invalid_address_and_missing_monitor_are_noop(self) -> None:
        cases = (
            {"fullscreen": 1},
            {"fullscreen_client": 1},
            {"hidden": True},
            {"workspace": {"id": 1, "active": True, "special": True}},
            {"address": "0xbad;touch /tmp/pwned"},
            {"monitor": None},
        )
        for override in cases:
            with self.subTest(override=override):
                expected = ["ws_selector 1"] if "monitor" in override else []
                self.assertEqual(self.invoke_lua(self.base_fixture(**override)), expected)
        self.assert_no_hyprctl()

    def test_multi_monitor_geometry_uses_window_monitor(self) -> None:
        fixture = self.base_fixture(
            monitor={"id": 1, "x": 1920, "y": 100, "width": 2560, "height": 1440}
        )
        calls = self.invoke_lua(fixture)
        self.assertEqual(
            calls,
            [
                "ws_selector 1",
                "dispatch window.float action=enable window=address:0xbbb",
                "dispatch window.resize x=1920 y=1080 window=address:0xbbb",
                "dispatch window.move x=2240 y=280 window=address:0xbbb",
                "dispatch window.resize x=1920 y=1080 window=address:0xbbb",
                "dispatch window.move x=2240 y=280 window=address:0xbbb",
                "dispatch window.alter_zorder mode=top window=address:0xbbb",
                FOCUS,
                APPEND_CMD,
            ],
        )
        self.assert_no_hyprctl()

    def test_workspace_key_matches_python_state_path(self) -> None:
        fixture = self.base_fixture(workspace={"id": "5:code", "active": True, "special": False})
        fixture["hypr_cascade"] = {"session": "sig-test", "ids": {"5_code": {"0xaaa": True}}}
        calls = self.invoke_lua(fixture)
        self.assertEqual(calls[0], "ws_selector 5:code")
        self.assertEqual(calls[1], GEOMETRY[0])
        self.assertEqual(calls[-1], APPEND_CMD.replace(" 1", " 5_code"))
        self.assert_no_hyprctl()

    def test_ueberzugpp_window_open_handler_is_preserved(self) -> None:
        fixture = self.base_fixture(**{"class": "ueberzugpp_42"})
        fixture["active_window"] = {"at": {"x": 100, "y": 200}, "size": {"x": 800, "y": 600}}
        self.assertEqual(
            self.invoke_lua(fixture), ["dispatch window.move x=500 y=240 window=preview"]
        )
        self.assert_no_hyprctl()

    def test_config_reloaded_triggers_state_resync(self) -> None:
        fixture = self.base_fixture()
        fixture["call_reloaded"] = True
        calls = self.invoke_lua(fixture)
        self.assertIn("exec_cmd $HOME/.config/scripts/wm-cascade.sh hypr-open --sync", calls)
        self.assert_no_hyprctl()


if __name__ == "__main__":
    unittest.main()
