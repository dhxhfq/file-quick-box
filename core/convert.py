"""
文件转换核心模块（v1.1 第一档：纯离线、可打包进 exe）。

设计原则与 :mod:`core.archive` 保持一致：
- 只接收路径字符串、返回结果或抛出异常，与 UI 完全解耦；
- 所有可预期的业务错误抛出 :class:`ConvertError`，message 为可直接展示的中文提示；
- 进度通过统一回调 ``(已处理, 总数, 当前项名称)`` 上报，界面层负责刷新控件。

当前支持（均为同模态转换，不依赖外部二进制）：
- 图片格式互转：JPG / PNG / WebP / BMP；
- 多张图片合并为一个 PDF；
- PDF 逐页渲染为图片（PNG / JPG）；
- 文本（txt / md）与 Word（docx）互转；
- PDF 提取文字存为纯文本（txt）。

说明：
- 文本 ↔ Word 为纯段落级转换，不还原复杂排版、表格与样式；
- Word → PDF、Word → 图片 需要本机安装 Office / LibreOffice，不在纯离线范围内；
- 扫描版 PDF 不含文字层，PDF → 文本提取为空，需 OCR（后续档位）。
"""

from __future__ import annotations

from pathlib import Path
from typing import Callable, Optional

from .errors import CancelCheck, check_cancel

# 说明：pymupdf / Pillow 属于转换期才用到的重依赖，这里不在模块顶部导入，
# 改为在首次进入对应转换函数时由 _import_pymupdf() / _import_pil() 惰性加载，
# 以缩短程序启动时的模块加载时间。

# 进度回调签名：(已处理数量, 总数量, 当前处理项名称)
ProgressCallback = Callable[[int, int, str], None]

# 可作为输入的图片扩展名（小写，含点）
SUPPORTED_IMAGE_INPUT = {
    ".jpg", ".jpeg", ".png", ".webp", ".bmp", ".gif", ".tif", ".tiff",
    ".avif", ".ico", ".tga", ".pcx", ".ppm", ".qoi",
}

# 图片可输出的目标格式（Pillow 格式名）
IMAGE_OUTPUT_FORMATS = {
    "JPEG", "PNG", "WEBP", "BMP", "TIFF", "GIF", "ICO", "AVIF",
    "TGA", "PCX", "PPM", "QOI",
}

# Pillow 格式名 -> 输出扩展名
_FORMAT_TO_EXT = {
    "JPEG": ".jpg", "PNG": ".png", "WEBP": ".webp", "BMP": ".bmp",
    "TIFF": ".tiff", "GIF": ".gif", "ICO": ".ico", "AVIF": ".avif",
    "TGA": ".tga", "PCX": ".pcx", "PPM": ".ppm", "QOI": ".qoi",
}

# 扩展名 -> Pillow 格式名（用于校验输入能否被 Pillow 解码）
_EXT_TO_FORMAT = {
    ".jpg": "JPEG",
    ".jpeg": "JPEG",
    ".png": "PNG",
    ".webp": "WEBP",
    ".bmp": "BMP",
    ".gif": "GIF",
    ".tif": "TIFF",
    ".tiff": "TIFF",
    ".avif": "AVIF",
    ".ico": "ICO",
    ".tga": "TGA",
    ".pcx": "PCX",
    ".ppm": "PPM",
    ".qoi": "QOI",
}

# 可作为输入的纯文本 / Markdown 扩展名（小写，含点）
SUPPORTED_TEXT_INPUT = {".txt", ".md", ".markdown"}
SUPPORTED_PLAIN_TEXT = {".txt"}
SUPPORTED_MARKDOWN = {".md", ".markdown"}

# Word 文档扩展名
DOCX_SUFFIX = ".docx"


class ConvertError(Exception):
    """转换过程中可预期的业务错误，message 为可直接展示给用户的中文提示。"""


def _import_pymupdf():
    """延迟导入 PyMuPDF，缺失时抛可直接展示的业务错误。"""
    try:
        import pymupdf  # type: ignore
    except ModuleNotFoundError as exc:
        raise ConvertError("缺少 PDF 处理依赖（PyMuPDF），请重新安装运行环境。") from exc
    return pymupdf


