"""
转换器注册表的自动化测试（unittest）。

重点验证：
- 内置转换器已正确注册、按类别归类；
- 混选多类别、未知类型、空输入分别返回正确状态；
- ``available`` 为 False 的条目不出现在选项里；
- 通过注册表调度执行，返回统一的 :class:`ConvertResult`。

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
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core.converters import REGISTRY, Converter, ConvertResult, Registry  # noqa: E402
from core.errors import TaskCanceledError  # noqa: E402


def _make_image(path: Path) -> None:
    Image.new("RGB", (80, 60), (120, 160, 200)).save(path)


def _make_docx(path: Path, lines: list[str]) -> None:
    from docx import Document

    doc = Document()
    for line in lines:
        doc.add_paragraph(line)
    doc.save(path)


class TestBuiltinRegistry(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp())
        self.img = self.tmp / "one.png"
        _make_image(self.img)
        self.txt = self.tmp / "note.txt"
        self.txt.write_text("hello", encoding="utf-8")
        self.md = self.tmp / "readme.md"
        self.md.write_text("# 标题\n正文", encoding="utf-8")
        self.csv = self.tmp / "data.csv"
        self.csv.write_text("name,age\nAda,30\n", encoding="utf-8")
        self.xml = self.tmp / "data.xml"
        self.xml.write_text(
            '<table><row><cell name="name">Ada</cell><cell name="age">30</cell></row></table>',
            encoding="utf-8",
        )
        self.docx = self.tmp / "doc.docx"
        _make_docx(self.docx, ["段落"])
        self.pdf = self.tmp / "text.pdf"
        doc = pymupdf.open()
        page = doc.new_page()
        page.insert_text((72, 72), "Hello", fontsize=12)
        doc.save(self.pdf)
        doc.close()
        self.pdf2 = self.tmp / "text2.pdf"
        doc2 = pymupdf.open()
        page2 = doc2.new_page()
        page2.insert_text((72, 72), "World", fontsize=12)
        doc2.save(self.pdf2)
        doc2.close()

    def tearDown(self) -> None:
        """每个用例后清理临时目录，避免在系统 Temp 残留垃圾。"""
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_builtins_registered(self) -> None:
        """内置条目应全部注册，且 key 唯一。"""
        keys = [c.key for c in REGISTRY.all()]
        self.assertEqual(len(keys), 52)
        self.assertEqual(len(keys), len(set(keys)))
        for expected in ("img:PNG", "img:PDF", "img:AVIF", "img:ICO",
                          "img:TGA", "img:PCX", "img:PPM", "img:QOI",
                          "pdf:PNG", "pdf:TXT", "pdf:MERGE", "pdf:MD", "pdf:SVG",
                          "txt:DOCX", "txt:HTML", "html:TXT", "md:HTML",
                          "csv:xlsx", "csv:tsv", "tsv:json", "xlsx:tsv", "json:tsv",
                          "csv:xml", "tsv:xml", "xlsx:xml", "json:xml",
                          "xml:csv", "xml:tsv", "xml:xlsx", "xml:json",
                          "docx:TXT", "docx:MD", "docx:HTML"):
            self.assertIn(expected, keys)

    def test_image_options(self) -> None:
        convs, status = REGISTRY.options_for([str(self.img)])
        self.assertEqual(status, "ok")
        self.assertTrue(any(c.category == "image" for c in convs))

    def test_new_image_extension_has_registered_targets(self) -> None:
        tga = self.tmp / "input.tga"
        _make_image(tga)

        convs, status = REGISTRY.options_for([str(tga)])

        self.assertEqual(status, "ok")
        keys = {converter.key for converter in convs}
        self.assertTrue({"img:TGA", "img:PCX", "img:PPM", "img:QOI"}.issubset(keys))

    def test_pdf_options(self) -> None:
        convs, status = REGISTRY.options_for([str(self.pdf)])
        self.assertEqual(status, "ok")
        self.assertTrue(all(c.category == "pdf" for c in convs))

    def test_text_and_docx_options(self) -> None:
        convs, status = REGISTRY.options_for([str(self.txt)])
        self.assertEqual(status, "ok")
        self.assertEqual(convs[0].category, "text")

        convs, status = REGISTRY.options_for([str(self.md)])
        self.assertEqual(status, "ok")
        self.assertEqual(convs[0].category, "markup")

        convs, status = REGISTRY.options_for([str(self.csv)])
        self.assertEqual(status, "ok")
        self.assertEqual(convs[0].category, "data")

        convs, status = REGISTRY.options_for([str(self.xml)])
        self.assertEqual(status, "ok")
        self.assertTrue({"xml:csv", "xml:tsv", "xml:xlsx", "xml:json"}.issubset(
            {converter.key for converter in convs}
        ))

        convs, status = REGISTRY.options_for([str(self.docx)])
        self.assertEqual(status, "ok")
        self.assertTrue(any(c.category == "docx" for c in convs))

    def test_mixed_types_rejected(self) -> None:
        convs, status = REGISTRY.options_for([str(self.img), str(self.pdf)])
        self.assertEqual(status, "mixed")
        self.assertEqual(convs, [])

    def test_unknown_type_rejected(self) -> None:
        exe = self.tmp / "tool.exe"
        exe.write_bytes(b"MZ")
        convs, status = REGISTRY.options_for([str(exe)])
        self.assertEqual(status, "unsupported")
        self.assertEqual(convs, [])

    def test_empty_input(self) -> None:
        convs, status = REGISTRY.options_for([])
        self.assertEqual(status, "empty")
        self.assertEqual(convs, [])

    def test_get_by_key(self) -> None:
        self.assertIsNotNone(REGISTRY.get("img:PNG"))
        self.assertIsNone(REGISTRY.get("nope:NOPE"))

    def test_run_via_registry_returns_result(self) -> None:
        """通过注册表取条目执行图片转换，应返回统一的 ConvertResult。"""
        converter = REGISTRY.get("img:PNG")
        result = converter.run([str(self.img)], None, None)
        self.assertIsInstance(result, ConvertResult)
        self.assertTrue(result.outputs)
        self.assertTrue(Path(result.open_target).exists())
        self.assertTrue(result.summary)

    def test_single_file_result_targets_the_file(self) -> None:
        """单文件产物的定位目标应是文件本身（便于在资源管理器中选中）。"""
        converter = REGISTRY.get("pdf:TXT")
        result = converter.run([str(self.pdf)], None, None)
        self.assertTrue(Path(result.open_target).is_file())

    def test_xml_converter_runs_via_registry(self) -> None:
        converter = REGISTRY.get("xml:json")
        result = converter.run([str(self.xml)], None, None)
        data = json.loads(Path(result.open_target).read_text(encoding="utf-8"))
        self.assertEqual(data, [{"name": "Ada", "age": "30"}])

    def test_table_converter_forwards_cancel_callback(self) -> None:
        converter = REGISTRY.get("csv:xml")
        with self.assertRaises(TaskCanceledError):
            converter.run([str(self.csv)], None, None, lambda: True)

    def test_resolve_single_path(self) -> None:
        """未指定目录时返回 None 走默认；指定目录时拼出文件路径并自动建目录。"""
        from core.converters.builtin import _resolve_single_path

        self.assertIsNone(_resolve_single_path([str(self.img)], None, ".pdf"))
        out = _resolve_single_path([str(self.img)], str(self.tmp / "out"), ".pdf")
        out_path = Path(out)
        self.assertTrue(out_path.parent.is_dir())
        self.assertEqual(out_path.name, "one.pdf")

    def test_images_to_pdf_uses_output_dir(self) -> None:
        """图片合并 PDF 时，指定输出目录后产物应落在该目录。"""
        out_dir = self.tmp / "pdf_out"
        converter = REGISTRY.get("img:PDF")
        result = converter.run([str(self.img)], str(out_dir), None)
        out = Path(result.open_target)
        self.assertTrue(out.is_file())
        self.assertEqual(out.parent.resolve(), out_dir.resolve())
        self.assertEqual(out.name, "one.pdf")

    def test_merge_pdfs_uses_output_dir(self) -> None:
        """合并 PDF 时，指定输出目录后产物应落在该目录。"""
        out_dir = self.tmp / "merge_out"
        converter = REGISTRY.get("pdf:MERGE")
        result = converter.run([str(self.pdf), str(self.pdf2)], str(out_dir), None)
        out = Path(result.open_target)
        self.assertTrue(out.is_file())
        self.assertEqual(out.parent.resolve(), out_dir.resolve())
        self.assertEqual(out.name, "text_merged.pdf")

    def test_directory_conversion_uses_output_dir(self) -> None:
        """目录型转换器在指定输出目录后，产物应落在该目录。"""
        out_dir = self.tmp / "img_out"
        converter = REGISTRY.get("img:JPEG")
        result = converter.run([str(self.img)], str(out_dir), None)
        self.assertEqual(Path(result.outputs[0]).parent.resolve(), out_dir.resolve())


class TestRegistryFiltering(unittest.TestCase):
    """用独立 Registry 验证 available 过滤与自定义条目。"""

    def test_unavailable_converter_hidden(self) -> None:
        reg = Registry()
        reg.register(Converter(
            key="a:ok", label="可用", category="x",
            match=lambda p: True, run=lambda paths, d, cb: ConvertResult([], "ok", ""),
            available=lambda: True,
        ))
        reg.register(Converter(
            key="a:off", label="不可用", category="x",
            match=lambda p: True, run=lambda paths, d, cb: ConvertResult([], "off", ""),
            available=lambda: False,
        ))
        convs, status = reg.options_for(["some.file"])
        self.assertEqual(status, "ok")
        keys = [c.key for c in convs]
        self.assertIn("a:ok", keys)
        self.assertNotIn("a:off", keys)


if __name__ == "__main__":
    unittest.main()
