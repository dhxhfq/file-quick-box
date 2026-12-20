"""界面层的纯协调函数，避免把注册表判断散落在页面闭包中。"""

from __future__ import annotations

from pathlib import Path

import flet as ft

from core.converters import Registry


def conversion_options(
    registry: Registry,
    paths: list[str],
    running: bool,
) -> tuple[list[ft.dropdown.Option], bool]:
    """把注册表状态翻译成下拉选项和按钮是否可用。"""
    converters, status = registry.options_for(paths)
    if status == "empty":
        return [ft.dropdown.Option("", "请先勾选文件", disabled=True)], False
    if status == "unsupported":
        return [ft.dropdown.Option("", "含暂不支持转换的文件", disabled=True)], False
    if status == "mixed":
        return [ft.dropdown.Option("", "不同类型的文件请分开选择", disabled=True)], False
    if not converters:
        return [ft.dropdown.Option("", "当前缺少可用的转换依赖", disabled=True)], False

    options = [ft.dropdown.Option(c.key, c.display_label) for c in converters]
    return options, not running


def alive_checked_paths(selected: list[dict[str, object]]) -> list[str]:
    """提取当前勾选且仍存在的路径，供转换器和归档任务共用。"""
    return [
        str(item["path"])
        for item in selected
        if bool(item["checked"]) and Path(str(item["path"])).exists()
    ]
