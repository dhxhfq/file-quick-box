"""
表格数据与标记语言互转的自动化测试（unittest）。

覆盖：CSV / TSV / XLSX / JSON / XML 表格互转、Markdown→HTML、Word→HTML，以及非法输入兜底。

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
from core.errors import TaskCanceledError  # noqa: E402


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

    def test_csv_xml_roundtrip_escapes_xml_text(self) -> None:
        src = self.tmp / "xml_roundtrip.csv"
        with open(src, "w", encoding="utf-8-sig", newline="") as f:
            writer = csv.writer(f)
            writer.writerow(["name", "note"])
            writer.writerow(["A&B", '<item> "quoted"'])
            writer.writerow(["space", "   "])

        xml_path = data_ops.convert_table(str(src), ".xml")
        xml_text = Path(xml_path).read_text(encoding="utf-8")
        self.assertIn("A&amp;B", xml_text)
        self.assertIn("&lt;item&gt;", xml_text)

        csv_path = data_ops.convert_table(xml_path, ".csv")
        with open(csv_path, encoding="utf-8-sig", newline="") as f:
            rows = list(csv.DictReader(f))
        self.assertEqual(
            rows,
            [
                {"name": "A&B", "note": '<item> "quoted"'},
                {"name": "space", "note": "   "},
            ],
        )

    def test_xml_to_json_formula_injection_is_escaped(self) -> None:
        src = self.tmp / "formula.xml"
        src.write_text(
            '<table><row><cell name="=header">=1+1</cell></row></table>',
            encoding="utf-8",
        )

        out = data_ops.convert_table(str(src), ".json")

        self.assertEqual(
            json.loads(Path(out).read_text(encoding="utf-8")),
            [{"'=header": "'=1+1"}],
        )

    def test_json_output_formula_injection_is_escaped(self) -> None:
        src = self.tmp / "formula.csv"
        src.write_text("@header\n+1+1\n", encoding="utf-8-sig")

        out = data_ops.convert_table(str(src), ".json")

        self.assertEqual(
            json.loads(Path(out).read_text(encoding="utf-8")),
            [{"'@header": "'+1+1"}],
        )

    def test_formula_escaped_column_name_collision_is_rejected(self) -> None:
        src = self.tmp / "duplicate_header.csv"
        src.write_text('"=name","\'=name"\na,b\n', encoding="utf-8-sig")

        with self.assertRaisesRegex(data_ops.ConvertError, "重复列名"):
            data_ops.convert_table(str(src), ".xlsx")

    def test_xml_rejects_invalid_schema_and_entity_declarations(self) -> None:
        invalid_inputs = {
            "wrong_root.xml": "<records><row /></records>",
            "unknown_cell.xml": "<table><row><value>1</value></row></table>",
            "entity.xml": (
                '<!DOCTYPE table [<!ENTITY x "expanded">]>'
                '<table><row><cell name="note">&x;</cell></row></table>'
            ),
        }
        for name, content in invalid_inputs.items():
            with self.subTest(name=name):
                src = self.tmp / name
                src.write_text(content, encoding="utf-8")
                with self.assertRaises(data_ops.ConvertError):
                    data_ops.convert_table(str(src), ".csv")

    def test_table_conversion_checks_cancellation_during_rows(self) -> None:
        src = self.tmp / "many_rows.csv"
        src.write_text("value\n1\n2\n3\n", encoding="utf-8-sig")
        calls = 0

        def should_cancel() -> bool:
            nonlocal calls
            calls += 1
            return calls >= 3

        with self.assertRaises(TaskCanceledError):
            data_ops.convert_table(str(src), ".xml", should_cancel=should_cancel)

    def test_cancelled_table_write_removes_partial_output(self) -> None:
        src = self.tmp / "many_rows.csv"
        src.write_text("value\n1\n2\n3\n", encoding="utf-8-sig")
        output_dir = self.tmp / "cancelled_output"
        calls = 0

        def should_cancel() -> bool:
            nonlocal calls
            calls += 1
            return calls >= 7

        with self.assertRaises(TaskCanceledError):
            data_ops.convert_table(
                str(src), ".tsv", str(output_dir), should_cancel=should_cancel
            )

        self.assertEqual(list(output_dir.iterdir()), [])
        self.assertTrue(src.is_file())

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

    def test_formula_injection_escaped(self) -> None:
        """以公式引导符开头的单元格写出时应加前导单引号，避免被表格软件当公式执行。"""
        src = self.tmp / "formula.csv"
        src.write_text(
            "name,note\n=SUM(A1:A2),=1+1\n+2,-3\n@cmd,plain\n",
            encoding="utf-8-sig",
        )
        out = data_ops.convert_table(str(src), ".xlsx")
        from openpyxl import load_workbook

        wb = load_workbook(out, read_only=True)
        rows = list(wb.active.iter_rows(values_only=True))
        wb.close()
        # 表头不以引导符开头，不加引号；引导符开头的单元格被加前导单引号防护，普通文本不变
        self.assertEqual(rows[0], ("name", "note"))
        self.assertEqual(rows[1][0], "'=SUM(A1:A2)")
        self.assertEqual(rows[1][1], "'=1+1")
        self.assertEqual(rows[2][0], "'+2")
        self.assertEqual(rows[2][1], "'-3")
        self.assertEqual(rows[3][0], "'@cmd")
        self.assertEqual(rows[3][1], "plain")

    def test_formula_injection_tsv(self) -> None:
        """TSV 写出同样做公式注入转义。"""
        src = self.tmp / "formula2.csv"
        src.write_text("v\n=1+1\n+2\n", encoding="utf-8-sig")
        out = data_ops.convert_table(str(src), ".tsv")
        with open(out, encoding="utf-8-sig", newline="") as f:
            rows = list(csv.DictReader(f, delimiter="\t"))
        self.assertTrue(rows[0]["v"].startswith("'"))
        self.assertTrue(rows[1]["v"].startswith("'"))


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

    def test_sanitize_strips_script_handlers_and_js_url(self) -> None:
        """危险脚本、事件属性、javascript: 链接必须被剥离，安全标签与文本保留。"""
        dirty = (
            "<p>安全文本</p>"
            "<script>alert('x')</script>"
            "<iframe src=\"http://evil\"></iframe>"
            "<a href=\"javascript:alert(1)\" onclick=\"evil()\">链接文本</a>"
            "<img src=\"pic.png\" alt=\"图\" onload=\"evil()\">"
        )
        clean = data_ops.sanitize_html(dirty)
        self.assertNotIn("<script", clean.lower())
        self.assertNotIn("alert", clean)
        self.assertNotIn("<iframe", clean.lower())
        self.assertNotIn("onclick", clean)
        self.assertNotIn("onload", clean)
        self.assertNotIn("javascript:", clean)
        self.assertIn("安全文本", clean)
        self.assertIn("<p>", clean)
        self.assertIn("链接文本", clean)
        self.assertIn("pic.png", clean)  # 安全的图片地址保留

    def test_sanitize_drops_non_image_data_url(self) -> None:
        """非图片的 data: 资源地址应被剥离，内联图片 data: 可保留。"""
        clean = data_ops.sanitize_html(
            '<img src="data:text/html,<script>x</script>" alt="bad">'
            '<img src="data:image/png;base64,AAAA" alt="good">'
        )
        self.assertNotIn("data:text/html", clean)
        self.assertIn("data:image/png", clean)


if __name__ == "__main__":
    unittest.main()
