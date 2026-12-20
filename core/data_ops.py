"""
表格数据与标记语言互转（纯离线、可打包进 exe）。

- 表格：CSV / TSV / XLSX / JSON 与简单 XML 表格互转，中间表示为 ``list[dict]``；
- Markdown → HTML；
- Word（.docx）→ HTML（语义级干净 HTML，不还原视觉样式）。

约定与其他核心模块一致：只收路径字符串、返回结果或抛 :class:`ConvertError`。
"""

from __future__ import annotations

import csv
import html as html_lib
import json
import os
import re
import tempfile
import xml.etree.ElementTree as ET
from html.parser import HTMLParser
from pathlib import Path
from typing import Callable, Optional

from .convert import ConvertError, ProgressCallback, _read_text_bytes, _unique_path
from .errors import CancelCheck, TaskCanceledError, check_cancel

# 表格可识别 / 可写出的扩展名
TABLE_INPUT_EXTS = {".csv", ".tsv", ".xlsx", ".json", ".xml"}
TABLE_OUTPUT_EXTS = {".csv", ".tsv", ".xlsx", ".json", ".xml"}
MAX_TABLE_BYTES = 256 * 1024 * 1024
MAX_TABLE_ROWS = 1_000_000
MAX_XML_DEPTH = 3

# HTML 文档扩展名
HTML_SUFFIXES = {".html", ".htm"}


# --------------------------------------------------------------------------
# 表格读写（中间表示：list[dict[str, str]]）
# --------------------------------------------------------------------------


def _read_csv(path: Path, should_cancel: Optional[CancelCheck] = None) -> list[dict]:
    _ensure_table_size(path)
    try:
        with open(path, encoding="utf-8-sig", newline="") as f:
            rows = []
            for row in csv.DictReader(f):
                check_cancel(should_cancel)
                _check_row_limit(len(rows) + 1, path)
                rows.append(dict(row))
            return rows
    except (OSError, UnicodeDecodeError, csv.Error) as exc:
        raise ConvertError(f"CSV 读取失败：{path.name}（{exc}）") from exc


def _read_tsv(path: Path, should_cancel: Optional[CancelCheck] = None) -> list[dict]:
    _ensure_table_size(path)
    try:
        with open(path, encoding="utf-8-sig", newline="") as f:
            rows = []
            for row in csv.DictReader(f, delimiter="\t"):
                check_cancel(should_cancel)
                _check_row_limit(len(rows) + 1, path)
                rows.append(dict(row))
            return rows
    except (OSError, UnicodeDecodeError, csv.Error) as exc:
        raise ConvertError(f"TSV 读取失败：{path.name}（{exc}）") from exc


def _read_xlsx(path: Path, should_cancel: Optional[CancelCheck] = None) -> list[dict]:
    _ensure_table_size(path)
    try:
        from openpyxl import load_workbook
    except ModuleNotFoundError as exc:
        raise ConvertError("缺少表格处理依赖（openpyxl），请重新安装运行环境。") from exc
    wb = None
    try:
        wb = load_workbook(path, read_only=True, data_only=True)
        ws = wb.active
        rows = []
        for row in ws.iter_rows(values_only=True):
            check_cancel(should_cancel)
            _check_row_limit(len(rows) + 1, path)
            rows.append(row)
    except TaskCanceledError:
        raise
    except Exception as exc:
        raise ConvertError(f"Excel 读取失败：{path.name}（{exc}）") from exc
    finally:
        if wb is not None:
            wb.close()

    if not rows:
        return []
    headers = [str(h) if h is not None else "" for h in rows[0]]
    return [
        {headers[i]: ("" if v is None else str(v)) for i, v in enumerate(row)}
        for row in rows[1:]
    ]


def _read_json(path: Path, should_cancel: Optional[CancelCheck] = None) -> list[dict]:
    _ensure_table_size(path)
    try:
        check_cancel(should_cancel)
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ConvertError(f"JSON 读取失败：{path.name}（{exc}）") from exc
    check_cancel(should_cancel)
    if not isinstance(data, list):
        raise ConvertError("JSON 需为对象数组（如 [{\"列\": \"值\"}]）才能转为表格。")
    _check_row_limit(len(data), path)
    return [dict(row) for row in data]


