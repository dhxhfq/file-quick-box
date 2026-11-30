"""
文件维护工具核心模块。

当前提供：
- 批量重命名：使用 ``{name}`` / ``{index}`` 模板，保留原扩展名，拒绝覆盖；
- 文件哈希：流式计算 SHA-256 / SHA-1 / MD5，适合大文件。

模块与界面解耦；所有可预期错误统一抛出 :class:`FileOpError`。
"""

from __future__ import annotations

import hashlib
import os
import re
from dataclasses import dataclass
from pathlib import Path
from string import Formatter
from typing import Callable, Optional

from .errors import CancelCheck, TaskCanceledError, check_cancel

ProgressCallback = Callable[[int, int, str], None]

HASH_ALGORITHMS = {
    "sha256": "SHA-256",
    "sha1": "SHA-1",
    "md5": "MD5",
}

_HASH_CHUNK_SIZE = 1024 * 1024
_INVALID_FILENAME_CHARS = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
_INDEX_FORMAT = re.compile(r"0[1-9]\d*d")
_WINDOWS_RESERVED_NAMES = {
    "CON", "PRN", "AUX", "NUL",
    *(f"COM{i}" for i in range(1, 10)),
    *(f"LPT{i}" for i in range(1, 10)),
}


class FileOpError(Exception):
    """文件维护操作中的可预期业务错误，消息可直接展示给用户。"""


@dataclass(frozen=True)
class RenameResult:
    """一次成功重命名的源路径与目标路径。"""

    old_path: str
    new_path: str


@dataclass(frozen=True)
class HashResult:
    """单个文件的哈希结果。"""

    path: str
    algorithm: str
    digest: str


def _path_key(path: Path) -> str:
    """使用系统路径规则生成比较键；Windows 上自动忽略大小写。"""
    return os.path.normcase(os.path.abspath(str(path)))


def _validate_pattern(pattern: str) -> None:
    """校验模板只包含受支持的占位符与数字索引格式。"""
    if not pattern.strip():
        raise FileOpError("重命名模板不能为空。")

    try:
        parts = list(Formatter().parse(pattern))
    except ValueError as exc:
        raise FileOpError("重命名模板的花括号不完整。") from exc

    for _, field_name, format_spec, conversion in parts:
        if field_name is None:
            continue
        if field_name not in {"name", "index"}:
            raise FileOpError("模板仅支持 {name} 和 {index} 占位符。")
        if conversion:
            raise FileOpError("重命名模板不支持转换标记。")
        if field_name == "index":
            if format_spec and not _INDEX_FORMAT.fullmatch(format_spec):
                raise FileOpError(
                    "序号格式仅支持 {index} 或 {index:02d} 这类补零写法。"
                )
        elif format_spec:
            raise FileOpError("{name} 占位符不支持格式说明。")


def _render_name(path: Path, pattern: str, index: int) -> str:
    """按模板生成新文件名，并校验 Windows 文件名限制。"""
    source_name = path.name if path.is_dir() else path.stem
    try:
        base = pattern.format(name=source_name, index=index).strip()
    except (KeyError, ValueError, IndexError) as exc:
        raise FileOpError("重命名模板无法生成有效文件名。") from exc

    if not base:
        raise FileOpError("重命名模板生成了空文件名。")
    if _INVALID_FILENAME_CHARS.search(base):
        raise FileOpError('新文件名不能包含 \\ / : * ? " < > | 等字符。')
    if base.endswith((" ", ".")):
        raise FileOpError("新文件名不能以空格或句点结尾。")
    if base.split(".", 1)[0].upper() in _WINDOWS_RESERVED_NAMES:
        raise FileOpError(f"新文件名“{base}”是 Windows 保留名称。")

    suffix = path.suffix if path.is_file() else ""
    new_name = f"{base}{suffix}"
    if len(new_name) > 255:
        raise FileOpError("新文件名过长，请缩短重命名模板。")
    return new_name


def _temporary_path(source: Path) -> Path:
    """在源文件同目录生成一个当前不存在的临时路径。"""
    while True:
        candidate = source.parent / f".filequickbox-{os.urandom(8).hex()}.tmp"
        if not candidate.exists():
            return candidate


def _restore_after_failure(
    staged: list[tuple[Path, Path]],
    completed: list[tuple[Path, Path]],
) -> None:
    """
    尽力恢复重命名前的状态。

    ``staged`` 为 ``(原路径, 临时路径)``，``completed`` 为已完成的
    ``(临时路径, 新路径)``。先把已落到新路径的文件移回原临时路径，
    再将所有临时路径改回原路径，避免双阶段改名中途失败造成缺失。
    """
    for temp, target in completed:
        try:
            target.rename(temp)
        except OSError:
            pass

    for original, temporary in staged:
        if temporary.exists():
            try:
                temporary.rename(original)
            except OSError:
                pass


