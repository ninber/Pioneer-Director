"""Navigation policy: no disabled notebook tabs, including after edits."""
import ast
from pathlib import Path
import unittest


class StudioNavigationTests(unittest.TestCase):
    def test_navigation_never_disabled(self):
        # Source-level guard also runs on CI hosts without Tk or a display.
        module = ast.parse((Path(__file__).resolve().parents[1] /
                            "pioneer_director/gui.py").read_text(encoding="utf-8"))
        for call in ast.walk(module):
            if isinstance(call, ast.Call) and isinstance(call.func, ast.Attribute) and call.func.attr == "tab":
                for keyword in call.keywords:
                    if keyword.arg == "state":
                        self.assertIsInstance(keyword.value, ast.Constant)
                        self.assertNotEqual(keyword.value.value, "disabled")