_XML_DECLARATION_RE = re.compile(r"<!\s*(?:DOCTYPE|ENTITY)\b", re.IGNORECASE)


def _read_xml(path: Path, should_cancel: Optional[CancelCheck] = None) -> list[dict]:
    """读取 FileQuickBox 简单 XML 表格，不解析 DTD、实体或任意 XML 文档。"""
    check_cancel(should_cancel)
    _ensure_table_size(path)
    try:
        content = path.read_text(encoding="utf-8-sig")
    except (OSError, UnicodeDecodeError) as exc:
        raise ConvertError(f"XML 读取失败：{path.name}（仅支持 UTF-8 XML）") from exc

    if _XML_DECLARATION_RE.search(content):
        raise ConvertError(f"XML 读取失败：{path.name}（不支持 DTD 或实体声明）")
    check_cancel(should_cancel)
    try:
        root = ET.fromstring(content)
    except ET.ParseError as exc:
        raise ConvertError(f"XML 读取失败：{path.name}（文件格式无效）") from exc

    if root.tag != "table" or root.attrib or (root.text and root.text.strip()):
        raise ConvertError(f"XML 格式不支持：{path.name}（需要 table 根节点）")
    check_cancel(should_cancel)

    rows: list[dict] = []
    for row_element in root:
        check_cancel(should_cancel)
        _check_row_limit(len(rows) + 1, path)
        if (row_element.tag != "row" or row_element.attrib
                or (row_element.text and row_element.text.strip())):
            raise ConvertError(f"XML 格式不支持：{path.name}（table 下仅允许 row）")
        row: dict[str, str] = {}
        for cell in row_element:
            check_cancel(should_cancel)
            if cell.tag != "cell" or set(cell.attrib) != {"name"} or len(cell) != 0:
                raise ConvertError(
                    f"XML 格式不支持：{path.name}（row 下需要带 name 属性的 cell）"
                )
            if cell.tail and cell.tail.strip():
                raise ConvertError(f"XML 格式不支持：{path.name}（cell 之间不允许额外文本）")
            name = cell.attrib["name"]
            if name in row:
                raise ConvertError(f"XML 格式无效：{path.name}（同一行含重复列名）")
            row[name] = cell.text or ""
        rows.append(row)
    return rows


def _ensure_table_size(path: Path) -> None:
    """拒绝明显超出桌面工具承受范围的表格，避免一次性读入造成内存耗尽。"""
    try:
        size = path.stat().st_size
    except OSError as exc:
        raise ConvertError(f"表格无法读取：{path.name}") from exc
    if size > MAX_TABLE_BYTES:
        raise ConvertError(
            f"表格过大：{path.name}（上限 {MAX_TABLE_BYTES // (1024 * 1024)} MB）"
        )


def _check_row_limit(row_count: int, path: Path) -> None:
    if row_count > MAX_TABLE_ROWS:
        raise ConvertError(
            f"表格行数过多：{path.name}（上限 {MAX_TABLE_ROWS:,} 行）"
        )


_READERS: dict[str, Callable[[Path, Optional[CancelCheck]], list[dict]]] = {
    ".csv": _read_csv,
    ".tsv": _read_tsv,
    ".xlsx": _read_xlsx,
    ".json": _read_json,
    ".xml": _read_xml,
}


# 可作为公式引导符的首字符：以这些字符开头的单元格被表格软件（Excel / WPS）
# 当作公式执行，写出时需加前导单引号强制按文本处理。
_FORMULA_LEAD_CHARS = ("=", "+", "-", "@", "\t", "\r")


def _safe_cell(value: object) -> str:
    """写出到表格前的单元格防护：公式引导符开头时加前导单引号，避免被当作公式执行。"""
    s = "" if value is None else str(value)
    if s[:1] in _FORMULA_LEAD_CHARS:
        return "'" + s
    return s


