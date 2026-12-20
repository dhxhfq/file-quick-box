"""
内置转换器条目：把 ``core.convert`` 里已测过的转换能力封装成 :class:`Converter`，
注册进全局 :data:`REGISTRY`。

新增格式时，优先在本文件（或新模块）追加一个条目并调用 ``REGISTRY.register``，
不要回到界面层写类型判断分支。
"""

from __future__ import annotations

from pathlib import Path
from typing import Optional

from core import convert, pdf_ops, data_ops
from core.errors import CancelCheck

from .base import Converter, ConvertResult, ProgressCallback
from .registry import REGISTRY


# --------------------------------------------------------------------------
# 结果包装辅助
# --------------------------------------------------------------------------


def _result_from_list(outputs: list[str], summary: str) -> ConvertResult:
    """多文件产物：定位到第一个产物所在目录。"""
    target = str(Path(outputs[0]).parent) if outputs else ""
    return ConvertResult(outputs, summary, target)


def _result_single(path: str, summary: str) -> ConvertResult:
    """单文件产物：直接记录文件本身，便于在资源管理器中选中。"""
    return ConvertResult([path], summary, path)


def _require_single(paths: list[str]) -> str:
    """单文件转换器的输入校验，返回唯一路径。"""
    if len(paths) != 1:
        raise convert.ConvertError("一次只能处理一个该类型文件，请分开选择。")
    return paths[0]


