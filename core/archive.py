"""
压缩 / 解压核心模块。

设计原则：
- 只依赖 Python 标准库 ``zipfile``，不引入第三方二进制，方便打包与测试。
- 与 UI 完全解耦：本模块只接收路径字符串、返回结果或抛出异常，
  界面层负责把进度回调转换成控件更新。
- 所有对外方法都抛出 :class:`ArchiveError`（中文友好提示），便于界面统一捕获。
"""

from __future__ import annotations

import tarfile
import zipfile
from pathlib import Path
from typing import Callable, Optional

from .errors import CancelCheck, check_cancel

# 进度回调签名：(已处理数量, 总数量, 当前处理项名称)
ProgressCallback = Callable[[int, int, str], None]

# ZIP 头部标识文件名采用 UTF-8 编码的标志位（0x800）
_MASK_UTF_FILENAME = 0x800

# tar 系列归档扩展名（含双后缀 .tar.gz / .tar.bz2 / .tar.xz）
_TAR_SUFFIXES = (
    ".tar", ".tar.gz", ".tgz", ".tar.bz2", ".tbz2", ".tar.xz", ".txz",
)

# 解压安全上限（防解压炸弹）：条目数量、单条目解压后大小、累计解压后总大小。
MAX_EXTRACT_ENTRIES = 10_000
MAX_EXTRACT_SINGLE_BYTES = 500 * 1024 ** 3   # 500 MB
MAX_EXTRACT_TOTAL_BYTES = 2 * 1024 ** 3      # 2 GB


class ArchiveError(Exception):
    """压缩 / 解压过程中可预期的业务错误，message 为可直接展示给用户的中文提示。"""


def human_size(num: int) -> str:
    """把字节数格式化成易读的 KB / MB 字符串。"""
    if num < 1024:
        return f"{num} B"
    for unit in ("KB", "MB", "GB"):
        num /= 1024.0
        if num < 1024:
            return f"{num:.1f} {unit}"
    return f"{num:.1f} TB"


def _check_member_limits(
    index: int, size: int, total_uncompressed: int
) -> int:
    """逐条校验解压炸弹阈值，返回累加后的累计解压大小；超限抛 :class:`ArchiveError`。"""
    if index > MAX_EXTRACT_ENTRIES:
        raise ArchiveError(
            f"压缩包条目数量超过安全上限（{MAX_EXTRACT_ENTRIES} 个），已拒绝解压。"
        )
    if size > MAX_EXTRACT_SINGLE_BYTES:
        raise ArchiveError(
            f"单个文件解压后超过安全上限"
            f"（{human_size(MAX_EXTRACT_SINGLE_BYTES)}），已拒绝解压。"
        )
    new_total = total_uncompressed + size
    if new_total > MAX_EXTRACT_TOTAL_BYTES:
        raise ArchiveError(
            f"解压后总大小超过安全上限"
            f"（{human_size(MAX_EXTRACT_TOTAL_BYTES)}），已拒绝解压。"
        )
    return new_total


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


def _collect_entries(
    inputs: list[str], exclude: Optional[Path] = None
) -> list[tuple[Path, Path]]:
    """
    把用户选择的若干文件 / 文件夹展开成待打包条目。

    Args:
        inputs: 待压缩的文件 / 文件夹路径。
        exclude: 需要排除的文件（通常是即将生成的输出压缩包自身），
            避免把旧压缩包或包自身打进新包。

    Returns:
        列表，每项为 ``(文件路径, 所属输入根路径)``。
        所属根用于计算压缩包内的归档路径：文件根就是它自身，文件夹根是该目录。
    """
    entries: list[tuple[Path, Path]] = []
    seen: set[Path] = set()
    exclude = exclude.resolve() if exclude else None

    for raw in inputs:
        root = Path(raw)
        if not root.exists():
            raise ArchiveError(f"路径不存在或已被删除：{root.name}")
        if root.is_file():
            if root not in seen and root.resolve() != exclude:
                seen.add(root)
                entries.append((root, root))
        elif root.is_dir():
            for child in root.rglob("*"):
                if child.is_file() and child not in seen:
                    if exclude and child.resolve() == exclude:
                        continue
                    seen.add(child)
                    entries.append((child, root))
        else:
            raise ArchiveError(f"不支持的路径类型：{root.name}")

    if not entries:
        raise ArchiveError("没有可压缩的文件。")
    return entries