def _escaped_rows(rows: list[dict]) -> list[dict]:
    """批量对表头和单元格做公式注入转义。"""
    safe_rows: list[dict] = []
    for row in rows:
        safe_row: dict[str, str] = {}
        for header, value in row.items():
            safe_header = _safe_cell(header)
            if safe_header in safe_row:
                raise ConvertError("公式转义后出现重复列名，无法安全写出表格。")
            safe_row[safe_header] = _safe_cell(value)
        safe_rows.append(safe_row)
    return safe_rows


def _write_csv(rows: list[dict], out: Path,
               should_cancel: Optional[CancelCheck] = None) -> None:
    safe_rows = _escaped_rows(rows)
    headers = list(safe_rows[0].keys()) if safe_rows else []
    try:
        with open(out, "w", encoding="utf-8-sig", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=headers)
            writer.writeheader()
            for row in safe_rows:
                check_cancel(should_cancel)
                writer.writerow(row)
    except OSError as exc:
        raise ConvertError(f"CSV 写入失败：{out.name}") from exc


def _write_tsv(rows: list[dict], out: Path,
               should_cancel: Optional[CancelCheck] = None) -> None:
    safe_rows = _escaped_rows(rows)
    headers = list(safe_rows[0].keys()) if safe_rows else []
    try:
        with open(out, "w", encoding="utf-8-sig", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=headers, delimiter="\t")
            writer.writeheader()
            for row in safe_rows:
                check_cancel(should_cancel)
                writer.writerow(row)
    except OSError as exc:
        raise ConvertError(f"TSV 写入失败：{out.name}") from exc


def _write_xlsx(rows: list[dict], out: Path,
                should_cancel: Optional[CancelCheck] = None) -> None:
    try:
        from openpyxl import Workbook
    except ModuleNotFoundError as exc:
        raise ConvertError("缺少表格处理依赖（openpyxl），请重新安装运行环境。") from exc
    wb = Workbook()
    ws = wb.active
    safe_rows = _escaped_rows(rows)
    headers = list(safe_rows[0].keys()) if safe_rows else []
    ws.append(headers)
    for row in safe_rows:
        check_cancel(should_cancel)
        ws.append([row.get(h, "") for h in headers])
    check_cancel(should_cancel)
    try:
        wb.save(out)
    except OSError as exc:
        raise ConvertError(f"Excel 写入失败：{out.name}") from exc