def batch_rename(
    paths: list[str],
    pattern: str,
    start_index: int = 1,
    on_progress: Optional[ProgressCallback] = None,
    should_cancel: Optional[CancelCheck] = None,
) -> list[RenameResult]:
    """
    批量重命名文件或文件夹。

    规则：
    - ``{name}`` 为原文件名（文件不含扩展名，文件夹使用完整名称）；
    - ``{index}`` 为从 ``start_index`` 开始的序号；
    - 文件始终保留原扩展名；
    - 只允许在原目录内改名，不支持借助模板移动路径；
    - 目标已存在时拒绝执行，绝不覆盖文件。

    Returns:
        实际发生变化的 :class:`RenameResult` 列表；未变化条目不会返回。
    """
    _validate_pattern(pattern)
    if not paths:
        raise FileOpError("请先勾选要重命名的文件。")
    if start_index < 0:
        raise FileOpError("起始序号不能为负数。")

    sources: list[Path] = []
    seen_sources: set[str] = set()
    for raw in paths:
        source = Path(raw)
        if not source.exists():
            raise FileOpError(f"路径不存在或已被删除：{source.name}")
        key = _path_key(source)
        if key in seen_sources:
            continue
        seen_sources.add(key)
        sources.append(source)

    mappings: list[tuple[Path, Path]] = []
    changed_keys: set[str] = set()
    target_keys: set[str] = set()

    for offset, source in enumerate(sources):
        new_name = _render_name(source, pattern, start_index + offset)
        target = source.with_name(new_name)
        target_key = _path_key(target)
        if target_key in target_keys:
            raise FileOpError(f"多个条目会重命名为同一路径：{new_name}")
        target_keys.add(target_key)

        if target.exists() and target_key not in seen_sources:
            raise FileOpError(f"目标已存在，已取消重命名以避免覆盖：{new_name}")
        if str(source.absolute()) != str(target.absolute()):
            changed_keys.add(_path_key(source))
        mappings.append((source, target))

    if not any(_path_key(source) in changed_keys for source, _ in mappings):
        return []

    # 即使部分条目最终名称不变，也统一进入临时名：
    # 这样 A→B、B→C 这类同批目标依赖不会在改名前被覆盖。
    staged: list[tuple[Path, Path]] = []
    completed: list[tuple[Path, Path]] = []
    results: list[RenameResult] = []
    total = len(mappings)

    try:
        for source, _ in mappings:
            check_cancel(should_cancel)
            temporary = _temporary_path(source)
            source.rename(temporary)
            staged.append((source, temporary))

        for done, ((source, target), (_, temporary)) in enumerate(
            zip(mappings, staged), start=1
        ):
            check_cancel(should_cancel)
            temporary.rename(target)
            completed.append((temporary, target))
            if _path_key(source) in changed_keys:
                results.append(RenameResult(str(source), str(target)))
            if on_progress:
                on_progress(done, total, target.name)
    except Exception as exc:
        _restore_after_failure(staged, completed)
        if isinstance(exc, TaskCanceledError):
            raise
        if isinstance(exc, FileOpError):
            raise
        if isinstance(exc, OSError):
            raise FileOpError(f"重命名失败，已尝试恢复原文件名：{exc}") from exc
        raise

    return results


def _normalize_algorithm(algorithm: str) -> str:
    normalized = algorithm.strip().lower()
    if normalized not in HASH_ALGORITHMS:
        raise FileOpError("不支持的哈希算法，请选择 SHA-256、SHA-1 或 MD5。")
    return normalized


def hash_file(
    path: str,
    algorithm: str = "sha256",
    should_cancel: Optional[CancelCheck] = None,
) -> str:
    """流式计算单个文件哈希，返回十六进制摘要。"""
    source = Path(path)
    if not source.is_file():
        raise FileOpError(f"哈希计算仅支持文件：{source.name}")

    normalized = _normalize_algorithm(algorithm)
    digest = hashlib.new(normalized)
    try:
        with source.open("rb") as handle:
            while True:
                check_cancel(should_cancel)
                chunk = handle.read(_HASH_CHUNK_SIZE)
                if not chunk:
                    break
                digest.update(chunk)
    except OSError as exc:
        raise FileOpError(f"读取文件失败：{source.name}") from exc
    return digest.hexdigest()


def hash_files(
    paths: list[str],
    algorithm: str = "sha256",
    on_progress: Optional[ProgressCallback] = None,
    should_cancel: Optional[CancelCheck] = None,
) -> list[HashResult]:
    """批量计算文件哈希；目录、失效路径和空输入会给出明确错误。"""
    normalized = _normalize_algorithm(algorithm)
    if not paths:
        raise FileOpError("请先勾选要计算哈希的文件。")

    unique: list[Path] = []
    seen: set[str] = set()
    for raw in paths:
        path = Path(raw)
        if not path.exists():
            raise FileOpError(f"路径不存在或已被删除：{path.name}")
        if not path.is_file():
            raise FileOpError(f"哈希计算仅支持文件：{path.name}")
        key = _path_key(path)
        if key not in seen:
            seen.add(key)
            unique.append(path)

    results: list[HashResult] = []
    for index, path in enumerate(unique, start=1):
        check_cancel(should_cancel)
        digest = hash_file(str(path), normalized, should_cancel)
        results.append(HashResult(str(path), normalized, digest))
        if on_progress:
            on_progress(index, len(unique), path.name)
    return results