def _arcname(file: Path, root: Path) -> str:
    """
    计算文件在压缩包内的归档路径。

    - 单个文件：包内直接使用文件名；
    - 文件夹：以文件夹名作为顶层目录，再拼接其内部相对路径，
      解压后会得到一个完整的同名文件夹，而不是内容平铺。
    """
    if root.is_file():
        return file.name
    rel = file.relative_to(root).as_posix()
    return f"{root.name}/{rel}"


def compress(
    inputs: list[str],
    output_zip: Optional[str] = None,
    on_progress: Optional[ProgressCallback] = None,
    should_cancel: Optional[CancelCheck] = None,
) -> str:
    """
    把多个文件 / 文件夹打包成一个 ZIP。

    Args:
        inputs: 待压缩的文件或文件夹路径列表。
        output_zip: 目标 zip 路径；为空时取第一个输入所在目录，以其名称命名。
        on_progress: 进度回调，可选。

    Returns:
        生成的 zip 绝对路径字符串。

    Raises:
        ArchiveError: 输入为空、路径不存在或写入失败时抛出。
    """
    if not inputs:
        raise ArchiveError("没有可压缩的文件。")

    # 确定输出 zip 路径：统一放在第一个输入的父目录（文件夹的同级），
    # 避免把输出包写进被压缩的文件夹内部而被递归扫进去。
    first = Path(inputs[0])
    if output_zip:
        zip_path = Path(output_zip)
    else:
        name = first.stem if first.is_file() else first.name
        zip_path = first.parent / f"{name}.zip"
    zip_path = _unique_path(zip_path)

    entries = _collect_entries(inputs, exclude=zip_path)

    total = len(entries)
    try:
        with zipfile.ZipFile(
            zip_path, mode="w", compression=zipfile.ZIP_DEFLATED, compresslevel=6
        ) as zf:
            for index, (file, root) in enumerate(entries, start=1):
                check_cancel(should_cancel)
                zf.write(file, arcname=_arcname(file, root))
                if on_progress:
                    on_progress(index, total, file.name)
    except OSError as exc:
        raise ArchiveError(f"写入压缩包失败：{exc}") from exc

    return str(zip_path.resolve())


def is_zip(path: str) -> bool:
    """判断路径是否为一个可打开的 zip 文件（不只看扩展名）。"""
    p = Path(path)
    if not p.is_file() or p.suffix.lower() != ".zip":
        return False
    try:
        with zipfile.ZipFile(p):
            return True
    except (zipfile.BadZipFile, OSError):
        return False


def _has_tar_suffix(name: str) -> bool:
    low = name.lower()
    return low.endswith(_TAR_SUFFIXES)


def is_tar(path: str) -> bool:
    """判断路径是否为一个可打开的 tar / tar.gz / tar.bz2 / tar.xz 归档。"""
    p = Path(path)
    if not p.is_file() or not _has_tar_suffix(p.name):
        return False
    try:
        return tarfile.is_tarfile(p)
    except OSError:
        return False


def archive_base_name(filename: str) -> str:
    """去掉归档扩展名，得到解压目录的干净名字（兼容 ``.tar.gz`` 等双后缀）。"""
    name = Path(filename).name
    low = name.lower()
    for suf in _TAR_SUFFIXES:
        if low.endswith(suf):
            return name[: -len(suf)]
    return Path(filename).stem


def _repair_non_utf8_names(zf: zipfile.ZipFile) -> None:
    """
    兜底修复旧式压缩包的中文文件名乱码。

    标准 ZIP 规定非 ASCII 文件名应置 UTF-8 标志位（0x800）；
    但部分旧工具（尤其 Windows 上）用 GBK 编码文件名且未置该标志，
    Python 默认按 cp437 解码会得到乱码。这里对未置 UTF-8 标志的条目
    尝试按 cp437 → GBK 重新解码，失败则保留原名。
    """
    for info in zf.infolist():
        if info.flag_bits & _MASK_UTF_FILENAME:
            continue  # 已是 UTF-8，无需处理
        try:
            repaired = info.filename.encode("cp437").decode("gbk")
        except (UnicodeEncodeError, UnicodeDecodeError):
            continue
        if repaired != info.filename:
            info.filename = repaired