def _write_json(rows: list[dict], out: Path,
                should_cancel: Optional[CancelCheck] = None) -> None:
    try:
        check_cancel(should_cancel)
        out.write_text(
            json.dumps(_escaped_rows(rows), ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        check_cancel(should_cancel)
    except OSError as exc:
        raise ConvertError(f"JSON 写入失败：{out.name}") from exc


def _write_xml(rows: list[dict], out: Path,
               should_cancel: Optional[CancelCheck] = None) -> None:
    """写出仅含 table / row / cell 的 UTF-8 XML，ElementTree 负责转义文本。"""
    root = ET.Element("table")
    for row in rows:
        check_cancel(should_cancel)
        row_element = ET.SubElement(root, "row")
        for name, value in row.items():
            check_cancel(should_cancel)
            cell = ET.SubElement(row_element, "cell", {"name": str(name)})
            cell.text = "" if value is None else str(value)

    tree = ET.ElementTree(root)
    try:
        check_cancel(should_cancel)
        tree.write(out, encoding="utf-8", xml_declaration=True)
        check_cancel(should_cancel)
    except OSError as exc:
        raise ConvertError(f"XML 写入失败：{out.name}") from exc


_WRITERS: dict[str, Callable[[list[dict], Path, Optional[CancelCheck]], None]] = {
    ".csv": _write_csv,
    ".tsv": _write_tsv,
    ".xlsx": _write_xlsx,
    ".json": _write_json,
    ".xml": _write_xml,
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


def is_xml(path: str) -> bool:
    return Path(path).suffix.lower() == ".xml"


def is_html(path: str) -> bool:
    return Path(path).suffix.lower() in HTML_SUFFIXES


def convert_table(
    input_path: str,
    target_ext: str,
    output_dir: Optional[str] = None,
    on_progress: Optional[ProgressCallback] = None,
    should_cancel: Optional[CancelCheck] = None,
) -> str:
    """
    单个表格文件在 CSV / TSV / XLSX / JSON / 简单 XML 之间互转。

    Args:
        input_path: 源表格路径。
        target_ext: 目标扩展名，``.csv`` / ``.tsv`` / ``.xlsx`` / ``.json`` / ``.xml``。
        output_dir: 输出目录；为空时在同级建 ``<原名>_<目标格式>`` 文件夹。
        on_progress: 进度回调，可选。
        should_cancel: 取消检查回调，可选。

    Returns:
        生成文件的绝对路径。
    """
    src = Path(input_path)
    if not src.is_file():
        raise ConvertError(f"文件不存在或已被删除：{src.name}")
    src_ext = src.suffix.lower()
    if src_ext not in TABLE_INPUT_EXTS:
        raise ConvertError(f"不支持的表格格式：{src.name}")

    target_ext = target_ext.lower()
    if target_ext not in TABLE_OUTPUT_EXTS:
        raise ConvertError(f"不支持的表格目标格式：{target_ext}")
    if target_ext == src_ext:
        raise ConvertError("源格式与目标格式相同，无需转换。")

    check_cancel(should_cancel)
    rows = _READERS[src_ext](src, should_cancel)
    check_cancel(should_cancel)

    out_dir = Path(output_dir) if output_dir else src.parent / f"{src.stem}_{target_ext[1:]}"
    out_dir.mkdir(parents=True, exist_ok=True)
    out = _unique_path(out_dir / f"{src.stem}{target_ext}")
    temp_fd, temp_name = tempfile.mkstemp(
        prefix=f".{out.stem}.", suffix=out.suffix + ".tmp", dir=out_dir
    )
    os.close(temp_fd)
    temp_out = Path(temp_name)
    try:
        _WRITERS[target_ext](rows, temp_out, should_cancel)
        check_cancel(should_cancel)
        os.replace(temp_out, out)
    except TaskCanceledError:
        try:
            temp_out.unlink(missing_ok=True)
        except OSError:
            pass
        raise
    except Exception:
        try:
            temp_out.unlink(missing_ok=True)
        except OSError:
            pass
        raise

    if on_progress:
        on_progress(1, 1, src.name)
    return str(out.resolve())


# --------------------------------------------------------------------------
# 标记语言 / 文档 → HTML
# --------------------------------------------------------------------------


# --------------------------------------------------------------------------
# 输出 HTML 的安全清洗：标签 / 属性白名单，剥离事件属性与危险链接
# --------------------------------------------------------------------------

_ALLOWED_TAGS = {
    "p", "br", "strong", "b", "em", "i", "u", "sub", "sup",
    "h1", "h2", "h3", "h4", "h5", "h6",
    "ul", "ol", "li", "blockquote", "code", "pre",
    "a", "table", "thead", "tbody", "tr", "th", "td",
    "img", "span", "hr", "div", "figure", "figcaption",
}

# 连同内部内容一起丢弃的危险标签（脚本、框架、表单、多媒体、内联矢量等）
_DROP_CONTENT_TAGS = {
    "script", "style", "iframe", "object", "embed", "link", "meta",
    "form", "input", "button", "textarea", "video", "audio", "svg",
    "canvas", "base", "noscript", "frame", "frameset",
}

# 各标签允许保留的属性；"*" 为所有标签通用
_ALLOWED_ATTRS: dict[str, set[str]] = {
    "*": {"title", "alt"},
    "a": {"href", "title", "target", "rel"},
    "img": {"src", "alt", "title", "width", "height"},
}

# 自闭合标签
_SELF_CLOSING = {"br", "hr", "img", "meta", "link"}


def _safe_url(url: str) -> Optional[str]:
    """校验链接 / 资源地址协议；危险协议（javascript:、vbscript:、非图片 data:）返回 None。"""
    u = (url or "").strip()
    if not u:
        return None
    low = u.lower()
    if low.startswith(("javascript:", "vbscript:")):
        return None
    if low.startswith("data:"):
        # 仅放行内联图片，其余 data: 资源一律剥离
        return u if low.startswith("data:image/") else None
    return u


class _HtmlSanitizer(HTMLParser):
    """按白名单重建 HTML：剥离危险标签与事件属性，保留安全标签与可见文本。"""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self._out: list[str] = []
        self._drop_depth = 0  # 处于危险标签内时累加，内部内容一并丢弃

    def _filter_attrs(self, tag: str, attrs) -> list[tuple[str, str]]:
        allowed = _ALLOWED_ATTRS.get("*", set()) | _ALLOWED_ATTRS.get(tag, set())
        cleaned: list[tuple[str, str]] = []
        for name, value in attrs:
            name = name.lower()
            if name.startswith("on"):  # 事件属性（onclick 等）一律剥离
                continue
            if name not in allowed:
                continue
            if name in ("href", "src"):
                safe = _safe_url(str(value or ""))
                if safe is None:
                    continue
                cleaned.append((name, safe))
                continue
            cleaned.append((name, html_lib.escape(str(value or ""), quote=True)))
        return cleaned

    @staticmethod
    def _render(tag: str, attrs: list[tuple[str, str]], self_closing: bool) -> str:
        attr_str = "".join(f' {k}="{v}"' for k, v in attrs)
        if self_closing:
            return f"<{tag}{attr_str} />"
        return f"<{tag}{attr_str}>"

    def handle_starttag(self, tag: str, attrs) -> None:
        tag = tag.lower()
        if tag in _DROP_CONTENT_TAGS:
            self._drop_depth += 1
            return
        if self._drop_depth or tag not in _ALLOWED_TAGS:
            # 危险标签内、或非白名单标签：标签本身不输出，内部文本保留
            return
        self._out.append(self._render(tag, self._filter_attrs(tag, attrs), False))

    def handle_startendtag(self, tag: str, attrs) -> None:
        tag = tag.lower()
        if tag in _DROP_CONTENT_TAGS or self._drop_depth:
            return
        if tag not in _ALLOWED_TAGS:
            return
        self._out.append(
            self._render(tag, self._filter_attrs(tag, attrs), tag in _SELF_CLOSING)
        )

    def handle_endtag(self, tag: str) -> None:
        tag = tag.lower()
        if tag in _DROP_CONTENT_TAGS:
            if self._drop_depth:
                self._drop_depth -= 1
            return
        if self._drop_depth:
            return
        if tag in _ALLOWED_TAGS:
            self._out.append(f"</{tag}>")

    def handle_data(self, data: str) -> None:
        if self._drop_depth == 0:
            self._out.append(html_lib.escape(data))

    def sanitized(self) -> str:
        return "".join(self._out)


def sanitize_html(body: str) -> str:
    """对外入口：清洗一段 HTML 片段，返回白名单内的安全 HTML；解析失败退化为纯文本转义。"""
    parser = _HtmlSanitizer()
    try:
        parser.feed(body)
        parser.close()
    except Exception:  # 畸形 HTML 容错：宁丢结构，不带出危险内容
        return html_lib.escape(body)
    return parser.sanitized()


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
        raise ConvertError(f"文件不存在或已被删除：{src.name}")

    text = _read_text_bytes(src)
    body = sanitize_html(markdown.markdown(text, extensions=["tables", "fenced_code"]))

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
        raise ConvertError(f"文件不存在或已被删除：{src.name}")

    try:
        with open(src, "rb") as f:
            result = mammoth.convert_to_html(f)
        body = sanitize_html(result.value)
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
        raise ConvertError(f"文件不存在或已被删除：{src.name}")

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
        raise ConvertError(f"文件不存在或已被删除：{src.name}")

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
