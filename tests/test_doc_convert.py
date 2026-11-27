"""
文档类转换核心模块的自动化测试（unittest）。

覆盖：txt/md ↔ docx 互转、PDF 提取文字、扫描件无文字层拒绝、损坏文件与非法格式兜底。

运行方式（在项目根目录）：
    python -m unittest discover -s tests -v
"""

from __future__ import annotations

import shutil
import sys
import tempfile
import unittest
from pathlib import Path

import pymupdf
from PIL import Image

# 把项目根目录加入导入路径，保证 `core` 包可被找到
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core import convert  # noqa: E402


def _make_docx(path: Path, lines: list[str]) -> None:
    from docx import Document

    doc = Document()
    for line in lines:
        doc.add_paragraph(line)
    doc.save(path)


class TestDocConvert(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp())

    def tearDown(self) -> None:
        """每个用例后清理临时目录，避免在系统 Temp 残留垃圾。"""
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_txt_to_docx(self) -> None:
        """txt 转 docx：段落数与原行数一致，产物可被 python-docx 打开。"""
        src = self.tmp / "note.txt"
        src.write_text("第一行\n第二行\n第三行", encoding="utf-8")
        outs = convert.text_to_docx([str(src)])
        self.assertEqual(len(outs), 1)
        docx_path = Path(outs[0])
        self.assertTrue(docx_path.exists())
        self.assertTrue(docx_path.name.endswith(".docx"))

        from docx import Document

        doc = Document(str(docx_path))
        paragraphs = [p.text for p in doc.paragraphs]
        self.assertEqual(paragraphs, ["第一行", "第二行", "第三行"])

    def test_md_to_docx(self) -> None:
        """md 文件同样可作为输入转为 docx。"""
        src = self.tmp / "readme.md"
        src.write_text("# 标题\n正文内容", encoding="utf-8")
        outs = convert.text_to_docx([str(src)])
        self.assertTrue(Path(outs[0]).exists())

    def test_docx_to_txt_roundtrip(self) -> None:
        """docx 转 txt：提取出的文字与写入时一致。"""
        src = self.tmp / "doc.docx"
        _make_docx(src, ["段落甲", "段落乙"])
        outs = convert.docx_to_text([str(src)], "TXT")
        self.assertEqual(len(outs), 1)
        out = Path(outs[0])
        self.assertTrue(out.name.endswith(".txt"))
        self.assertEqual(out.read_text(encoding="utf-8"), "段落甲\n段落乙")

    def test_docx_to_md_extension(self) -> None:
        """docx 转 md 时产物扩展名为 .md。"""
        src = self.tmp / "doc.docx"
        _make_docx(src, ["一行"])
        outs = convert.docx_to_text([str(src)], "MD")
        self.assertTrue(Path(outs[0]).name.endswith(".md"))

    def test_pdf_to_text_extracts_layer(self) -> None:
        """含文字层的 PDF 应能提取出原文。"""
        pdf = self.tmp / "text.pdf"
        doc = pymupdf.open()
        page = doc.new_page()
        page.insert_text((72, 72), "Hello FileQuickBox", fontsize=12)
        doc.save(pdf)
        doc.close()

        out = convert.pdf_to_text(str(pdf))
        self.assertTrue(Path(out).exists())
        self.assertIn("Hello FileQuickBox", Path(out).read_text(encoding="utf-8"))

    def test_scanned_pdf_without_text_layer_rejected(self) -> None:
        """纯图片（扫描版）PDF 提取不到文字，应抛出业务错误。"""
        img = self.tmp / "scan.png"
        Image.new("RGB", (80, 60), (200, 200, 200)).save(img)
        pdf = convert.images_to_pdf([str(img)])
        with self.assertRaises(convert.ConvertError):
            convert.pdf_to_text(pdf)

    def test_bad_docx_rejected(self) -> None:
        """伪造的损坏 docx 应被拒绝。"""
        fake = self.tmp / "fake.docx"
        fake.write_text("not a docx", encoding="utf-8")
        with self.assertRaises(convert.ConvertError):
            convert.docx_to_text([str(fake)])

    def test_invalid_docx_target_rejected(self) -> None:
        """docx 转文本传入非法目标格式应抛出业务错误。"""
        src = self.tmp / "doc.docx"
        _make_docx(src, ["x"])
        with self.assertRaises(convert.ConvertError):
            convert.docx_to_text([str(src)], "DOCX")

    def test_missing_path_rejected(self) -> None:
        """不存在的路径应抛出业务错误。"""
        with self.assertRaises(convert.ConvertError):
            convert.text_to_docx([str(self.tmp / "nope.txt")])


if __name__ == "__main__":
    unittest.main()
