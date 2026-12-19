"""界面状态与文件选择逻辑。"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import TypedDict


class SelectedEntry(TypedDict):
    """界面中显示的文件或文件夹条目。"""

    path: str
    name: str
    checked: bool


@dataclass
class AppState:
    """主窗口共享状态；不依赖 Flet 控件，便于单独测试。"""

    selected: list[SelectedEntry] = field(default_factory=list)
    running: bool = False
    cancel_requested: bool = False
    output_dir: str | None = None

    def add(self, path: str, name: str) -> bool:
        """添加默认勾选的条目；已存在时不重复添加。"""
        if any(item["path"] == path for item in self.selected):
            return False
        self.selected.append({"path": path, "name": name, "checked": True})
        return True

    def remove(self, index: int) -> None:
        self.selected.pop(index)

    def clear(self) -> None:
        self.selected.clear()

    def alive_entries(self) -> list[SelectedEntry]:
        """返回磁盘上仍存在的条目。"""
        return [item for item in self.selected if Path(item["path"]).exists()]

    def checked_entries(self) -> list[SelectedEntry]:
        """返回勾选的条目，不过滤已失效路径。"""
        return [item for item in self.selected if item["checked"]]

    def toggle(self, index: int, value: object) -> None:
        self.selected[index]["checked"] = bool(value)

    def toggle_all(self, value: object) -> None:
        """切换所有有效条目；已失效条目保持原状态。"""
        for item in self.selected:
            if Path(item["path"]).exists():
                item["checked"] = bool(value)

    def select_all_state(self) -> bool | None:
        """返回全选框状态：全选、未选或部分选择。"""
        alive = self.alive_entries()
        if not alive:
            return False
        if all(item["checked"] for item in alive):
            return True
        if any(item["checked"] for item in alive):
            return None
        return False
