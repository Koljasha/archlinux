#!/usr/bin/env python3
"""Smoke tests for the kebab-case wm-floating.sh / wm-cascade.sh dispatchers."""

from __future__ import annotations

import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1]


class CliWrapperTest(unittest.TestCase):
    """Verify wrappers forward args, stdout/stderr and exit codes."""

    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="wm-wrapper-test-"))
        self.env = {
            "PATH": os.environ.get("PATH", ""),
            "HOME": str(self.tmp),
            "XDG_RUNTIME_DIR": str(self.tmp),
            "PYTHONPATH": "",
        }

    def tearDown(self) -> None:
        import shutil

        shutil.rmtree(self.tmp, ignore_errors=True)

    def call(self, wrapper: str, *args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [str(SCRIPTS / wrapper), *args],
            env=self.env,
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )

    def test_wm_floating_wrapper_dispatch(self) -> None:
        self.assertFalse((SCRIPTS / "toggle-floating.py").exists())
        self.assertFalse((SCRIPTS / "toggle-floating-all.py").exists())
        self.assertFalse((SCRIPTS / "floating-layout.py").exists())
        missing = self.call("wm-floating.sh")
        self.assertEqual(missing.returncode, 2)
        self.assertIn("toggle-all", missing.stderr)
        bad = self.call("wm-floating.sh", "unknown")
        self.assertEqual(bad.returncode, 2)
        self.assertIn("usage:", bad.stderr)
        usage = self.call("wm-floating.sh", "toggle-active", "--help")
        self.assertEqual(usage.returncode, 0)
        self.assertIn("wm-floating.sh toggle-active", usage.stdout)
        layout = self.call("wm-floating.sh", "layout", "niri")
        self.assertEqual(layout.returncode, 2)
        self.assertIn("usage: wm-floating.sh layout", layout.stderr)

    def test_wm_cascade_wrapper_dispatch(self) -> None:
        self.assertFalse((SCRIPTS / "cascade_listener.py").exists())
        self.assertFalse((SCRIPTS / "cascade_bar_state.py").exists())
        self.assertFalse((SCRIPTS / "cascade-hypr-open.py").exists())
        missing = self.call("wm-cascade.sh")
        self.assertEqual(missing.returncode, 2)
        self.assertIn("listen", missing.stderr)
        self.assertIn("focus-next", missing.stderr)
        self.assertEqual(self.call("wm-cascade.sh", "focus-next", "i3").returncode, 2)
        bad = self.call("wm-cascade.sh", "listen", "niri")
        self.assertEqual(bad.returncode, 2)
        self.assertIn("usage: wm-cascade.sh listen", bad.stderr)
        bar = self.call("wm-cascade.sh", "bar-state", "waybar", "niri")
        self.assertEqual(bar.returncode, 0, bar.stderr)
        self.assertEqual(json.loads(bar.stdout), {"text": "", "class": "cascade-inactive"})
        hypr = self.call("wm-cascade.sh", "hypr-open", "--bad")
        self.assertEqual(hypr.returncode, 2)
        self.assertIn("usage: wm-cascade.sh hypr-open", hypr.stderr)


if __name__ == "__main__":
    unittest.main()