def _import_pil():
    """延迟导入 Pillow，缺失时抛可直接展示的业务错误。"""
    try:
        from PIL import Image  # type: ignore
    except ModuleNotFoundError as exc:
        raise ConvertError("缺少图像处理依赖（Pillow），请重新安装运行环境。") from exc
    return Image


def _unique_path(target: Path) -> Path:
    """若目标路径已存在，自动追加 ``(1)``、``(2)`` … 后缀，避免覆盖已有文件。"""
    if not target.exists():
        return target
    stem, suffix, parent = target.stem, target.suffix, target.parent
    counter = 1
    while True:
        candidate = parent / f"{stem} ({counter}){suffix}"
        if not candidate.exists():
            return candidate
        counter += 1


def is_image(path: str) -> bool:
    """仅按扩展名判断是否为受支持的图片（真正能否解码在转换时校验）。"""
    return Path(path).suffix.lower() in SUPPORTED_IMAGE_INPUT


def is_pdf(path: str) -> bool:
    """判断路径是否为一个可打开的 PDF（不只看扩展名）。"""
    p = Path(path)
    if not p.is_file() or p.suffix.lower() != ".pdf":
        return False
    pymupdf = _import_pymupdf()
    try:
        doc = pymupdf.open(p)
        doc.close()
        return True
    except (pymupdf.FileDataError, OSError, ValueError):
        return False


def is_text(path: str) -> bool:
    """仅按扩展名判断是否为受支持的纯文本 / Markdown 文件。"""
    return Path(path).suffix.lower() in SUPPORTED_TEXT_INPUT


def is_txt(path: str) -> bool:
    """仅按扩展名判断是否为纯文本（.txt）。"""
    return Path(path).suffix.lower() in SUPPORTED_PLAIN_TEXT


def is_markdown(path: str) -> bool:
    """仅按扩展名判断是否为 Markdown（.md / .markdown）。"""
    return Path(path).suffix.lower() in SUPPORTED_MARKDOWN


def is_docx(path: str) -> bool:
    """仅按扩展名判断是否为 Word 文档（真正能否打开在转换时校验）。"""
    return Path(path).suffix.lower() == DOCX_SUFFIX


def _check_images(inputs: list[str]) -> list[Path]:
    """校验输入列表全部为存在的图片，返回 Path 列表；否则抛出 :class:`ConvertError`。"""
    if not inputs:
        raise ConvertError("没有可转换的图片。")
    result: list[Path] = []
    for raw in inputs:
        p = Path(raw)
        if not p.exists():
            raise ConvertError(f"文件不存在或已被删除：{p.name}")
        if not p.is_file():
            raise ConvertError(f"不是文件，无法作为图片转换：{p.name}")
        if p.suffix.lower() not in SUPPORTED_IMAGE_INPUT:
            raise ConvertError(f"不支持的图片格式：{p.name}")
        result.append(p)
    return result


def _open_image_rgb(path: Path) -> Image.Image:
    """打开图片；带透明通道且目标为不透明格式时，先合成到白底上。"""
    Image = _import_pil()
    try:
        im = Image.open(path)
        im.load()
    except Image.UnidentifiedImageError as exc:
        raise ConvertError(f"图片无法识别或已损坏：{path.name}") from exc
    except OSError as exc:
        raise ConvertError(f"读取图片失败：{path.name}（{exc}）") from exc
    return im


def _fit_icon(im: Image.Image) -> Image.Image:
    """ICO 图标边长不宜超过 256px，超限按比例缩小。"""
    Image = _import_pil()
    if max(im.size) <= 256:
        return im
    im = im.copy()
    im.thumbnail((256, 256), Image.LANCZOS)
    return im


