"""界面状态与文件选择逻辑测试。"""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from ui.state import AppState


class TestAppState(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.first = self.root / "first.txt"
        self.second = self.root / "second.txt"
        self.first.write_text("one", encoding="utf-8")
        self.second.write_text("two", encoding="utf-8")
        self.state = AppState()

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_add_avoids_duplicate_paths(self) -> None:
        self.assertTrue(self.state.add(str(self.first), self.first.name))
        self.assertFalse(self.state.add(str(self.first), self.first.name))
        self.assertEqual(len(self.state.selected), 1)
        self.assertTrue(self.state.selected[0]["checked"])

    def test_toggle_and_select_all_state(self) -> None:
        self.state.add(str(self.first), self.first.name)
        self.state.add(str(self.second), self.second.name)
        self.assertIs(self.state.select_all_state(), True)

        self.state.toggle(0, False)
        self.assertIsNone(self.state.select_all_state())
        self.state.toggle_all(False)
        self.assertIs(self.state.select_all_state(), False)
        self.state.toggle_all(True)
        self.assertIs(self.state.select_all_state(), True)

    def test_bulk_toggle_skips_missing_paths(self) -> None:
        self.state.add(str(self.first), self.first.name)
        missing = self.root / "missing.txt"
        self.state.add(str(missing), missing.name)

        self.state.toggle_all(False)

        self.assertFalse(self.state.selected[0]["checked"])
        self.assertTrue(self.state.selected[1]["checked"])
        self.assertEqual(self.state.alive_entries(), [self.state.selected[0]])

    def test_remove_and_clear(self) -> None:
        self.state.add(str(self.first), self.first.name)
        self.state.add(str(self.second), self.second.name)
        self.state.remove(0)
        self.assertEqual([item["name"] for item in self.state.selected], ["second.txt"])

        self.state.clear()
        self.assertEqual(self.state.selected, [])
        self.assertIs(self.state.select_all_state(), False)


if __name__ == "__main__":
    unittest.main()