def _resolve_single_path(paths: list[str], output_dir: Optional[str],
                         suffix: str) -> Optional[str]:
    """
    指定输出目录时，按首个输入文件名拼出目标文件完整路径（并确保目录存在）；
    未指定输出目录时返回 ``None``，交由底层走“源文件同级自动命名”的默认逻辑。
    """
    if not output_dir:
        return None
    out_dir = Path(output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    stem = Path(paths[0]).stem
    return str(out_dir / f"{stem}{suffix}")


# --------------------------------------------------------------------------
# 各转换器执行函数（薄封装，真正逻辑在 core.convert）
# --------------------------------------------------------------------------


def _run_images_to(fmt: str):
    def runner(paths: list[str], output_dir: Optional[str],
               on_progress: Optional[ProgressCallback],
               should_cancel: Optional[CancelCheck] = None) -> ConvertResult:
        outs = convert.convert_images(paths, fmt, output_dir, on_progress, should_cancel)
        return _result_from_list(outs, f"✔ 已转换 {len(outs)} 张图片")

    return runner


def _run_images_to_pdf(paths: list[str], output_dir: Optional[str],
                       on_progress: Optional[ProgressCallback],
                       should_cancel: Optional[CancelCheck] = None) -> ConvertResult:
    out_pdf = _resolve_single_path(paths, output_dir, ".pdf")
    out = convert.images_to_pdf(paths, out_pdf, on_progress, should_cancel)
    return _result_single(out, "✔ 图片已合并为 PDF")


def _run_pdf_to_images(fmt: str):
    def runner(paths: list[str], output_dir: Optional[str],
               on_progress: Optional[ProgressCallback],
               should_cancel: Optional[CancelCheck] = None) -> ConvertResult:
        src = _require_single(paths)
        outs = convert.pdf_to_images(src, fmt, output_dir, on_progress, should_cancel)
        return _result_from_list(outs, f"✔ PDF 已转为 {len(outs)} 张图片")

    return runner


def _run_pdf_to_text(paths: list[str], output_dir: Optional[str],
                     on_progress: Optional[ProgressCallback],
                     should_cancel: Optional[CancelCheck] = None) -> ConvertResult:
    src = _require_single(paths)
    out = convert.pdf_to_text(src, output_dir, on_progress, should_cancel)
    return _result_single(out, "✔ PDF 文字已提取为文本")


def _run_merge_pdfs(paths: list[str], output_dir: Optional[str],
                    on_progress: Optional[ProgressCallback],
                    should_cancel: Optional[CancelCheck] = None) -> ConvertResult:
    out_pdf = _resolve_single_path(paths, output_dir, "_merged.pdf")
    out = pdf_ops.merge_pdfs(paths, out_pdf, on_progress, should_cancel)
    return _result_single(out, "✔ 多个 PDF 已合并为一个")


def _run_split_pdf(paths: list[str], output_dir: Optional[str],
                   on_progress: Optional[ProgressCallback],
                   should_cancel: Optional[CancelCheck] = None) -> ConvertResult:
    src = _require_single(paths)
    outs = pdf_ops.split_pdf(src, output_dir, on_progress, should_cancel)
    return _result_from_list(outs, f"✔ 已拆分为 {len(outs)} 个 PDF")


def _run_rotate_pdf(angle: int):
    def runner(paths: list[str], output_dir: Optional[str],
               on_progress: Optional[ProgressCallback],
               should_cancel: Optional[CancelCheck] = None) -> ConvertResult:
        src = _require_single(paths)
        out = pdf_ops.rotate_pdf(src, angle, output_dir, on_progress, should_cancel)
        return _result_single(out, f"✔ PDF 页面已旋转 {angle}°")

    return runner


def _run_pdf_to_markdown(paths: list[str], output_dir: Optional[str],
                         on_progress: Optional[ProgressCallback],
                         should_cancel: Optional[CancelCheck] = None) -> ConvertResult:
    src = _require_single(paths)
    out = pdf_ops.pdf_to_markdown(src, output_dir, on_progress)
    return _result_single(out, "✔ PDF 已导出为 Markdown")


def _run_pdf_to_json(paths: list[str], output_dir: Optional[str],
                     on_progress: Optional[ProgressCallback],
                     should_cancel: Optional[CancelCheck] = None) -> ConvertResult:
    src = _require_single(paths)
    out = pdf_ops.pdf_to_json(src, output_dir, on_progress)
    return _result_single(out, "✔ PDF 已导出为 JSON")


def _run_pdf_to_svg(paths: list[str], output_dir: Optional[str],
                    on_progress: Optional[ProgressCallback],
                    should_cancel: Optional[CancelCheck] = None) -> ConvertResult:
    src = _require_single(paths)
    outs = pdf_ops.pdf_to_svg(src, output_dir, on_progress, should_cancel)
    return _result_from_list(outs, f"✔ PDF 已导出为 {len(outs)} 个 SVG 矢量图")


def _run_table(target_ext: str):
    def runner(paths: list[str], output_dir: Optional[str],
               on_progress: Optional[ProgressCallback],
               should_cancel: Optional[CancelCheck] = None) -> ConvertResult:
        src = _require_single(paths)
        out = data_ops.convert_table(
            src, target_ext, output_dir, on_progress, should_cancel
        )
        return _result_single(out, "✔ 表格已转换")

    return runner


def _run_md_to_html(paths: list[str], output_dir: Optional[str],
                    on_progress: Optional[ProgressCallback],
                    should_cancel: Optional[CancelCheck] = None) -> ConvertResult:
    src = _require_single(paths)
    out = data_ops.markdown_to_html(src, output_dir, on_progress)
    return _result_single(out, "✔ Markdown 已转为 HTML")


def _run_docx_to_html(paths: list[str], output_dir: Optional[str],
                      on_progress: Optional[ProgressCallback],
                      should_cancel: Optional[CancelCheck] = None) -> ConvertResult:
    src = _require_single(paths)
    out = data_ops.docx_to_html(src, output_dir, on_progress)
    return _result_single(out, "✔ Word 已转为 HTML")


def _run_txt_to_html(paths: list[str], output_dir: Optional[str],
                     on_progress: Optional[ProgressCallback],
                     should_cancel: Optional[CancelCheck] = None) -> ConvertResult:
    src = _require_single(paths)
    out = data_ops.plain_text_to_html(src, output_dir, on_progress)
    return _result_single(out, "✔ 文本已转为 HTML 网页")


def _run_html_to_text(paths: list[str], output_dir: Optional[str],
                      on_progress: Optional[ProgressCallback],
                      should_cancel: Optional[CancelCheck] = None) -> ConvertResult:
    src = _require_single(paths)
    out = data_ops.html_to_text(src, output_dir, on_progress)
    return _result_single(out, "✔ HTML 已提取为纯文本")


def _run_text_to_docx(paths: list[str], output_dir: Optional[str],
                      on_progress: Optional[ProgressCallback],
                      should_cancel: Optional[CancelCheck] = None) -> ConvertResult:
    outs = convert.text_to_docx(paths, output_dir, on_progress, should_cancel)
    return _result_from_list(outs, f"✔ 已生成 {len(outs)} 个 Word 文档")


def _run_docx_to_text(fmt: str):
    def runner(paths: list[str], output_dir: Optional[str],
               on_progress: Optional[ProgressCallback],
               should_cancel: Optional[CancelCheck] = None) -> ConvertResult:
        outs = convert.docx_to_text(paths, fmt, output_dir, on_progress, should_cancel)
        return _result_from_list(outs, f"✔ 已导出 {len(outs)} 个文本文件")

    return runner


# --------------------------------------------------------------------------
# 注册
# --------------------------------------------------------------------------


def register_builtins() -> None:
    """把当前所有内置转换器注册到全局注册表。幂等，重复调用不重复登记。"""
    if any(c.key == "img:JPEG" for c in REGISTRY.all()):
        return

    # 图片类别
    REGISTRY.register(Converter(
        key="img:JPEG", label="转成 JPG 图片", category="image",
        match=convert.is_image, run=_run_images_to("JPEG"),
    ))
    REGISTRY.register(Converter(
        key="img:PNG", label="转成 PNG 图片", category="image",
        match=convert.is_image, run=_run_images_to("PNG"),
    ))
    REGISTRY.register(Converter(
        key="img:WEBP", label="转成 WebP 图片", category="image",
        match=convert.is_image, run=_run_images_to("WEBP"),
    ))
    REGISTRY.register(Converter(
        key="img:BMP", label="转成 BMP 图片", category="image",
        match=convert.is_image, run=_run_images_to("BMP"),
    ))
    REGISTRY.register(Converter(
        key="img:TIFF", label="转成 TIFF 图片", category="image",
        match=convert.is_image, run=_run_images_to("TIFF"),
    ))
    REGISTRY.register(Converter(
        key="img:GIF", label="转成 GIF 图片", category="image",
        match=convert.is_image, run=_run_images_to("GIF"),
    ))
    REGISTRY.register(Converter(
        key="img:ICO", label="转成 ICO 图标", category="image",
        match=convert.is_image, run=_run_images_to("ICO"),
    ))
    REGISTRY.register(Converter(
        key="img:AVIF", label="转成 AVIF 图片", category="image",
        match=convert.is_image, run=_run_images_to("AVIF"),
    ))
    REGISTRY.register(Converter(
        key="img:TGA", label="转成 TGA 图片", category="image",
        match=convert.is_image, run=_run_images_to("TGA"),
    ))
    REGISTRY.register(Converter(
        key="img:PCX", label="转成 PCX 图片", category="image",
        match=convert.is_image, run=_run_images_to("PCX"),
    ))
    REGISTRY.register(Converter(
        key="img:PPM", label="转成 PPM 图片", category="image",
        match=convert.is_image, run=_run_images_to("PPM"),
    ))
    REGISTRY.register(Converter(
        key="img:QOI", label="转成 QOI 图片", category="image",
        match=convert.is_image, run=_run_images_to("QOI"),
    ))
    REGISTRY.register(Converter(
        key="img:PDF", label="合并为 PDF", category="image",
        match=convert.is_image, run=_run_images_to_pdf,
    ))

    # PDF 类别（均为单文件）
    REGISTRY.register(Converter(
        key="pdf:PNG", label="PDF 转 PNG 图片", category="pdf",
        match=convert.is_pdf, run=_run_pdf_to_images("PNG"), single=True,
    ))
    REGISTRY.register(Converter(
        key="pdf:JPEG", label="PDF 转 JPG 图片", category="pdf",
        match=convert.is_pdf, run=_run_pdf_to_images("JPEG"), single=True,
    ))
    REGISTRY.register(Converter(
        key="pdf:TXT", label="PDF 提取文字为文本", category="pdf",
        match=convert.is_pdf, run=_run_pdf_to_text, single=True,
    ))
    REGISTRY.register(Converter(
        key="pdf:MERGE", label="合并多个 PDF 为一个", category="pdf",
        match=convert.is_pdf, run=_run_merge_pdfs,
    ))
    REGISTRY.register(Converter(
        key="pdf:SPLIT", label="拆分 PDF 为单页文件", category="pdf",
        match=convert.is_pdf, run=_run_split_pdf, single=True,
    ))
    REGISTRY.register(Converter(
        key="pdf:ROT90", label="PDF 页面旋转 90°", category="pdf",
        match=convert.is_pdf, run=_run_rotate_pdf(90), single=True,
    ))
    REGISTRY.register(Converter(
        key="pdf:ROT180", label="PDF 页面旋转 180°", category="pdf",
        match=convert.is_pdf, run=_run_rotate_pdf(180), single=True,
    ))
    REGISTRY.register(Converter(
        key="pdf:ROT270", label="PDF 页面旋转 270°", category="pdf",
        match=convert.is_pdf, run=_run_rotate_pdf(270), single=True,
    ))
    REGISTRY.register(Converter(
        key="pdf:MD", label="PDF 提取为 Markdown", category="pdf",
        match=convert.is_pdf, run=_run_pdf_to_markdown, single=True,
    ))
    REGISTRY.register(Converter(
        key="pdf:JSON", label="PDF 导出为 JSON", category="pdf",
        match=convert.is_pdf, run=_run_pdf_to_json, single=True,
    ))
    REGISTRY.register(Converter(
        key="pdf:SVG", label="PDF 导出为 SVG 矢量图", category="pdf",
        match=convert.is_pdf, run=_run_pdf_to_svg, single=True,
    ))

    # 纯文本类别
    REGISTRY.register(Converter(
        key="txt:DOCX", label="文本转成 Word 文档", category="text",
        match=convert.is_txt, run=_run_text_to_docx,
    ))
    REGISTRY.register(Converter(
        key="txt:HTML", label="文本转成 HTML 网页", category="text",
        match=convert.is_txt, run=_run_txt_to_html, single=True,
    ))

    # HTML 网页类别
    REGISTRY.register(Converter(
        key="html:TXT", label="HTML 提取为纯文本", category="html",
        match=data_ops.is_html, run=_run_html_to_text, single=True,
    ))

    # Markdown 类别
    REGISTRY.register(Converter(
        key="md:DOCX", label="Markdown 转成 Word 文档", category="markup",
        match=convert.is_markdown, run=_run_text_to_docx,
    ))
    REGISTRY.register(Converter(
        key="md:HTML", label="Markdown 转成 HTML 网页", category="markup",
        match=convert.is_markdown, run=_run_md_to_html,
    ))

    # 表格数据类别（CSV / XLSX / JSON 互转）
    REGISTRY.register(Converter(
        key="csv:xlsx", label="CSV 转成 Excel 表格", category="data",
        match=data_ops.is_csv, run=_run_table(".xlsx"), single=True,
    ))
    REGISTRY.register(Converter(
        key="csv:json", label="CSV 转成 JSON", category="data",
        match=data_ops.is_csv, run=_run_table(".json"), single=True,
    ))
    REGISTRY.register(Converter(
        key="csv:tsv", label="CSV 转成 TSV 制表符分隔", category="data",
        match=data_ops.is_csv, run=_run_table(".tsv"), single=True,
    ))
    REGISTRY.register(Converter(
        key="tsv:csv", label="TSV 转成 CSV", category="data",
        match=data_ops.is_tsv, run=_run_table(".csv"), single=True,
    ))
    REGISTRY.register(Converter(
        key="tsv:xlsx", label="TSV 转成 Excel 表格", category="data",
        match=data_ops.is_tsv, run=_run_table(".xlsx"), single=True,
    ))
    REGISTRY.register(Converter(
        key="tsv:json", label="TSV 转成 JSON", category="data",
        match=data_ops.is_tsv, run=_run_table(".json"), single=True,
    ))
    REGISTRY.register(Converter(
        key="xlsx:csv", label="Excel 转成 CSV", category="data",
        match=data_ops.is_xlsx, run=_run_table(".csv"), single=True,
    ))
    REGISTRY.register(Converter(
        key="xlsx:json", label="Excel 转成 JSON", category="data",
        match=data_ops.is_xlsx, run=_run_table(".json"), single=True,
    ))
    REGISTRY.register(Converter(
        key="xlsx:tsv", label="Excel 转成 TSV", category="data",
        match=data_ops.is_xlsx, run=_run_table(".tsv"), single=True,
    ))
    REGISTRY.register(Converter(
        key="json:csv", label="JSON 转成 CSV", category="data",
        match=data_ops.is_json, run=_run_table(".csv"), single=True,
    ))
    REGISTRY.register(Converter(
        key="json:xlsx", label="JSON 转成 Excel 表格", category="data",
        match=data_ops.is_json, run=_run_table(".xlsx"), single=True,
    ))
    REGISTRY.register(Converter(
        key="json:tsv", label="JSON 转成 TSV", category="data",
        match=data_ops.is_json, run=_run_table(".tsv"), single=True,
    ))
    REGISTRY.register(Converter(
        key="csv:xml", label="CSV 转成 XML 表格", category="data",
        match=data_ops.is_csv, run=_run_table(".xml"), single=True,
    ))
    REGISTRY.register(Converter(
        key="tsv:xml", label="TSV 转成 XML 表格", category="data",
        match=data_ops.is_tsv, run=_run_table(".xml"), single=True,
    ))
    REGISTRY.register(Converter(
        key="xlsx:xml", label="Excel 转成 XML 表格", category="data",
        match=data_ops.is_xlsx, run=_run_table(".xml"), single=True,
    ))
    REGISTRY.register(Converter(
        key="json:xml", label="JSON 转成 XML 表格", category="data",
        match=data_ops.is_json, run=_run_table(".xml"), single=True,
    ))
    REGISTRY.register(Converter(
        key="xml:csv", label="XML 表格转成 CSV", category="data",
        match=data_ops.is_xml, run=_run_table(".csv"), single=True,
    ))
    REGISTRY.register(Converter(
        key="xml:tsv", label="XML 表格转成 TSV", category="data",
        match=data_ops.is_xml, run=_run_table(".tsv"), single=True,
    ))
    REGISTRY.register(Converter(
        key="xml:xlsx", label="XML 表格转成 Excel", category="data",
        match=data_ops.is_xml, run=_run_table(".xlsx"), single=True,
    ))
    REGISTRY.register(Converter(
        key="xml:json", label="XML 表格转成 JSON", category="data",
        match=data_ops.is_xml, run=_run_table(".json"), single=True,
    ))

    # Word 类别
    REGISTRY.register(Converter(
        key="docx:TXT", label="Word 转成文本 TXT", category="docx",
        match=convert.is_docx, run=_run_docx_to_text("TXT"),
    ))
    REGISTRY.register(Converter(
        key="docx:MD", label="Word 转成 Markdown", category="docx",
        match=convert.is_docx, run=_run_docx_to_text("MD"),
    ))
    REGISTRY.register(Converter(
        key="docx:HTML", label="Word 转成 HTML 网页", category="docx",
        match=convert.is_docx, run=_run_docx_to_html, single=True,
    ))
    _populate_metadata()


def _populate_metadata() -> None:
    """为内置条目补齐统一元数据，避免界面自行推断格式和依赖。"""
    for converter in REGISTRY.all():
        converter.dependency = {
            "image": "Pillow",
            "pdf": "PyMuPDF / pypdf",
            "data": "openpyxl / Python 标准库",
            "docx": "python-docx / mammoth",
            "markup": "python-docx / markdown",
            "text": "python-docx / Python 标准库",
            "html": "Python 标准库",
        }.get(converter.category, converter.dependency)
        if converter.category == "image":
            converter.input_extensions = tuple(sorted(convert.SUPPORTED_IMAGE_INPUT))
            if converter.key.startswith("img:") and converter.key != "img:PDF":
                fmt = converter.key.split(":", 1)[1]
                converter.output_extensions = (
                    convert._FORMAT_TO_EXT.get(fmt, ""),
                )
            elif converter.key == "img:PDF":
                converter.output_extensions = (".pdf",)
        elif converter.category == "data":
            converter.input_extensions = tuple(sorted(data_ops.TABLE_INPUT_EXTS))
            target = converter.key.split(":", 1)[1]
            converter.output_extensions = (f".{target}",)
        elif converter.category == "pdf":
            converter.input_extensions = (".pdf",)
        elif converter.category == "docx":
            converter.input_extensions = (".docx",)
