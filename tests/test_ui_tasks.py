"""界面后台任务编排测试。"""

from __future__ import annotations

import tempfile
import unittest
import zipfile
from pathlib import Path

from core.convert import ConvertError
from ui.tasks import compress_selected, extract_archives, run_conversion


class TestUiTasks(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.source = self.root / "note.txt"
        self.source.write_text("offline", encoding="utf-8")

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_compress_selected_uses_output_directory(self) -> None:
        output_dir = self.root / "archives"
        entries = [{"path": str(self.source), "name": self.source.name, "checked": True}]

        output = compress_selected(entries, str(output_dir), None, None)

        self.assertEqual(Path(output).parent.resolve(), output_dir.resolve())
        self.assertTrue(Path(output).is_file())
        with zipfile.ZipFile(output) as archive_file:
            self.assertEqual(archive_file.namelist(), [self.source.name])

    def test_extract_archives_reports_completion(self) -> None:
        archive_path = self.root / "bundle.zip"
        with zipfile.ZipFile(archive_path, "w") as archive_file:
            archive_file.writestr("inside.txt", "local")
        completed: list[tuple[int, int, int]] = []

        output_dir = extract_archives(
            [str(archive_path)], None, None,
            lambda index, total, count: completed.append((index, total, count)),
        )

        self.assertEqual(completed, [(1, 1, 1)])
        self.assertEqual(Path(output_dir).name, "bundle")
        self.assertEqual((Path(output_dir) / "inside.txt").read_text(encoding="utf-8"), "local")

    def test_unknown_converter_raises_business_error(self) -> None:
        with self.assertRaisesRegex(ConvertError, "未知的转换操作"):
            run_conversion("missing:key", [str(self.source)], None, None, None)


if __name__ == "__main__":
    unittest.main()