def extract(
    zip_path: str,
    dest_dir: str,
    on_progress: Optional[ProgressCallback] = None,
    should_cancel: Optional[CancelCheck] = None,
) -> list[str]:
    """
    解压 zip 到指定目录。

    包含 Zip Slip 防护：逐条校验解压后的落点仍在目标目录内，拒绝越界路径。

    Args:
        zip_path: 压缩包路径。
        dest_dir: 解压目标目录。
        on_progress: 进度回调，可选。

    Returns:
        解压出的文件绝对路径列表。
    """
    src = Path(zip_path)
    if not src.is_file():
        raise ArchiveError(f"压缩包不存在或已被删除：{src.name}")
    try:
        zf = zipfile.ZipFile(src)
    except zipfile.BadZipFile as exc:
        raise ArchiveError("文件不是有效的 ZIP 压缩包，可能已损坏。") from exc

    dest = Path(dest_dir).resolve()
    dest.mkdir(parents=True, exist_ok=True)

    _repair_non_utf8_names(zf)

    extracted: list[str] = []
    members = zf.infolist()
    total = len(members)
    if total > MAX_EXTRACT_ENTRIES:
        raise ArchiveError(
            f"压缩包条目数量超过安全上限（{MAX_EXTRACT_ENTRIES} 个），已拒绝解压。"
        )
    total_uncompressed = 0

    try:
        for index, member in enumerate(members, start=1):
            check_cancel(should_cancel)
            # 解压炸弹防护：条目数 / 单文件大小 / 累计总大小逐条校验
            total_uncompressed = _check_member_limits(
                index, member.file_size, total_uncompressed
            )
            # Zip Slip 防护：解析成员落点并确认位于 dest 之内
            member_path = (dest / member.filename).resolve()
            try:
                member_path.relative_to(dest)
            except ValueError as exc:
                raise ArchiveError(
                    f"压缩包包含越界路径，已拒绝解压：{member.filename}"
                ) from exc
            zf.extract(member, dest)
            if not member.is_dir():
                extracted.append(str(member_path))
            if on_progress:
                on_progress(index, total, member.filename)
    except zipfile.BadZipFile as exc:
        raise ArchiveError("压缩包已损坏，解压中断。") from exc
    except OSError as exc:
        raise ArchiveError(f"解压写入失败：{exc}") from exc
    finally:
        zf.close()

    return extracted


def extract_tar(
    tar_path: str,
    dest_dir: str,
    on_progress: Optional[ProgressCallback] = None,
    should_cancel: Optional[CancelCheck] = None,
) -> list[str]:
    """
    解压 tar / tar.gz / tar.bz2 / tar.xz 归档到指定目录。

    同样包含越界路径防护：逐条校验解压落点仍在目标目录内，拒绝 ``..`` 等逃逸路径。

    Args:
        tar_path: 归档路径。
        dest_dir: 解压目标目录。
        on_progress: 进度回调，可选。

    Returns:
        解压出的文件绝对路径列表。
    """
    src = Path(tar_path)
    if not src.is_file():
        raise ArchiveError(f"压缩包不存在或已被删除：{src.name}")
    try:
        tf = tarfile.open(src, mode="r:*")
    except (tarfile.ReadError, OSError, EOFError) as exc:
        raise ArchiveError("文件不是有效的压缩归档，可能已损坏。") from exc

    dest = Path(dest_dir).resolve()
    dest.mkdir(parents=True, exist_ok=True)

    extracted: list[str] = []
    members = tf.getmembers()
    total = len(members)
    if total > MAX_EXTRACT_ENTRIES:
        raise ArchiveError(
            f"压缩包条目数量超过安全上限（{MAX_EXTRACT_ENTRIES} 个），已拒绝解压。"
        )
    total_uncompressed = 0

    try:
        for index, member in enumerate(members, start=1):
            check_cancel(should_cancel)
            # 解压炸弹防护：条目数 / 单文件大小 / 累计总大小逐条校验
            total_uncompressed = _check_member_limits(
                index, member.size, total_uncompressed
            )
            # 越界防护：解析成员落点并确认位于 dest 之内
            member_path = (dest / member.name).resolve()
            try:
                member_path.relative_to(dest)
            except ValueError as exc:
                raise ArchiveError(
                    f"压缩包包含越界路径，已拒绝解压：{member.name}"
                ) from exc
            tf.extract(member, dest, filter="data")
            if not member.isdir():
                extracted.append(str(member_path))
            if on_progress:
                on_progress(index, total, member.name)
    except tarfile.ReadError as exc:
        raise ArchiveError("压缩包已损坏，解压中断。") from exc
    except OSError as exc:
        raise ArchiveError(f"解压写入失败：{exc}") from exc
    finally:
        tf.close()

    return extracted
