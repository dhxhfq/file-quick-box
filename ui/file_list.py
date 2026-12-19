"""主窗口文件列表视图。"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import flet as ft

from core import archive
from .state import AppState


class FileListView:
    """把文件选择状态呈现为可勾选、可定位的 Flet 列表。"""

    def __init__(
        self,
        page: ft.Page,
        state: AppState,
        is_busy: Callable[[], bool],
        on_locate: Callable[[int], None],
        on_change: Callable[[], None],
    ) -> None:
        self.page = page
        self.state = state
        self.is_busy = is_busy
        self.on_locate = on_locate
        self.on_change = on_change
        self.list = ft.ListView(expand=True, spacing=6, auto_scroll=True)
        self.select_all = ft.Checkbox(
            tristate=True,
            value=False,
            on_change=lambda e: self._toggle_all(e.control.value),
            tooltip="全选 / 取消全选",
        )
        self.count = ft.Text("", size=12, color=ft.Colors.OUTLINE)

    def _toggle_item(self, index: int, value: object) -> None:
        if self.is_busy():
            return
        self.state.toggle(index, value)
        self.select_all.value = self.state.select_all_state()
        self.on_change()
        self.page.update()

    def _toggle_all(self, value: object) -> None:
        if self.is_busy():
            return
        self.state.toggle_all(value)
        self.refresh()

    def _remove_item(self, index: int) -> None:
        if self.is_busy():
            return
        self.state.remove(index)
        self.refresh()

    def refresh(self) -> None:
        """重建列表行并同步注册表转换选项。"""
        self.list.controls.clear()
        selected = self.state.selected
        total = len(selected)
        checked_n = sum(1 for item in selected if item["checked"])
        self.count.value = f"已选内容（{checked_n}/{total}）" if total else "已选内容"
        self.select_all.value = self.state.select_all_state()

        if not selected:
            self.list.controls.append(
                ft.Text("暂未选择文件", color=ft.Colors.OUTLINE, size=13)
            )
        else:
            for index, item in enumerate(selected):
                path = item["path"]
                exists = Path(path).exists()
                if exists:
                    icon = (
                        ft.Icons.FOLDER
                        if Path(path).is_dir()
                        else ft.Icons.DESCRIPTION_OUTLINED
                    )
                    icon_color = ft.Colors.PRIMARY
                    subtitle = self._format_entry(path)
                else:
                    icon = ft.Icons.WARNING_AMBER
                    icon_color = ft.Colors.ORANGE
                    subtitle = "文件已被移动或删除"

                self.list.controls.append(
                    ft.Row(
                        controls=[
                            ft.Checkbox(
                                value=bool(item["checked"]),
                                disabled=not exists,
                                on_change=lambda e, i=index: self._toggle_item(
                                    i, e.control.value
                                ),
                            ),
                            ft.Icon(icon, size=18, color=icon_color),
                            ft.Column(
                                controls=[
                                    ft.Text(
                                        item["name"],
                                        size=13,
                                        max_lines=1,
                                        overflow=ft.TextOverflow.ELLIPSIS,
                                        color=None if exists else ft.Colors.OUTLINE,
                                    ),
                                    ft.Text(
                                        subtitle,
                                        size=11,
                                        color=(
                                            icon_color
                                            if not exists
                                            else ft.Colors.OUTLINE
                                        ),
                                    ),
                                ],
                                expand=1,
                                spacing=0,
                            ),
                            ft.IconButton(
                                icon=ft.Icons.LOCATION_ON_OUTLINED,
                                icon_size=16,
                                tooltip="打开所在文件夹",
                                on_click=lambda e, i=index: self.on_locate(i),
                            ),
                            ft.IconButton(
                                icon=ft.Icons.CLOSE,
                                icon_size=16,
                                tooltip="移除",
                                on_click=lambda e, i=index: self._remove_item(i),
                            ),
                        ],
                        spacing=6,
                    )
                )
        self.on_change()
        self.page.update()

    @staticmethod
    def _format_entry(path: str) -> str:
        """在列表副标题显示文件大小或文件夹类型。"""
        item_path = Path(path)
        if item_path.is_dir():
            return "文件夹"
        try:
            return archive.human_size(item_path.stat().st_size)
        except OSError:
            return ""
