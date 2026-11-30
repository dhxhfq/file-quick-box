"""批量重命名与文件哈希核心模块测试。"""

from __future__ import annotations

import hashlib
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core import file_ops  # noqa: E402
from core.errors import TaskCanceledError  # noqa: E402


class TestBatchRename(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp())
        self.alpha = self.tmp / "alpha.txt"
        self.beta = self.tmp / "beta.md"
        self.alpha.write_text("alpha", encoding="utf-8")
        self.beta.write_text("beta", encoding="utf-8")

    def tearDown(self) -> None:
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_rename_template_preserves_extensions_and_order(self) -> None:
        progress: list[tuple[int, int, str]] = []
        results = file_ops.batch_rename(
            [str(self.alpha), str(self.beta)],
            "{name}_{index:02d}",
            on_progress=lambda done, total, name: progress.append((done, total, name)),
        )

        self.assertEqual(
            [Path(item.new_path).name for item in results],
            ["alpha_01.txt", "beta_02.md"],
        )
        self.assertTrue((self.tmp / "alpha_01.txt").exists())
        self.assertTrue((self.tmp / "beta_02.md").exists())
        self.assertFalse(self.alpha.exists())
        self.assertEqual(progress[-1], (2, 2, "beta_02.md"))
        self.assertEqual(
            (self.tmp / "alpha_01.txt").read_text(encoding="utf-8"), "alpha"
        )

    def test_folder_can_be_renamed_without_suffix(self) -> None:
        folder = self.tmp / "archive.v1"
        folder.mkdir()
        result = file_ops.batch_rename([str(folder)], "资料_{index}")
        self.assertEqual(Path(result[0].new_path).name, "资料_1")
        self.assertTrue((self.tmp / "资料_1").is_dir())

    def test_existing_target_is_not_overwritten(self) -> None:
        occupied = self.tmp / "alpha_01.txt"
        occupied.write_text("keep", encoding="utf-8")

        with self.assertRaises(file_ops.FileOpError):
            file_ops.batch_rename([str(self.alpha)], "{name}_{index:02d}")

        self.assertEqual(self.alpha.read_text(encoding="utf-8"), "alpha")
        self.assertEqual(occupied.read_text(encoding="utf-8"), "keep")

    def test_duplicate_targets_rejected(self) -> None:
        second = self.tmp / "second.txt"
        second.write_text("second", encoding="utf-8")
        with self.assertRaises(file_ops.FileOpError):
            file_ops.batch_rename([str(self.alpha), str(second)], "same")

    def test_invalid_pattern_rejected(self) -> None:
        with self.assertRaises(file_ops.FileOpError):
            file_ops.batch_rename([str(self.alpha)], "{unknown}")
        with self.assertRaises(file_ops.FileOpError):
            file_ops.batch_rename([str(self.alpha)], "../{name}")
        with self.assertRaises(file_ops.FileOpError):
            file_ops.batch_rename([str(self.alpha)], "{index:x}")

    def test_missing_source_rejected(self) -> None:
        with self.assertRaises(file_ops.FileOpError):
            file_ops.batch_rename([str(self.tmp / "missing.txt")], "{name}_new")

    def test_cancel_leaves_names_unchanged(self) -> None:
        with self.assertRaises(TaskCanceledError):
            file_ops.batch_rename(
                [str(self.alpha), str(self.beta)],
                "{name}_new",
                should_cancel=lambda: True,
            )
        self.assertTrue(self.alpha.exists())
        self.assertTrue(self.beta.exists())

    def test_same_template_is_noop(self) -> None:
        results = file_ops.batch_rename([str(self.alpha)], "{name}")
        self.assertEqual(results, [])
        self.assertTrue(self.alpha.exists())

    def test_chained_targets_are_staged_safely(self) -> None:
        first = self.tmp / "a.txt"
        second = self.tmp / "a_1.txt"
        first.write_text("first", encoding="utf-8")
        second.write_text("second", encoding="utf-8")

        file_ops.batch_rename([str(first), str(second)], "{name}_1")

        self.assertEqual(
            (self.tmp / "a_1.txt").read_text(encoding="utf-8"), "first"
        )
        self.assertEqual(
            (self.tmp / "a_1_1.txt").read_text(encoding="utf-8"), "second"
        )

    def test_failure_during_second_phase_restores_all_names(self) -> None:
        real_rename = Path.rename
        call_count = {"value": 0}

        def flaky_rename(path: Path, target: Path):
            call_count["value"] += 1
            if call_count["value"] == 4:
                raise OSError("simulated rename failure")
            return real_rename(path, target)

        with patch.object(Path, "rename", flaky_rename):
            with self.assertRaises(file_ops.FileOpError):
                file_ops.batch_rename(
                    [str(self.alpha), str(self.beta)], "{name}_renamed"
                )

        self.assertEqual(self.alpha.read_text(encoding="utf-8"), "alpha")
        self.assertEqual(self.beta.read_text(encoding="utf-8"), "beta")
        self.assertFalse(any(self.tmp.glob(".filequickbox-*.tmp")))


class TestFileHash(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp())
        self.file = self.tmp / "hello.txt"
        self.file.write_bytes(b"hello")

    def tearDown(self) -> None:
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_known_hashes(self) -> None:
        expected = {
            "sha256": hashlib.sha256(b"hello").hexdigest(),
            "sha1": hashlib.sha1(b"hello").hexdigest(),
            "md5": hashlib.md5(b"hello").hexdigest(),
        }
        for algorithm, digest in expected.items():
            with self.subTest(algorithm=algorithm):
                self.assertEqual(file_ops.hash_file(str(self.file), algorithm), digest)

    def test_batch_hashes_and_progress(self) -> None:
        second = self.tmp / "second.bin"
        second.write_bytes(b"world")
        progress: list[tuple[int, int, str]] = []
        results = file_ops.hash_files(
            [str(self.file), str(second)],
            "sha256",
            on_progress=lambda done, total, name: progress.append((done, total, name)),
        )
        self.assertEqual(len(results), 2)
        self.assertEqual(progress, [(1, 2, "hello.txt"), (2, 2, "second.bin")])

    def test_directory_and_unknown_algorithm_rejected(self) -> None:
        with self.assertRaises(file_ops.FileOpError):
            file_ops.hash_files([str(self.tmp)])
        with self.assertRaises(file_ops.FileOpError):
            file_ops.hash_file(str(self.file), "sha512")

    def test_hash_canceled(self) -> None:
        with self.assertRaises(TaskCanceledError):
            file_ops.hash_files(
                [str(self.file)], should_cancel=lambda: True
            )


if __name__ == "__main__":
    unittest.main(verbosity=2)
