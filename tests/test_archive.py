"""
核心压缩 / 解压模块的自动化测试（标准库 unittest，无需额外依赖）。

运行方式（在项目根目录）：
    python -m unittest discover -s tests -v
"""

from __future__ import annotations

import shutil
import sys
import tarfile
import tempfile
import unittest
import zipfile
from pathlib import Path

# 把项目根目录加入导入路径，保证 `core` 包可被找到
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core import archive  # noqa: E402
from core.errors import TaskCanceledError  # noqa: E402


class TestArchive(unittest.TestCase):
    def setUp(self) -> None:
        """每个用例前创建独立临时目录，避免互相污染。"""
        self.tmp = Path(tempfile.mkdtemp())
        self.src = self.tmp / "demo_folder"
        (self.src / "sub").mkdir(parents=True)
        (self.src / "a.txt").write_text("hello", encoding="utf-8")
        (self.src / "sub" / "b.txt").write_text("world", encoding="utf-8")

    def tearDown(self) -> None:
        """每个用例后清理临时目录，避免在系统 Temp 残留垃圾。"""
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_compress_extract_roundtrip(self) -> None:
        """压缩后再解压，内容与层级应保持一致（保留顶层文件夹）。"""
        zip_path = archive.compress([str(self.src)])
        self.assertTrue(Path(zip_path).exists())

        out = self.tmp / "out"
        extracted = archive.extract(zip_path, str(out))
        self.assertEqual(len(extracted), 2)
        # 包内保留了顶层文件夹 demo_folder
        self.assertEqual(
            (out / "demo_folder" / "a.txt").read_text(encoding="utf-8"), "hello"
        )
        self.assertEqual(
            (out / "demo_folder" / "sub" / "b.txt").read_text(encoding="utf-8"),
            "world",
        )

    def test_folder_keeps_top_level_directory(self) -> None:
        """压缩文件夹时，包内应以文件夹名作为顶层目录，内容不平铺。"""
        zip_path = archive.compress([str(self.src)])
        with zipfile.ZipFile(zip_path) as zf:
            names = zf.namelist()
        self.assertIn("demo_folder/a.txt", names)
        self.assertIn("demo_folder/sub/b.txt", names)
        # 不应出现平铺到根的条目
        self.assertNotIn("a.txt", names)

    def test_multiple_files_are_flat_without_dot_entries(self) -> None:
        """多个文件压缩时平铺为文件名，不得出现重复的 '.' 条目。"""
        f1 = self.tmp / "one.txt"
        f2 = self.tmp / "two.txt"
        f1.write_text("1", encoding="utf-8")
        f2.write_text("2", encoding="utf-8")
        zip_path = archive.compress([str(f1), str(f2)])
        with zipfile.ZipFile(zip_path) as zf:
            names = zf.namelist()
        self.assertEqual(sorted(names), ["one.txt", "two.txt"])
        self.assertNotIn(".", names)

    def test_zip_not_inside_source_folder(self) -> None:
        """输出压缩包应位于被压缩文件夹的同级，而不是文件夹内部。"""
        zip_path = Path(archive.compress([str(self.src)]))
        self.assertNotIn(self.src.name, zip_path.parent.parts)

    def test_is_zip(self) -> None:
        """只认能真正打开的 zip，扩展名不符或损坏都判为 False。"""
        zip_path = archive.compress([str(self.src)])
        self.assertTrue(archive.is_zip(zip_path))
        self.assertFalse(archive.is_zip(str(self.src / "a.txt")))

    def test_zip_slip_blocked(self) -> None:
        """含 ../ 越界路径的恶意压缩包必须被拒绝解压。"""
        evil = self.tmp / "evil.zip"
        with zipfile.ZipFile(evil, "w") as zf:
            zf.writestr("../evil.txt", "x")
        with self.assertRaises(archive.ArchiveError):
            archive.extract(str(evil), str(self.tmp / "evil_out"))

    def test_repeat_compress_gets_unique_name(self) -> None:
        """重复压缩同一来源，输出文件应自动加序号后缀，不覆盖旧包。"""
        first = archive.compress([str(self.src)])
        second = archive.compress([str(self.src)])
        self.assertNotEqual(first, second)
        self.assertTrue(Path(second).exists())

    def test_empty_input_raises(self) -> None:
        """空输入应抛出友好的业务错误。"""
        with self.assertRaises(archive.ArchiveError):
            archive.compress([])

    def test_missing_path_raises(self) -> None:
        """不存在的路径应抛出友好的业务错误。"""
        with self.assertRaises(archive.ArchiveError):
            archive.compress([str(self.tmp / "no_such_path")])

    def test_extract_rejects_too_many_entries(self) -> None:
        """条目数量超过安全上限的压缩包必须被拒绝解压。"""
        zip_path = archive.compress([str(self.src)])
        old = archive.MAX_EXTRACT_ENTRIES
        archive.MAX_EXTRACT_ENTRIES = 1
        try:
            with self.assertRaises(archive.ArchiveError):
                archive.extract(zip_path, str(self.tmp / "out_many"))
        finally:
            archive.MAX_EXTRACT_ENTRIES = old

    def test_extract_rejects_oversized_member(self) -> None:
        """单个条目解压后大小超过上限必须被拒绝（解压炸弹防护）。"""
        big = self.tmp / "big.bin"
        big.write_bytes(b"x" * 100)
        zip_path = archive.compress([str(big)])
        old = archive.MAX_EXTRACT_SINGLE_BYTES
        archive.MAX_EXTRACT_SINGLE_BYTES = 10
        try:
            with self.assertRaises(archive.ArchiveError):
                archive.extract(zip_path, str(self.tmp / "out_big"))
        finally:
            archive.MAX_EXTRACT_SINGLE_BYTES = old

    def test_extract_rejects_total_size_overflow(self) -> None:
        """累计解压后总大小超过上限必须被拒绝。"""
        f1 = self.tmp / "p1.txt"
        f2 = self.tmp / "p2.txt"
        f1.write_text("x" * 8, encoding="utf-8")
        f2.write_text("x" * 8, encoding="utf-8")
        zip_path = archive.compress([str(f1), str(f2)])
        old = archive.MAX_EXTRACT_TOTAL_BYTES
        archive.MAX_EXTRACT_TOTAL_BYTES = 10
        try:
            with self.assertRaises(archive.ArchiveError):
                archive.extract(zip_path, str(self.tmp / "out_total"))
        finally:
            archive.MAX_EXTRACT_TOTAL_BYTES = old

    def test_compress_canceled(self) -> None:
        """取消回调置位时，压缩循环应在检查点中断并抛取消异常。"""
        with self.assertRaises(TaskCanceledError):
            archive.compress([str(self.src)], should_cancel=lambda: True)


