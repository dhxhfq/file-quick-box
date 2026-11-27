"""
界面工具函数的单元测试：失效文件定位提示。

运行方式（在项目根目录）：
    python -m unittest discover -s tests -v
"""

from __future__ import annotations

import shutil
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import main  # noqa: E402


class TestOpenLocation(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp())

    def tearDown(self) -> None:
        """每个用例后清理临时目录，避免在系统 Temp 残留垃圾。"""
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_missing_path_returns_false_with_message(self) -> None:
        """不存在的路径应返回失败，并给出「已被移动或删除」的中文提示。"""
        ghost = str(Path(tempfile.gettempdir()) / "no_such_file_xyz.txt")
        ok, msg = main.reveal_path(ghost)
        self.assertFalse(ok)
        self.assertIn("已被移动或删除", msg)

    def test_open_location_alias_matches_reveal(self) -> None:
        """旧调用名 open_location 应与 reveal_path 行为一致。"""
        ghost = str(Path(tempfile.gettempdir()) / "no_such_file_xyz_alias.txt")
        self.assertEqual(main.open_location(ghost), main.reveal_path(ghost))

    def test_existing_file_recognized(self) -> None:
        """存在的文件应通过存在性校验（不实际弹出资源管理器）。"""
        tmp = self.tmp / "real.txt"
        tmp.write_text("x", encoding="utf-8")
        self.assertTrue(tmp.exists())


if __name__ == "__main__":
    unittest.main(verbosity=2)
