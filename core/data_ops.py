"""
表格数据与标记语言互转（纯离线、可打包进 exe）。

- 表格：CSV / XLSX / JSON 三者互转，中间表示为 ``list[dict]``（首行表头）；
- Markdown → HTML；
- Word（.docx）→ HTML（语义级干净 HTML，不还原视觉样式）。

约定与其他核心模块一致：只收路径字符串、返回结果或抛 :class:`ConvertError`。
"""

from __future__ import annotations

import csv
import html as html_lib
import json
from html.parser import HTMLParser
from pathlib import Path
from typing import Callable, Optional

from .convert import ConvertError, ProgressCallback, _read_text_bytes, _unique_path

# 表格可识别 / 可写出的扩展名
TABLE_INPUT_EXTS = {".csv", ".tsv", ".xlsx", ".json"}
TABLE_OUTPUT_EXTS = {".csv", ".tsv", ".xlsx", ".json"}

# HTML 文档扩展名
HTML_SUFFIXES = {".html", ".htm"}


# --------------------------------------------------------------------------
# 表格读写（中间表示：list[dict[str, str]]）
# --------------------------------------------------------------------------


def _read_csv(path: Path) -> list[dict]:
    try:
        with open(path, encoding="utf-8-sig", newline="") as f:
            return [dict(row) for row in csv.DictReader(f)]
    except (OSError, UnicodeDecodeError, csv.Error) as exc:
        raise ConvertError(f"CSV 读取失败：{path.name}（{exc}）") from exc


def _read_tsv(path: Path) -> list[dict]:
    try:
        with open(path, encoding="utf-8-sig", newline="") as f:
            return [dict(row) for row in csv.DictReader(f, delimiter="\t")]
    except (OSError, UnicodeDecodeError, csv.Error) as exc:
        raise ConvertError(f"TSV 读取失败：{path.name}（{exc}）") from exc


def _read_xlsx(path: Path) -> list[dict]:
    try:
        from openpyxl import load_workbook
    except ModuleNotFoundError as exc:
        raise ConvertError("缺少表格处理依赖（openpyxl），请重新安装运行环境。") from exc
    try:
        wb = load_workbook(path, read_only=True, data_only=True)
        ws = wb.active
        rows = list(ws.iter_rows(values_only=True))
        wb.close()
    except Exception as exc:
        raise ConvertError(f"Excel 读取失败：{path.name}（{exc}）") from exc

    if not rows:
        return []
    headers = [str(h) if h is not None else "" for h in rows[0]]
    return [
        {headers[i]: ("" if v is None else str(v)) for i, v in enumerate(row)}
        for row in rows[1:]
    ]


def _read_json(path: Path) -> list[dict]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ConvertError(f"JSON 读取失败：{path.name}（{exc}）") from exc
    if not isinstance(data, list):
        raise ConvertError("JSON 需为对象数组（如 [{\"列\": \"值\"}]）才能转为表格。")
    return [dict(row) for row in data]


_READERS: dict[str, Callable[[Path], list[dict]]] = {
    ".csv": _read_csv,
    ".tsv": _read_tsv,
    ".xlsx": _read_xlsx,
    ".json": _read_json,
}


def _write_csv(rows: list[dict], out: Path) -> None:
    headers = list(rows[0].keys()) if rows else []
    try:
        with open(out, "w", encoding="utf-8-sig", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=headers)
            writer.writeheader()
            writer.writerows(rows)
    except OSError as exc:
        raise ConvertError(f"CSV 写入失败：{exc}") from exc


def _write_tsv(rows: list[dict], out: Path) -> None:
    headers = list(rows[0].keys()) if rows else []
    try:
        with open(out, "w", encoding="utf-8-sig", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=headers, delimiter="\t")
            writer.writeheader()
            writer.writerows(rows)
    except OSError as exc:
        raise ConvertError(f"TSV 写入失败：{exc}") from exc


def _write_xlsx(rows: list[dict], out: Path) -> None:
    try:
        from openpyxl import Workbook
    except ModuleNotFoundError as exc:
        raise ConvertError("缺少表格处理依赖（openpyxl），请重新安装运行环境。") from exc
    wb = Workbook()
    ws = wb.active
    headers = list(rows[0].keys()) if rows else []
    ws.append(headers)
    for row in rows:
        ws.append([row.get(h, "") for h in headers])
    try:
        wb.save(out)
    except OSError as exc:
        raise ConvertError(f"Excel 写入失败：{exc}") from exc


