#!/usr/bin/env python3
"""Offline tests for the Hyprland A-Tab cascade/standard-layout condition."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from typing import Any

SCRIPTS = Path(__file__).resolve().parents[1]
KEYS_LUA = SCRIPTS.parent / "hypr" / "keys.lua"

HARNESS = """
local fixture = dofile(os.getenv("ALT_TAB_FIXTURE"))
_G.hypr_cascade = fixture.hypr_cascade
if fixture.no_global then
    _G.hypr_cascade = nil
end

local dispatched = {}
local function dispatcher(kind)
    return function(opts) return { kind = kind, opts = opts } end
end
local function dispatch(d)
    local parts = { d.kind }
    for _, key in ipairs({ "tiled", "floating", "next", "mode", "window" }) do
        if d.opts and d.opts[key] ~= nil then
            parts[#parts + 1] = key .. "=" .. tostring(d.opts[key])
        end
    end
    dispatched[#dispatched + 1] = table.concat(parts, " ")
end

local cycle_next = dispatcher("cycle_next")
local alter_zorder = dispatcher("alter_zorder")
local dsp
dsp = setmetatable({}, {
    __index = function(_, key)
        if key == "window" then
            return setmetatable({ cycle_next = cycle_next, alter_zorder = alter_zorder }, {
                __index = function()
                    return dsp
                end,
            })
        end
        return dsp
    end,
    __call = function()
        return dsp
    end,
})

local alt_tab
local hl = setmetatable({
    dsp = dsp,
    dispatch = dispatch,
    get_active_workspace = function()
        return fixture.ws
    end,
    get_workspace_windows = function()
        return fixture.live
    end,
    bind = function(keys, fn)
        if keys == "ALT + Tab" then
            assert(type(fn) == "function", "A-Tab must be a function bind")
            alt_tab = fn
        end
    end,
    define_submap = function(name, reset_or_fn, maybe_fn)
        local fn = type(reset_or_fn) == "function" and reset_or_fn or maybe_fn
        if type(fn) == "function" then
            fn()
        end
    end,
}, {
    __index = function(_, key)
        if fixture.no_workspace_windows and key == "get_workspace_windows" then
            return nil
        end
        return function() end
    end,
})
if fixture.no_workspace_windows then
    hl.get_workspace_windows = nil
end
_G.hl = hl
dofile(os.getenv("ALT_TAB_KEYS"))
assert(alt_tab, "missing ALT + Tab bind")
alt_tab()
for _, line in ipairs(dispatched) do
    print(line)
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


class HyprAltTabTest(unittest.TestCase):
    """Run the real keys.lua A-Tab callback against synthetic Lua cascade state."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="hypr-alt-tab-"))
        self.harness = self.tmp / "harness.lua"
        self.harness.write_text(HARNESS)
        self.fixture = self.tmp / "fixture.lua"

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def dispatched(self, fixture):
        self.fixture.write_text("return " + lua_value(fixture) + "\n")
        env = dict(os.environ)
        env["ALT_TAB_FIXTURE"] = str(self.fixture)
        env["ALT_TAB_KEYS"] = str(KEYS_LUA)
        env["HYPRLAND_INSTANCE_SIGNATURE"] = "sig-test"
        result = subprocess.run(
            ["lua", str(self.harness)], env=env, capture_output=True, text=True, check=True
        )
        return result.stdout.splitlines()

    def test_standard_layout_keeps_tiled_only_cycle(self):
        expected = ["cycle_next tiled=true"]
        for fixture in (
            {"no_global": True, "ws": {"id": "1"}, "live": {}},
            {"hypr_cascade": None, "ws": {"id": "1"}, "live": {}},
            {
                "hypr_cascade": {"session": "other-sig", "ids": {"1": {"0xaaa": True}}},
                "ws": {"id": "1"},
                "live": [{"address": "0xaaa"}],
            },
            {
                "hypr_cascade": {"session": "sig-test", "ids": {"2": {"0xaaa": True}}},
                "ws": {"id": "1"},
                "live": [{"address": "0xaaa"}],
            },
            {
                "hypr_cascade": {"session": "sig-test", "ids": {"1": {"0xaaa": True}}},
                "ws": {"id": "1"},
                "live": [{"address": "0xbbb"}],
            },
            {
                "hypr_cascade": {"session": "sig-test", "ids": {}},
                "ws": {"id": "1"},
                "live": [{"address": "0xaaa"}],
            },
            {
                "hypr_cascade": {"ids": {"1": {"0xaaa": True}}},
                "ws": {"id": "1"},
                "live": [{"address": "0xaaa"}],
            },
            {
                "hypr_cascade": {"session": "sig-test", "ids": {"1": {"0xaaa": True}}},
                "ws": {"id": "1"},
                "live": [{"address": "0xaaa"}],
                "no_workspace_windows": True,
            },
        ):
            with self.subTest(fixture=fixture):
                self.assertEqual(self.dispatched(fixture), expected)

    def test_active_cascade_cycles_all_and_raises(self):
        fixture = {
            "hypr_cascade": {
                "session": "sig-test",
                "ids": {"1": {"0xaaa": True, "0xbbb": True}, "2": {"0xccc": True}},
            },
            "ws": {"id": "1"},
            "live": [{"address": "0xaaa"}, {"address": "0xddd"}],
        }
        self.assertEqual(
            self.dispatched(fixture),
            ["cycle_next", "alter_zorder mode=top"],
        )

    def test_active_cascade_matches_sanitized_workspace_key(self):
        fixture = {
            "hypr_cascade": {"session": "sig-test", "ids": {"5_code": {"0xaaa": True}}},
            "ws": {"id": "5/code"},
            "live": [{"address": "0xaaa"}],
        }
        self.assertEqual(
            self.dispatched(fixture),
            ["cycle_next", "alter_zorder mode=top"],
        )


if __name__ == "__main__":
    unittest.main()
