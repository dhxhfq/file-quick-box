"""
PDF 页面级操作与结构化导出（纯离线、可打包进 exe）。

- 合并 / 拆分 / 旋转：基于 :mod:`pypdf`，不重排文字、不重新渲染，保真度高；
- PDF → Markdown / JSON：基于 PyMuPDF 自带的结构导出，保留标题、表格等结构。

与 :mod:`core.convert` 保持同一套约定：只收路径字符串、返回结果或抛
:class:`ConvertError`，进度回调签名 ``(已处理, 总数, 当前项名称)``。
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Optional

# 说明：pymupdf / pypdf 属于 PDF 处理期才用到的重依赖，不在模块顶部导入，
# 改为进入对应处理函数时由 _import_pymupdf() / _import_pypdf() 惰性加载，缩短启动耗时。

from .convert import ConvertError, ProgressCallback, _unique_path
from .errors import CancelCheck, check_cancel

# 允许的旋转角度（度，顺时针）
_ROTATION_ANGLES = {90, 180, 270, -90, -180, -270}


def _import_pymupdf():
    """延迟导入 PyMuPDF，缺失时抛可直接展示的业务错误。"""
    try:
        import pymupdf  # type: ignore
    except ModuleNotFoundError as exc:
        raise ConvertError("缺少 PDF 处理依赖（PyMuPDF），请重新安装运行环境。") from exc
    return pymupdf


def _import_pypdf():
    """延迟导入 pypdf，返回 ``(PdfReader, PdfWriter)``。"""
    try:
        from pypdf import PdfReader, PdfWriter  # type: ignore
    except ModuleNotFoundError as exc:
        raise ConvertError("缺少 PDF 处理依赖（pypdf），请重新安装运行环境。") from exc
    return PdfReader, PdfWriter


def _check_pdf_files(inputs: list[str]) -> list[Path]:
    """校验输入为存在的 PDF 文件路径，返回 Path 列表。"""
    if not inputs:
        raise ConvertError("没有可处理的 PDF。")
    result: list[Path] = []
    for raw in inputs:
        p = Path(raw)
        if not p.exists():
            raise ConvertError(f"文件不存在或已被删除：{p.name}")
        if not p.is_file():
            raise ConvertError(f"不是文件，无法作为 PDF 处理：{p.name}")
        if p.suffix.lower() != ".pdf":
            raise ConvertError(f"不支持的格式（应为 PDF）：{p.name}")
        result.append(p)
    return result


def _single_pdf(pdf_path: str) -> Path:
    """单文件 PDF 输入校验。"""
    p = Path(pdf_path)
    if not p.is_file():
        raise ConvertError(f"PDF 不存在或已被删除：{p.name}")
    return p


def merge_pdfs(
    inputs: list[str],
    output_pdf: Optional[str] = None,
    on_progress: Optional[ProgressCallback] = None,
    should_cancel: Optional[CancelCheck] = None,
) -> str:
    """
    把多个 PDF 按选择顺序合并为一个 PDF。

    Args:
        inputs: 待合并 PDF 路径列表。
        output_pdf: 目标 PDF 路径；为空时取第一个 PDF 同级，命名 ``<原名>_merged.pdf``。
        on_progress: 进度回调，可选。

    Returns:
        生成的合并 PDF 绝对路径。
    """
    paths = _check_pdf_files(inputs)
    PdfReader, PdfWriter = _import_pypdf()
    writer = PdfWriter()
    total = len(paths)

    for index, p in enumerate(paths, start=1):
        check_cancel(should_cancel)
        try:
            reader = PdfReader(str(p))
            for page in reader.pages:
                writer.add_page(page)
        except Exception as exc:  # pypdf 损坏时抛各类底层异常，统一兜底
            raise ConvertError(f"PDF 无法读取或已损坏：{p.name}") from exc
        if on_progress:
            on_progress(index, total, p.name)

    first = paths[0]
    if output_pdf:
        out = Path(output_pdf)
    else:
        out = first.parent / f"{first.stem}_merged.pdf"
    out = _unique_path(out)

    try:
        with open(out, "wb") as f:
            writer.write(f)
    except OSError as exc:
        raise ConvertError(f"合并 PDF 写入失败：{exc}") from exc

    return str(out.resolve())


def split_pdf(
    pdf_path: str,
    output_dir: Optional[str] = None,
    on_progress: Optional[ProgressCallback] = None,
    should_cancel: Optional[CancelCheck] = None,
) -> list[str]:
    """
    把单个 PDF 逐页拆成多个独立 PDF。

    Args:
        pdf_path: 源 PDF 路径。
        output_dir: 输出目录；为空时在 PDF 同级建 ``<PDF名>_split`` 文件夹。
        on_progress: 进度回调，可选。

    Returns:
        拆分出的 PDF 绝对路径列表。
    """
    src = _single_pdf(pdf_path)
    PdfReader, PdfWriter = _import_pypdf()
    try:
        reader = PdfReader(str(src))
    except Exception as exc:
        raise ConvertError("文件不是有效的 PDF，可能已损坏。") from exc

    if len(reader.pages) == 0:
        raise ConvertError("该 PDF 没有可拆分的页面。")

    out_dir = Path(output_dir) if output_dir else src.parent / f"{src.stem}_split"
    out_dir.mkdir(parents=True, exist_ok=True)

    outputs: list[str] = []
    total = len(reader.pages)
    for index, page in enumerate(reader.pages, start=1):
        check_cancel(should_cancel)
        writer = PdfWriter()
        writer.add_page(page)
        out = _unique_path(out_dir / f"{src.stem}-page-{index}.pdf")
        try:
            with open(out, "wb") as f:
                writer.write(f)
        except OSError as exc:
            raise ConvertError(f"拆分 PDF 写入失败：{exc}") from exc
        outputs.append(str(out.resolve()))
        if on_progress:
            on_progress(index, total, f"第 {index} 页")

    return outputs


def rotate_pdf(
    pdf_path: str,
    angle: int = 90,
    output_dir: Optional[str] = None,
    on_progress: Optional[ProgressCallback] = None,
    should_cancel: Optional[CancelCheck] = None,
) -> str:
    """
    把整份 PDF 的所有页面统一旋转指定角度。

    Args:
        pdf_path: 源 PDF 路径。
        angle: 旋转角度，仅支持 90 / 180 / 270（含负值等价方向）。
        output_dir: 输出目录；为空时在 PDF 同级建 ``<PDF名>_rotated`` 文件夹。
        on_progress: 进度回调，可选。

    Returns:
        旋转后 PDF 的绝对路径。
    """
    if angle not in _ROTATION_ANGLES:
        raise ConvertError("旋转角度仅支持 90 / 180 / 270 度。")
    src = _single_pdf(pdf_path)
    PdfReader, PdfWriter = _import_pypdf()
    try:
        reader = PdfReader(str(src))
    except Exception as exc:
        raise ConvertError("文件不是有效的 PDF，可能已损坏。") from exc

    writer = PdfWriter()
    total = len(reader.pages)
    for index, page in enumerate(reader.pages, start=1):
        check_cancel(should_cancel)
        page.rotate(angle)
        writer.add_page(page)
        if on_progress:
            on_progress(index, total, f"第 {index} 页")

    out_dir = Path(output_dir) if output_dir else src.parent / f"{src.stem}_rotated"
    out_dir.mkdir(parents=True, exist_ok=True)
    out = _unique_path(out_dir / f"{src.stem}_rot{angle}.pdf")

    try:
        with open(out, "wb") as f:
            writer.write(f)
    except OSError as exc:
        raise ConvertError(f"旋转 PDF 写入失败：{exc}") from exc

    return str(out.resolve())


def _open_pdf(src: Path) -> pymupdf.Document:
    pymupdf = _import_pymupdf()
    try:
        return pymupdf.open(src)
    except (pymupdf.FileDataError, OSError, ValueError) as exc:
        raise ConvertError("文件不是有效的 PDF，可能已损坏。") from exc


def pdf_to_markdown(
    pdf_path: str,
    output_dir: Optional[str] = None,
    on_progress: Optional[ProgressCallback] = None,
) -> str:
    """
    提取 PDF 文字层并按 Markdown 结构导出（保留标题、表格等）。

    Raises:
        ConvertError: PDF 无效或扫描件无文字层时抛出。
    """
    src = _single_pdf(pdf_path)
    doc = _open_pdf(src)
    try:
        total = doc.page_count
        if on_progress:
            on_progress(1, total or 1, "提取正文")
        markdown = doc.to_markdown()
    finally:
        doc.close()

    if not markdown.strip():
        raise ConvertError("未从 PDF 提取到文字，可能是扫描版图片，需要 OCR 才能转成可编辑文本。")

    out_dir = Path(output_dir) if output_dir else src.parent / f"{src.stem}_md"
    out_dir.mkdir(parents=True, exist_ok=True)
    out = _unique_path(out_dir / f"{src.stem}.md")
    try:
        out.write_text(markdown, encoding="utf-8")
    except OSError as exc:
        raise ConvertError(f"写入 Markdown 失败：{exc}") from exc

    return str(out.resolve())


def pdf_to_json(
    pdf_path: str,
    output_dir: Optional[str] = None,
    on_progress: Optional[ProgressCallback] = None,
) -> str:
    """
    把 PDF 逐页内容导出为结构化 JSON（页面、文字块等）。

    Raises:
        ConvertError: PDF 无效时抛出。
    """
    src = _single_pdf(pdf_path)
    doc = _open_pdf(src)
    try:
        total = doc.page_count
        if on_progress:
            on_progress(1, total or 1, "导出结构")
        payload = doc.to_json()
    finally:
        doc.close()

    out_dir = Path(output_dir) if output_dir else src.parent / f"{src.stem}_json"
    out_dir.mkdir(parents=True, exist_ok=True)
    out = _unique_path(out_dir / f"{src.stem}.json")
    try:
        # to_json 返回 JSON 字符串，这里再规整一次缩进后写出，便于阅读
        out.write_text(json.dumps(json.loads(payload), ensure_ascii=False, indent=2), encoding="utf-8")
    except (OSError, ValueError) as exc:
        raise ConvertError(f"写入 JSON 失败：{exc}") from exc

    return str(out.resolve())


def pdf_to_svg(
    pdf_path: str,
    output_dir: Optional[str] = None,
    on_progress: Optional[ProgressCallback] = None,
    should_cancel: Optional[CancelCheck] = None,
) -> list[str]:
    """
    把 PDF 逐页导出为 SVG 矢量图，每页一个 ``.svg`` 文件。

    Raises:
        ConvertError: PDF 无效、无页面或写入失败时抛出。
    """
    src = _single_pdf(pdf_path)
    doc = _open_pdf(src)
    total = doc.page_count
    out_dir = Path(output_dir) if output_dir else src.parent / f"{src.stem}_svg"
    out_dir.mkdir(parents=True, exist_ok=True)

    outputs: list[str] = []
    try:
        for index, page in enumerate(doc, start=1):
            check_cancel(should_cancel)
            svg = page.get_svg_image()
            out = _unique_path(out_dir / f"page-{index}.svg")
            try:
                out.write_text(svg, encoding="utf-8")
            except OSError as exc:
                raise ConvertError(f"写入 SVG 失败：{exc}") from exc
            outputs.append(str(out.resolve()))
            if on_progress:
                on_progress(index, total, src.name)
    finally:
        doc.close()

    if not outputs:
        raise ConvertError("PDF 没有可导出的页面。")
    return outputs