def _write_json(rows: list[dict], out: Path) -> None:
    try:
        out.write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")
    except OSError as exc:
        raise ConvertError(f"JSON 写入失败：{exc}") from exc


_WRITERS: dict[str, Callable[[list[dict], Path], None]] = {
    ".csv": _write_csv,
    ".tsv": _write_tsv,
    ".xlsx": _write_xlsx,
    ".json": _write_json,
}


def is_table(path: str) -> bool:
    """按扩展名判断是否为受支持的表格数据文件。"""
    return Path(path).suffix.lower() in TABLE_INPUT_EXTS


def is_csv(path: str) -> bool:
    return Path(path).suffix.lower() == ".csv"


def is_xlsx(path: str) -> bool:
    return Path(path).suffix.lower() == ".xlsx"


def is_json(path: str) -> bool:
    return Path(path).suffix.lower() == ".json"


def is_tsv(path: str) -> bool:
    return Path(path).suffix.lower() == ".tsv"


def is_html(path: str) -> bool:
    return Path(path).suffix.lower() in HTML_SUFFIXES


def convert_table(
    input_path: str,
    target_ext: str,
    output_dir: Optional[str] = None,
    on_progress: Optional[ProgressCallback] = None,
) -> str:
    """
    单个表格文件在 CSV / XLSX / JSON 之间互转。

    Args:
        input_path: 源表格路径。
        target_ext: 目标扩展名，``.csv`` / ``.xlsx`` / ``.json``。
        output_dir: 输出目录；为空时在同级建 ``<原名>_<目标格式>`` 文件夹。
        on_progress: 进度回调，可选。

    Returns:
        生成文件的绝对路径。
    """
    src = Path(input_path)
    if not src.is_file():
        raise ConvertError(f"文件不存在或已被删除：{input_path}")
    src_ext = src.suffix.lower()
    if src_ext not in TABLE_INPUT_EXTS:
        raise ConvertError(f"不支持的表格格式：{src.name}")

    target_ext = target_ext.lower()
    if target_ext not in TABLE_OUTPUT_EXTS:
        raise ConvertError(f"不支持的表格目标格式：{target_ext}")
    if target_ext == src_ext:
        raise ConvertError("源格式与目标格式相同，无需转换。")

    rows = _READERS[src_ext](src)

    out_dir = Path(output_dir) if output_dir else src.parent / f"{src.stem}_{target_ext[1:]}"
    out_dir.mkdir(parents=True, exist_ok=True)
    out = _unique_path(out_dir / f"{src.stem}{target_ext}")
    _WRITERS[target_ext](rows, out)

    if on_progress:
        on_progress(1, 1, src.name)
    return str(out.resolve())


# --------------------------------------------------------------------------
# 标记语言 / 文档 → HTML
# --------------------------------------------------------------------------


def _wrap_html(title: str, body: str) -> str:
    safe_title = html_lib.escape(title)
    return (
        "<!DOCTYPE html>\n<html lang=\"zh-CN\">\n<head>\n"
        "<meta charset=\"utf-8\">\n"
        f"<title>{safe_title}</title>\n"
        "<style>body{font-family:system-ui,sans-serif;max-width:820px;margin:2rem auto;"
        "padding:0 1rem;line-height:1.7;}</style>\n</head>\n"
        f"<body>\n{body}\n</body>\n</html>\n"
    )


def markdown_to_html(
    input_path: str,
    output_dir: Optional[str] = None,
    on_progress: Optional[ProgressCallback] = None,
) -> str:
    """Markdown 文件转为带基础样式的 HTML 页面。"""
    try:
        import markdown
    except ModuleNotFoundError as exc:
        raise ConvertError("缺少 Markdown 处理依赖（markdown），请重新安装运行环境。") from exc

    src = Path(input_path)
    if not src.is_file():
        raise ConvertError(f"文件不存在或已被删除：{input_path}")

    text = _read_text_bytes(src)
    body = markdown.markdown(text, extensions=["tables", "fenced_code"])

    out_dir = Path(output_dir) if output_dir else src.parent / f"{src.stem}_html"
    out_dir.mkdir(parents=True, exist_ok=True)
    out = _unique_path(out_dir / f"{src.stem}.html")
    try:
        out.write_text(_wrap_html(src.stem, body), encoding="utf-8")
    except OSError as exc:
        raise ConvertError(f"写入 HTML 失败：{exc}") from exc

    if on_progress:
        on_progress(1, 1, src.name)
    return str(out.resolve())


