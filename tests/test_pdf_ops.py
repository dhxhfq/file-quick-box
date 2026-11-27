"""
PDF 页面操作与结构化导出的自动化测试（unittest）。

覆盖：合并、逐页拆分、旋转、PDF→Markdown、PDF→JSON，以及损坏文件 / 非法角度兜底。

运行方式（项目根目录）：
    python -m unittest discover -s tests -v
"""

from __future__ import annotations

import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

import pymupdf
from pypdf import PdfReader

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core import pdf_ops  # noqa: E402


def _make_pdf(path: Path, texts: list[str]) -> None:
    doc = pymupdf.open()
    for text in texts:
        page = doc.new_page()
        page.insert_text((72, 72), text, fontsize=12)
    doc.save(path)
    doc.close()


class TestPdfOps(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp())
        self.pdf1 = self.tmp / "a.pdf"
        self.pdf2 = self.tmp / "b.pdf"
        _make_pdf(self.pdf1, ["Alpha"])
        _make_pdf(self.pdf2, ["Beta", "Gamma"])

    def tearDown(self) -> None:
        """每个用例后清理临时目录，避免在系统 Temp 残留垃圾。"""
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_merge_pdfs(self) -> None:
        out = pdf_ops.merge_pdfs([str(self.pdf1), str(self.pdf2)])
        reader = PdfReader(out)
        self.assertEqual(len(reader.pages), 3)

    def test_split_pdf(self) -> None:
        outs = pdf_ops.split_pdf(str(self.pdf2))
        self.assertEqual(len(outs), 2)
        for out in outs:
            self.assertEqual(len(PdfReader(out).pages), 1)

    def test_rotate_pdf(self) -> None:
        out = pdf_ops.rotate_pdf(str(self.pdf1), 90)
        reader = PdfReader(out)
        self.assertEqual(reader.pages[0].rotation, 90)

    def test_invalid_angle_rejected(self) -> None:
        with self.assertRaises(pdf_ops.ConvertError):
            pdf_ops.rotate_pdf(str(self.pdf1), 45)

    def test_pdf_to_markdown(self) -> None:
        out = pdf_ops.pdf_to_markdown(str(self.pdf1))
        text = Path(out).read_text(encoding="utf-8")
        self.assertIn("Alpha", text)
        self.assertTrue(out.endswith(".md"))

    def test_pdf_to_json(self) -> None:
        out = pdf_ops.pdf_to_json(str(self.pdf1))
        data = json.loads(Path(out).read_text(encoding="utf-8"))
        self.assertIn("pages", data)
        self.assertTrue(out.endswith(".json"))

    def test_pdf_to_svg(self) -> None:
        outs = pdf_ops.pdf_to_svg(str(self.pdf2))  # 两页 PDF
        self.assertEqual(len(outs), 2)
        for out in outs:
            self.assertTrue(out.endswith(".svg"))
            self.assertIn("<svg", Path(out).read_text(encoding="utf-8"))

    def test_bad_pdf_rejected(self) -> None:
        fake = self.tmp / "fake.pdf"
        fake.write_text("not a pdf", encoding="utf-8")
        with self.assertRaises(pdf_ops.ConvertError):
            pdf_ops.merge_pdfs([str(fake)])
        with self.assertRaises(pdf_ops.ConvertError):
            pdf_ops.split_pdf(str(fake))
        with self.assertRaises(pdf_ops.ConvertError):
            pdf_ops.pdf_to_markdown(str(fake))

    def test_missing_path_rejected(self) -> None:
        with self.assertRaises(pdf_ops.ConvertError):
            pdf_ops.split_pdf(str(self.tmp / "nope.pdf"))


if __name__ == "__main__":
    unittest.main()
