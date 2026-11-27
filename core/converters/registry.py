"""
转换器注册表：统一收集、归类与查询已注册的 :class:`Converter`。

界面层通过 :meth:`Registry.options_for` 拿到"当前选中文件可用的转换器列表"，
不再自己判断文件类型、不再硬编码格式分支。
"""

from __future__ import annotations

from typing import Optional

from .base import Converter

# 选项状态码（界面层据此翻译成中文提示）：
# - empty       未选择文件
# - unsupported 含注册表不认识的文件
# - mixed       混选了多个类别，需分开
# - ok          有可用转换器
Status = str


class Registry:
    """线程外使用的转换器注册表（界面初始化时一次性注册完成）。"""

    def __init__(self) -> None:
        self._items: list[Converter] = []

    def register(self, converter: Converter) -> None:
        """注册一个转换器条目。"""
        self._items.append(converter)

    def all(self) -> list[Converter]:
        """返回全部已注册条目（副本）。"""
        return list(self._items)

    def get(self, key: str) -> Optional[Converter]:
        """按 :attr:`Converter.key` 反查条目，找不到返回 ``None``。"""
        return next((c for c in self._items if c.key == key), None)

    def categories_of(self, path: str) -> list[str]:
        """返回某路径能匹配到的所有类别（同一类别可能对应多个转换器）。"""
        return [c.category for c in self._items if c.match(path)]

    def group(self, paths: list[str]) -> tuple[dict[str, list[str]], list[str]]:
        """
        把路径按类别分组。

        Returns:
            ``(分组字典 {类别: 路径列表}, 无法识别的路径列表)``。
        """
        groups: dict[str, list[str]] = {}
        unknown: list[str] = []
        for p in paths:
            cats = self.categories_of(p)
            if not cats:
                unknown.append(p)
            else:
                groups.setdefault(cats[0], []).append(p)
        return groups, unknown

    def options_for(self, paths: list[str]) -> tuple[list[Converter], Status]:
        """
        根据选中路径计算当前可用的转换器。

        Returns:
            ``(可用转换器列表, 状态码)``；状态非 ``"ok"`` 时列表为空。
        """
        if not paths:
            return [], "empty"

        groups, unknown = self.group(paths)
        if unknown:
            return [], "unsupported"

        cats = list(groups.keys())
        if len(cats) > 1:
            return [], "mixed"

        category = cats[0]
        converters = [
            c for c in self._items if c.category == category and c.available()
        ]
        return converters, "ok"


#: 全局注册表，界面与内置转换器共用这一份。
REGISTRY = Registry()