def docx_to_html(
    input_path: str,
    output_dir: Optional[str] = None,
    on_progress: Optional[ProgressCallback] = None,
) -> str:
    """Word 文档转为语义级 HTML（标题、列表、表格、加粗等）。"""
    try:
        import mammoth
    except ModuleNotFoundError as exc:
        raise ConvertError("缺少文档转 HTML 依赖（mammoth），请重新安装运行环境。") from exc

    src = Path(input_path)
    if not src.is_file():
        raise ConvertError(f"文件不存在或已被删除：{input_path}")

    try:
        with open(src, "rb") as f:
            result = mammoth.convert_to_html(f)
        body = result.value
    except Exception as exc:
        raise ConvertError(f"Word 文档无法打开或已损坏：{src.name}") from exc

    out_dir = Path(output_dir) if output_dir else src.parent / f"{src.stem}_html"
    out_dir.mkdir(parents=True, exist_ok=True)
    out = _unique_path(out_dir / f"{src.stem}.html")
    try:
        out.write_text(_wrap_html(src.stem, body), encoding="utf-8")
    except OSError as exc:
        raise ConvertError(f"写入 HTML 失败：{exc}") from exc

    if on_progress:
        on_progress(1, 1, src.name)
    return str(out.resolve())


class _TextExtractor(HTMLParser):
    """从 HTML 中提取可见文本，跳过 ``script`` / ``style`` 内的内容。"""

    def __init__(self) -> None:
        super().__init__()
        self._skip = 0
        self.parts: list[str] = []

    def handle_starttag(self, tag: str, attrs) -> None:
        if tag in ("script", "style", "title"):
            self._skip += 1

    def handle_endtag(self, tag: str) -> None:
        if tag in ("script", "style", "title") and self._skip:
            self._skip -= 1

    def handle_data(self, data: str) -> None:
        if self._skip == 0:
            text = data.strip()
            if text:
                self.parts.append(text)


def plain_text_to_html(
    input_path: str,
    output_dir: Optional[str] = None,
    on_progress: Optional[ProgressCallback] = None,
) -> str:
    """纯文本（.txt）转成带基础样式的 HTML 页面，转义特殊字符并保留换行。"""
    src = Path(input_path)
    if not src.is_file():
        raise ConvertError(f"文件不存在或已被删除：{input_path}")

    text = _read_text_bytes(src)
    body = html_lib.escape(text).replace("\n", "<br>\n")

    out_dir = Path(output_dir) if output_dir else src.parent / f"{src.stem}_html"
    out_dir.mkdir(parents=True, exist_ok=True)
    out = _unique_path(out_dir / f"{src.stem}.html")
    try:
        out.write_text(_wrap_html(src.stem, body), encoding="utf-8")
    except OSError as exc:
        raise ConvertError(f"写入 HTML 失败：{exc}") from exc

    if on_progress:
        on_progress(1, 1, src.name)
    return str(out.resolve())


def html_to_text(
    input_path: str,
    output_dir: Optional[str] = None,
    on_progress: Optional[ProgressCallback] = None,
) -> str:
    """HTML 网页去除标签后提取为纯文本（.txt）。"""
    src = Path(input_path)
    if not src.is_file():
        raise ConvertError(f"文件不存在或已被删除：{input_path}")

    raw = _read_text_bytes(src)
    parser = _TextExtractor()
    try:
        parser.feed(raw)
    except Exception as exc:  # HTMLParser 对个别畸形标签容错
        raise ConvertError(f"HTML 解析失败：{src.name}（{exc}）") from exc
    text = "\n".join(parser.parts)

    if not text.strip():
        raise ConvertError("未从 HTML 中提取到可见文本。")

    out_dir = Path(output_dir) if output_dir else src.parent / f"{src.stem}_txt"
    out_dir.mkdir(parents=True, exist_ok=True)
    out = _unique_path(out_dir / f"{src.stem}.txt")
    try:
        out.write_text(text, encoding="utf-8")
    except OSError as exc:
        raise ConvertError(f"写入文本失败：{exc}") from exc

    if on_progress:
        on_progress(1, 1, src.name)
    return str(out.resolve())
