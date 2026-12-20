"""Windows 平台相关的文件定位辅助。"""

from __future__ import annotations

import os
import subprocess
from pathlib import Path


def reveal_path(path: str) -> tuple[bool, str]:
    """在资源管理器中定位文件或文件夹，错误提示只包含文件名。"""
    item = Path(path)
    if not item.exists():
        return False, f"文件已被移动或删除，无法定位：{item.name}"
    try:
        if item.is_dir():
            os.startfile(str(item))
        else:
            try:
                subprocess.run(
                    ["explorer", "/select,", str(item)],
                    check=False,
                    timeout=5,
                )
            except OSError:
                os.startfile(str(item.parent))
        return True, item.name
    except OSError as exc:
        return False, f"打开所在位置失败：{exc}"


def open_location(path: str) -> tuple[bool, str]:
    """兼容旧调用名。"""
    return reveal_path(path)