def convert_images(
    inputs: list[str],
    target_format: str,
    output_dir: Optional[str] = None,
    on_progress: Optional[ProgressCallback] = None,
    should_cancel: Optional[CancelCheck] = None,
) -> list[str]:
    """
    把多张图片批量转换成目标图片格式，输出到同一目录。

    Args:
        inputs: 待转换图片路径列表。
        target_format: 目标格式，取值见 :data:`IMAGE_OUTPUT_FORMATS`（如 ``"PNG"``）。
        output_dir: 输出目录；为空时在第一张图片同级建 ``<原名>_to_<格式>`` 文件夹。
        on_progress: 进度回调，可选。

    Returns:
        生成的图片绝对路径列表。
    """
    fmt = target_format.upper()
    if fmt not in IMAGE_OUTPUT_FORMATS:
        raise ConvertError(f"不支持的图片输出格式：{target_format}")

    Image = _import_pil()
    images = _check_images(inputs)
    ext = _FORMAT_TO_EXT[fmt]

    first = images[0]
    out_dir = Path(output_dir) if output_dir else first.parent / f"{first.stem}_to_{ext[1:]}"
    out_dir.mkdir(parents=True, exist_ok=True)

    total = len(images)
    outputs: list[str] = []
    try:
        for index, img_path in enumerate(images, start=1):
            check_cancel(should_cancel)
            im = _open_image_rgb(img_path)
            # JPEG / PCX / PPM 不支持透明通道，统一合成白底。
            if fmt in {"JPEG", "PCX", "PPM"} and im.mode in ("RGBA", "LA", "P"):
                im = im.convert("RGBA")
                background = Image.new("RGB", im.size, (255, 255, 255))
                background.paste(im, mask=im.split()[-1])
                im = background
            elif fmt == "PPM" and im.mode not in ("RGB", "L"):
                im = im.convert("RGB")
            elif fmt == "QOI" and im.mode not in ("RGB", "RGBA"):
                keep_alpha = "A" in im.getbands() or "transparency" in im.info
                im = im.convert("RGBA" if keep_alpha else "RGB")
            elif fmt != "JPEG" and im.mode not in ("RGB", "RGBA", "L", "P"):
                im = im.convert("RGB")

            if fmt == "ICO":
                im = _fit_icon(im)

            out_path = _unique_path(out_dir / f"{img_path.stem}{ext}")
            save_kwargs = {}
            if fmt == "JPEG":
                save_kwargs["quality"] = 92
            elif fmt == "AVIF":
                save_kwargs["quality"] = 90
            im.save(out_path, fmt, **save_kwargs)
            outputs.append(str(out_path.resolve()))
            if on_progress:
                on_progress(index, total, img_path.name)
    except (OSError, ValueError) as exc:
        raise ConvertError(f"图片写入失败：{exc}") from exc

    return outputs


def images_to_pdf(
    inputs: list[str],
    output_pdf: Optional[str] = None,
    on_progress: Optional[ProgressCallback] = None,
    should_cancel: Optional[CancelCheck] = None,
) -> str:
    """
    把多张图片按选择顺序合并为一个 PDF，每张图占一页。

    Args:
        inputs: 待合并图片路径列表。
        output_pdf: 目标 PDF 路径；为空时取第一张图片同级，以其名称命名。
        on_progress: 进度回调，可选。

    Returns:
        生成的 PDF 绝对路径。
    """
    images = _check_images(inputs)

    first = images[0]
    if output_pdf:
        pdf_path = Path(output_pdf)
    else:
        pdf_path = first.parent / f"{first.stem}.pdf"
    pdf_path = _unique_path(pdf_path)

    total = len(images)
    opened: list[Image.Image] = []
    try:
        for index, img_path in enumerate(images, start=1):
            check_cancel(should_cancel)
            im = _open_image_rgb(img_path).convert("RGB")
            opened.append(im)
            if on_progress:
                on_progress(index, total, img_path.name)

        opened[0].save(
            pdf_path, "PDF", save_all=True, append_images=opened[1:]
        )
    except OSError as exc:
        raise ConvertError(f"生成 PDF 失败：{exc}") from exc
    finally:
        for im in opened:
            im.close()

    return str(pdf_path.resolve())


