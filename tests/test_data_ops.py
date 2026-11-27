"""
表格数据与标记语言互转的自动化测试（unittest）。

覆盖：CSV / XLSX / JSON 互转、Markdown→HTML、Word→HTML，以及非法输入兜底。

运行方式（项目根目录）：
    python -m unittest discover -s tests -v
"""

from __future__ import annotations

import csv
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core import data_ops  # noqa: E402


class TestTableConvert(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp())
        self.csv = self.tmp / "data.csv"
        self.csv.write_text("name,age\nAda,30\nBob,25\n", encoding="utf-8-sig")

        self.xlsx = self.tmp / "data.xlsx"
        from openpyxl import Workbook

        wb = Workbook()
        ws = wb.active
        ws.append(["name", "age"])
        ws.append(["Ada", "30"])
        ws.append(["Bob", "25"])
        wb.save(self.xlsx)

        self.json = self.tmp / "data.json"
        self.json.write_text(
            json.dumps([{"name": "Ada", "age": "30"}, {"name": "Bob", "age": "25"}],
                       ensure_ascii=False),
            encoding="utf-8",
        )

        self.tsv = self.tmp / "data.tsv"
        self.tsv.write_text("name\tage\nAda\t30\nBob\t25\n", encoding="utf-8-sig")

    def tearDown(self) -> None:
        """每个用例后清理临时目录，避免在系统 Temp 残留垃圾。"""
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_csv_to_xlsx(self) -> None:
        out = data_ops.convert_table(str(self.csv), ".xlsx")
        from openpyxl import load_workbook

        wb = load_workbook(out, read_only=True)
        rows = list(wb.active.iter_rows(values_only=True))
        wb.close()
        self.assertEqual(rows[0], ("name", "age"))
        self.assertEqual(rows[1], ("Ada", "30"))

    def test_xlsx_to_csv(self) -> None:
        out = data_ops.convert_table(str(self.xlsx), ".csv")
        with open(out, encoding="utf-8-sig", newline="") as f:
            rows = list(csv.DictReader(f))
        self.assertEqual(rows[0]["name"], "Ada")
        self.assertEqual(rows[1]["age"], "25")

    def test_csv_to_json(self) -> None:
        out = data_ops.convert_table(str(self.csv), ".json")
        data = json.loads(Path(out).read_text(encoding="utf-8"))
        self.assertEqual(data[0]["name"], "Ada")
        self.assertEqual(data[1]["age"], "25")

    def test_json_to_csv(self) -> None:
        out = data_ops.convert_table(str(self.json), ".csv")
        with open(out, encoding="utf-8-sig", newline="") as f:
            rows = list(csv.DictReader(f))
        self.assertEqual(rows[0]["name"], "Ada")

    def test_csv_to_tsv(self) -> None:
        out = data_ops.convert_table(str(self.csv), ".tsv")
        with open(out, encoding="utf-8-sig", newline="") as f:
            rows = list(csv.DictReader(f, delimiter="\t"))
        self.assertEqual(rows[0]["name"], "Ada")
        self.assertEqual(rows[1]["age"], "25")

    def test_tsv_to_csv(self) -> None:
        out = data_ops.convert_table(str(self.tsv), ".csv")
        with open(out, encoding="utf-8-sig", newline="") as f:
            rows = list(csv.DictReader(f))
        self.assertEqual(rows[0]["name"], "Ada")

    def test_tsv_to_json(self) -> None:
        out = data_ops.convert_table(str(self.tsv), ".json")
        data = json.loads(Path(out).read_text(encoding="utf-8"))
        self.assertEqual(len(data), 2)
        self.assertEqual(data[0]["age"], "30")

    def test_xlsx_to_json(self) -> None:
        out = data_ops.convert_table(str(self.xlsx), ".json")
        data = json.loads(Path(out).read_text(encoding="utf-8"))
        self.assertEqual(len(data), 2)

    def test_same_format_rejected(self) -> None:
        with self.assertRaises(data_ops.ConvertError):
            data_ops.convert_table(str(self.csv), ".csv")

    def test_non_array_json_rejected(self) -> None:
        bad = self.tmp / "obj.json"
        bad.write_text('{"name": "Ada"}', encoding="utf-8")
        with self.assertRaises(data_ops.ConvertError):
            data_ops.convert_table(str(bad), ".csv")

    def test_missing_path_rejected(self) -> None:
        with self.assertRaises(data_ops.ConvertError):
            data_ops.convert_table(str(self.tmp / "nope.csv"), ".xlsx")


class TestMarkupHtml(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp())

    def tearDown(self) -> None:
        """每个用例后清理临时目录，避免在系统 Temp 残留垃圾。"""
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_markdown_to_html(self) -> None:
        md = self.tmp / "readme.md"
        md.write_text("# 标题\n\n正文内容", encoding="utf-8")
        out = data_ops.markdown_to_html(str(md))
        html = Path(out).read_text(encoding="utf-8")
        self.assertIn("<h1>标题</h1>", html)
        self.assertIn("正文内容", html)

    def test_docx_to_html(self) -> None:
        from docx import Document

        docx = self.tmp / "doc.docx"
        doc = Document()
        doc.add_paragraph("你好世界")
        doc.save(docx)

        out = data_ops.docx_to_html(str(docx))
        html = Path(out).read_text(encoding="utf-8")
        self.assertIn("你好世界", html)
        self.assertIn("<p>", html)

    def test_bad_docx_rejected(self) -> None:
        fake = self.tmp / "fake.docx"
        fake.write_text("not a docx", encoding="utf-8")
        with self.assertRaises(data_ops.ConvertError):
            data_ops.docx_to_html(str(fake))

    def test_txt_to_html(self) -> None:
        txt = self.tmp / "note.txt"
        txt.write_text("第一行\n第二行 <标签>", encoding="utf-8")
        out = data_ops.plain_text_to_html(str(txt))
        html = Path(out).read_text(encoding="utf-8")
        self.assertIn("第一行", html)
        self.assertIn("&lt;标签&gt;", html)  # 特殊字符已转义
        self.assertIn("<br>", html)

    def test_html_to_text_strips_tags(self) -> None:
        html_file = self.tmp / "page.html"
        html_file.write_text(
            "<html><head><title>页面标题</title><script>var x=1;</script></head>"
            "<body><p>正文第一段</p><p>正文第二段</p></body></html>",
            encoding="utf-8",
        )
        out = data_ops.html_to_text(str(html_file))
        text = Path(out).read_text(encoding="utf-8")
        self.assertIn("正文第一段", text)
        self.assertIn("正文第二段", text)
        self.assertNotIn("页面标题", text)
        self.assertNotIn("var x", text)

    def test_wrap_html_escapes_title(self) -> None:
        """标题中的特殊字符必须被转义，避免破坏 HTML 结构。"""
        html = data_ops._wrap_html('a<b>&"c"', "body")
        self.assertIn("&lt;b&gt;", html)
        self.assertIn("&amp;", html)
        self.assertNotIn("<title>a<b>", html)


if __name__ == "__main__":
    unittest.main()
