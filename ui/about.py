"""关于窗口与软件许可信息。"""

from __future__ import annotations

import flet as ft


AUTHOR = "dhxhfq"
COPYRIGHT_YEAR = 2026
SOURCE_URL = "https://github.com/dhxhfq/file-quick-box"
LICENSE_NAME = "GNU AGPL-3.0"


def build_about_dialog(page: ft.Page) -> tuple[ft.AlertDialog, ft.IconButton]:
    """构造关于 / 协议弹窗及其入口按钮。"""
    source_line = (
        f"源码仓库：{SOURCE_URL}" if SOURCE_URL
        else "完整源码见本项目仓库；协议全文见随附 LICENSE 文件。"
    )

    def close_dialog(_):
        page.close(dialog)

    dialog = ft.AlertDialog(
        modal=True,
        scrollable=True,
        title=ft.Text("关于 FileQuickBox"),
        content=ft.Column(
            controls=[
                ft.Text(f"Copyright (C) {COPYRIGHT_YEAR} {AUTHOR}", size=13),
                ft.Text(
                    f"本程序依据 {LICENSE_NAME} 发布：可自由使用、修改与再分发，"
                    "但衍生作品须保持同一协议开源，不得闭源商用。",
                    size=12,
                ),
                ft.Text(
                    "本程序按“现状”提供，不提供任何明示或暗示的担保，包括但不限于"
                    "适销性与特定用途适用性的保证。",
                    size=12,
                    color=ft.Colors.OUTLINE,
                ),
                ft.Text(source_line, size=12, selectable=True),
                ft.Text(
                    "第三方许可：Flet 为 Apache-2.0；Pillow / openpyxl / python-docx 等为 MIT；"
                    "pypdf / mammoth / markdown 为 BSD；PyMuPDF 采用 AGPL-3.0 条款；"
                    "certifi 为 MPL-2.0（兼容 AGPL-3.0）。",
                    size=11,
                    color=ft.Colors.OUTLINE,
                ),
            ],
            tight=True,
            spacing=10,
        ),
        actions=[ft.TextButton("关闭", on_click=close_dialog)],
    )

    button = ft.IconButton(
        ft.Icons.INFO_OUTLINE, tooltip="关于 / 协议",
        on_click=lambda _: page.open(dialog) if not dialog.open else None,
    )
    return dialog, button