def pdf_to_images(
    pdf_path: str,
    target_format: str = "PNG",
    dpi: int = 150,
    output_dir: Optional[str] = None,
    on_progress: Optional[ProgressCallback] = None,
    should_cancel: Optional[CancelCheck] = None,
) -> list[str]:
    """
    把 PDF 逐页渲染为图片，输出到同名文件夹。

    Args:
        pdf_path: 源 PDF 路径。
        target_format: 输出图片格式，``"PNG"`` 或 ``"JPEG"``。
        dpi: 渲染分辨率，默认 150。
        output_dir: 输出目录；为空时在 PDF 同级建 ``<PDF名>_pages`` 文件夹。
        on_progress: 进度回调，可选。

    Returns:
        生成的图片绝对路径列表。
    """
    fmt = target_format.upper()
    if fmt not in ("PNG", "JPEG"):
        raise ConvertError(f"PDF 转图片不支持的格式：{target_format}")

    src = Path(pdf_path)
    if not src.is_file():
        raise ConvertError(f"PDF 不存在或已被删除：{src.name}")

    try:
        pymupdf = _import_pymupdf()
        doc = pymupdf.open(src)
    except (pymupdf.FileDataError, OSError, ValueError) as exc:
        raise ConvertError("文件不是有效的 PDF，可能已损坏。") from exc

    ext = _FORMAT_TO_EXT[fmt]
    out_dir = Path(output_dir) if output_dir else src.parent / f"{src.stem}_pages"
    out_dir.mkdir(parents=True, exist_ok=True)

    outputs: list[str] = []
    total = doc.page_count
    try:
        for index, page in enumerate(doc, start=1):
            check_cancel(should_cancel)
            pix = page.get_pixmap(dpi=dpi)
            out_path = _unique_path(out_dir / f"page-{index}{ext}")
            pix.save(out_path)
            outputs.append(str(out_path.resolve()))
            if on_progress:
                on_progress(index, total, f"第 {index} 页")
    except OSError as exc:
        raise ConvertError(f"PDF 渲染图片失败：{exc}") from exc
    finally:
        doc.close()

    if not outputs:
        raise ConvertError("该 PDF 没有可渲染的页面。")
    return outputs


# --------------------------------------------------------------------------
# 文档类转换（文本 / Word / PDF → 文本，纯离线，段落级还原）
# --------------------------------------------------------------------------


def _check_files(inputs: list[str], suffixes: set[str], label: str) -> list[Path]:
    """通用校验：输入非空、路径存在且为文件、扩展名属于指定集合。"""
    if not inputs:
        raise ConvertError(f"没有可转换的{label}。")
    result: list[Path] = []
    for raw in inputs:
        p = Path(raw)
        if not p.exists():
            raise ConvertError(f"文件不存在或已被删除：{p.name}")
        if not p.is_file():
            raise ConvertError(f"不是文件，无法作为{label}转换：{p.name}")
        if p.suffix.lower() not in suffixes:
            raise ConvertError(f"不支持的{label}格式：{p.name}")
        result.append(p)
    return result


