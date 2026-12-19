"""界面后台任务到核心文件操作的编排。"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Optional

from core import archive, convert, file_ops
from core.converters import REGISTRY, ConvertResult, ProgressCallback
from core.errors import CancelCheck

from .state import SelectedEntry


def compress_selected(
    entries: list[SelectedEntry],
    output_dir: Optional[str],
    on_progress: Optional[ProgressCallback],
    should_cancel: Optional[CancelCheck],
) -> str:
    """压缩已筛选条目；输出命名与原界面一致。"""
    inputs = [entry["path"] for entry in entries]
    output_path = None
    if output_dir:
        base = Path(entries[0]["path"])
        stem = base.stem if base.is_file() else base.name
        destination = Path(output_dir)
        destination.mkdir(parents=True, exist_ok=True)
        output_path = str(destination / f"{stem}.zip")
    return archive.compress(
        inputs,
        output_path,
        on_progress=on_progress,
        should_cancel=should_cancel,
    )


def extract_archives(
    paths: list[str],
    on_progress: Optional[ProgressCallback],
    should_cancel: Optional[CancelCheck],
    on_archive_complete: Callable[[int, int, int], None],
) -> str:
    """逐个解压 ZIP / tar，并在每个归档完成后通知界面。"""
    last_extracted: Optional[str] = None
    for index, path in enumerate(paths, start=1):
        destination = str(Path(path).parent / archive.archive_base_name(path))
        if archive.is_zip(path):
            files = archive.extract(
                path, destination, on_progress=on_progress,
                should_cancel=should_cancel,
            )
        else:
            files = archive.extract_tar(
                path, destination, on_progress=on_progress,
                should_cancel=should_cancel,
            )
        last_extracted = destination
        on_archive_complete(index, len(paths), len(files))
    if last_extracted is None:
        raise archive.ArchiveError("请先选择有效的 ZIP 或 tar 压缩包。")
    return last_extracted


def run_conversion(
    key: str,
    paths: list[str],
    output_dir: Optional[str],
    on_progress: Optional[ProgressCallback],
    should_cancel: Optional[CancelCheck],
) -> ConvertResult:
    """按注册表 key 执行转换，不在界面层判断输入格式。"""
    converter = REGISTRY.get(key)
    if converter is None:
        raise convert.ConvertError("未知的转换操作。")
    return converter.run(paths, output_dir, on_progress, should_cancel)


def rename_files(paths: list[str], pattern: str, start_index: int,
                 on_progress: Optional[ProgressCallback],
                 should_cancel: Optional[CancelCheck]) -> list[file_ops.RenameResult]:
    return file_ops.batch_rename(
        paths,
        pattern,
        start_index,
        on_progress=on_progress,
        should_cancel=should_cancel,
    )


def calculate_hashes(paths: list[str], algorithm: str,
                     on_progress: Optional[ProgressCallback],
                     should_cancel: Optional[CancelCheck]) -> list[file_ops.HashResult]:
    return file_ops.hash_files(
        paths,
        algorithm,
        on_progress=on_progress,
        should_cancel=should_cancel,
    )