class TestTarExtract(unittest.TestCase):
    """tar / tar.gz / tar.bz2 / tar.xz 解压测试（标准库 tarfile）。"""

    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp())
        self.src = self.tmp / "demo_folder"
        (self.src / "sub").mkdir(parents=True)
        (self.src / "a.txt").write_text("hello", encoding="utf-8")
        (self.src / "sub" / "b.txt").write_text("world", encoding="utf-8")
        self.tgz = self.tmp / "demo.tar.gz"
        with tarfile.open(self.tgz, "w:gz") as t:
            t.add(self.src, arcname="demo_folder")

    def tearDown(self) -> None:
        """每个用例后清理临时目录，避免在系统 Temp 残留垃圾。"""
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_extract_tar_gz_keeps_structure(self) -> None:
        out = self.tmp / "out"
        extracted = archive.extract_tar(str(self.tgz), str(out))
        self.assertEqual(len(extracted), 2)
        self.assertEqual(
            (out / "demo_folder" / "a.txt").read_text(encoding="utf-8"), "hello"
        )
        self.assertEqual(
            (out / "demo_folder" / "sub" / "b.txt").read_text(encoding="utf-8"),
            "world",
        )

    def test_is_tar(self) -> None:
        self.assertTrue(archive.is_tar(str(self.tgz)))
        self.assertFalse(archive.is_tar(str(self.src / "a.txt")))

    def test_archive_base_name_strips_suffixes(self) -> None:
        self.assertEqual(archive.archive_base_name("data.tar.gz"), "data")
        self.assertEqual(archive.archive_base_name("data.tgz"), "data")
        self.assertEqual(archive.archive_base_name("data.tar.xz"), "data")
        self.assertEqual(archive.archive_base_name("data.zip"), "data")

    def test_tar_slip_blocked(self) -> None:
        """含 ../ 越界路径的恶意 tar 包必须被拒绝解压。"""
        import io

        evil = self.tmp / "evil.tar.gz"
        with tarfile.open(evil, "w:gz") as t:
            info = tarfile.TarInfo("../evil.txt")
            data = b"x"
            info.size = len(data)
            t.addfile(info, io.BytesIO(data))
        with self.assertRaises(archive.ArchiveError):
            archive.extract_tar(str(evil), str(self.tmp / "evil_out"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