def _read_text_bytes(path: Path) -> str:
    """读取纯文本，依次尝试 UTF-8 / GBK / Latin-1 解码，兜底失败抛业务错误。"""
    raw = path.read_bytes()
    for enc in ("utf-8", "gbk", "latin-1"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    raise ConvertError(f"文本编码无法识别：{path.name}")


def _import_docx():
    """延迟导入 python-docx，缺失时抛可直接展示的业务错误。"""
    try:
        from docx import Document  # type: ignore
    except ModuleNotFoundError as exc:
        raise ConvertError("缺少文档转换依赖（python-docx），请重新安装运行环境。") from exc
    return Document


def text_to_docx(
    inputs: list[str],
    output_dir: Optional[str] = None,
    on_progress: Optional[ProgressCallback] = None,
    should_cancel: Optional[CancelCheck] = None,
) -> list[str]:
    """
    把 txt / md 等纯文本批量转为 Word（.docx），按行保留为段落。

    Args:
        inputs: 待转换文本路径列表。
        output_dir: 输出目录；为空时在同级建 ``<原名>_docx`` 文件夹。
        on_progress: 进度回调，可选。

    Returns:
        生成的 docx 绝对路径列表。
    """
    Document = _import_docx()
    texts = _check_files(inputs, SUPPORTED_TEXT_INPUT, "文本文件")

    first = texts[0]
    out_dir = Path(output_dir) if output_dir else first.parent / f"{first.stem}_docx"
    out_dir.mkdir(parents=True, exist_ok=True)

    outputs: list[str] = []
    total = len(texts)
    try:
        for index, txt_path in enumerate(texts, start=1):
            check_cancel(should_cancel)
            content = _read_text_bytes(txt_path)
            doc = Document()
            for line in content.splitlines():
                doc.add_paragraph(line)
            out_path = _unique_path(out_dir / f"{txt_path.stem}{DOCX_SUFFIX}")
            doc.save(out_path)
            outputs.append(str(out_path.resolve()))
            if on_progress:
                on_progress(index, total, txt_path.name)
    except OSError as exc:
        raise ConvertError(f"写入 Word 文档失败：{exc}") from exc

    return outputs


def docx_to_text(
    inputs: list[str],
    target_format: str = "TXT",
    output_dir: Optional[str] = None,
    on_progress: Optional[ProgressCallback] = None,
    should_cancel: Optional[CancelCheck] = None,
) -> list[str]:
    """
    把 Word（.docx）批量转为纯文本（txt 或 md），提取各段落文字。

    Args:
        inputs: 待转换 docx 路径列表。
        target_format: ``"TXT"`` 或 ``"MD"``，内容一致、仅扩展名不同。
        output_dir: 输出目录；为空时在同级建 ``<原名>_txt`` 文件夹。
        on_progress: 进度回调，可选。

    Returns:
        生成的文本文件绝对路径列表。
    """
    fmt = target_format.upper()
    if fmt not in ("TXT", "MD"):
        raise ConvertError(f"Word 转文本不支持的格式：{target_format}")
    Document = _import_docx()
    docxs = _check_files(inputs, {DOCX_SUFFIX}, "Word 文档")

    ext = ".txt" if fmt == "TXT" else ".md"
    first = docxs[0]
    out_dir = Path(output_dir) if output_dir else first.parent / f"{first.stem}_txt"
    out_dir.mkdir(parents=True, exist_ok=True)

    outputs: list[str] = []
    total = len(docxs)
    for index, docx_path in enumerate(docxs, start=1):
        check_cancel(should_cancel)
        try:
            doc = Document(str(docx_path))
        except Exception as exc:  # python-docx 损坏时抛各种底层异常，统一兜底
            raise ConvertError(f"Word 文档无法打开或已损坏：{docx_path.name}") from exc
        text = "\n".join(p.text for p in doc.paragraphs)
        out_path = _unique_path(out_dir / f"{docx_path.stem}{ext}")
        try:
            out_path.write_text(text, encoding="utf-8")
        except OSError as exc:
            raise ConvertError(f"写入文本失败：{exc}") from exc
        outputs.append(str(out_path.resolve()))
        if on_progress:
            on_progress(index, total, docx_path.name)

    return outputs


def pdf_to_text(
    pdf_path: str,
    output_dir: Optional[str] = None,
    on_progress: Optional[ProgressCallback] = None,
    should_cancel: Optional[CancelCheck] = None,
) -> str:
    """
    提取 PDF 文字层，保存为纯文本 txt。

    Args:
        pdf_path: 源 PDF 路径。
        output_dir: 输出目录；为空时在 PDF 同级建 ``<PDF名>_text`` 文件夹。
        on_progress: 进度回调，可选。

    Returns:
        生成的 txt 绝对路径。

    Raises:
        ConvertError: PDF 无效、损坏，或扫描件无文字层时抛出。
    """
    src = Path(pdf_path)
    if not src.is_file():
        raise ConvertError(f"PDF 不存在或已被删除：{src.name}")

    try:
        pymupdf = _import_pymupdf()
        doc = pymupdf.open(src)
    except (pymupdf.FileDataError, OSError, ValueError) as exc:
        raise ConvertError("文件不是有效的 PDF，可能已损坏。") from exc

    out_dir = Path(output_dir) if output_dir else src.parent / f"{src.stem}_text"
    out_dir.mkdir(parents=True, exist_ok=True)

    parts: list[str] = []
    total = doc.page_count
    try:
        for index, page in enumerate(doc, start=1):
            check_cancel(should_cancel)
            parts.append(page.get_text())
            if on_progress:
                on_progress(index, total, f"第 {index} 页")
    except OSError as exc:
        raise ConvertError(f"读取 PDF 文字失败：{exc}") from exc
    finally:
        doc.close()

    text = "\n".join(parts).strip()
    if not text:
        raise ConvertError("未从 PDF 提取到文字，可能是扫描版图片，需要 OCR 才能转成可编辑文本。")

    out_path = _unique_path(out_dir / f"{src.stem}.txt")
    try:
        out_path.write_text(text, encoding="utf-8")
    except OSError as exc:
        raise ConvertError(f"写入文本失败：{exc}") from exc

    return str(out_path.resolve())
