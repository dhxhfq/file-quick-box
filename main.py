"""
FileQuickBox - 桌面端轻量文件快捷工具。
Copyright (C) 2026 Deng
SPDX-License-Identifier: AGPL-3.0

功能范围：
- 选择多个文件 / 文件夹，打包为 ZIP；选择 ZIP 解压到同级同名文件夹；
- 图片格式互转、多图合并 PDF、PDF 逐页转图片；
- 文本 / Markdown ↔ Word、PDF 提取文字 / Markdown / JSON；
- PDF 合并 / 拆分 / 旋转；CSV / XLSX / JSON 表格互转；Markdown / Word → HTML；
- 转换能力由 ``core.converters`` 注册表统一调度，新增格式无需改动本界面；
- 子线程处理，界面不卡死；实时进度与友好的成功 / 失败提示；
- 已失效（被删除 / 移动）的条目会被标记并在操作时跳过，可定位所在目录。

技术栈：Python + Flet 0.28（命令式 API）。
核心逻辑在 ``core.archive`` / ``core.convert`` / ``core.pdf_ops`` / ``core.data_ops``，
转换调度在 ``core.converters``，均与界面解耦、可单独测试。
"""

from __future__ import annotations

import os
import subprocess
from pathlib import Path
from typing import Optional

import flet as ft

from core import archive, convert
from core.converters import REGISTRY

# ---------- 版权与协议信息（GNU AGPL-3.0）----------
# 发布到 GitHub 后把 SOURCE_URL 填成仓库地址，便于按 AGPL-3.0 向分发对象提供对应源码；
# 留空时，弹窗会提示源码随项目仓库 / 随附 LICENSE 提供。
AUTHOR = "Deng"
COPYRIGHT_YEAR = 2026
SOURCE_URL = ""
LICENSE_NAME = "GNU AGPL-3.0"


def _format_entry(path: str) -> str:
    """在列表里展示的条目副标题：文件显示大小，文件夹显示「文件夹」。"""
    p = Path(path)
    if p.is_dir():
        return "文件夹"
    try:
        return archive.human_size(p.stat().st_size)
    except OSError:
        return ""


def reveal_path(path: str) -> tuple[bool, str]:
    """
    在资源管理器中定位指定文件 / 文件夹。

    - 文件夹：直接打开；
    - 文件：优先打开所在文件夹并选中该文件，调不起来时退回打开父目录；
    - 路径不存在或系统调用失败时返回 ``(False, 中文提示)``，由界面层提示。

    Returns:
        ``(是否成功, 说明信息)``。
    """
    p = Path(path)
    if not p.exists():
        return False, f"文件已被移动或删除，无法定位：{p.name}"
    try:
        if p.is_dir():
            os.startfile(str(p))
        else:
            try:
                # /select, 让资源管理器打开所在文件夹并选中该文件；
                # explorer 即使成功也常返回非零退出码，因此不用 check=True。
                subprocess.run(
                    ["explorer", "/select,", str(p)], check=False, timeout=5
                )
            except OSError:
                # /select 调不起来（异常/特殊路径）时，退回直接打开父目录。
                os.startfile(str(p.parent))
        return True, p.name
    except OSError as exc:
        return False, f"打开所在位置失败：{exc}"


# 兼容旧调用名：列表条目定位复用同一套逻辑。
def open_location(path: str) -> tuple[bool, str]:
    return reveal_path(path)


def main(page: ft.Page):
    # ---------- 窗口基础配置 ----------
    page.title = "FileQuickBox"
    page.window.width = 460
    page.window.height = 680
    page.theme_mode = ft.ThemeMode.LIGHT
    page.padding = 16
    page.spacing = 12
    page.scroll = ft.ScrollMode.AUTO

    # ---------- 界面状态 ----------
    # 已选条目：[{"path": str, "name": str, "checked": bool}]
    # checked 表示该条目是否参与本次压缩 / 转换；新加入的条目默认勾选。
    selected: list[dict[str, object]] = []
    busy = {"running": False}  # 用 dict 便于在闭包里修改
    # 输出目录：None 表示默认（源文件同级，由底层自动命名/建子目录）。
    output_dir: dict[str, Optional[str]] = {"path": None}

    # ---------- 控件定义 ----------
    title_text = ft.Text("FileQuickBox", size=20, weight=ft.FontWeight.BOLD)
    top_switch = ft.Switch(
        label="窗口置顶",
        value=False,
        on_change=lambda e: setattr(page.window, "always_on_top", e.control.value),
    )

    # ---------- 关于 / 协议弹窗（AGPL-3.0 法律声明）----------
    # 注意：Flet 0.28 的 ``page.dialog`` 赋值是“只追加、不去重”，重复赋值会把同一
    # 弹窗重复挂载进控件树，导致出现空白、关不掉的残留层。因此弹窗只构造一次实例，
    # 打开 / 关闭统一走 ``page.open`` / ``page.close``（内部自带去重判断）。
    source_line = (
        f"源码仓库：{SOURCE_URL}" if SOURCE_URL
        else "完整源码见本项目仓库；协议全文见随附 LICENSE 文件。"
    )

    def _close_about(_):
        page.close(about_dialog)

    about_dialog = ft.AlertDialog(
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
                    "第三方许可：Pillow / openpyxl / python-docx 为 MIT；pypdf / mammoth / "
                    "markdown 为 BSD；PyMuPDF 采用 AGPL-3.0 条款。",
                    size=11,
                    color=ft.Colors.OUTLINE,
                ),
            ],
            tight=True,
            spacing=10,
        ),
        actions=[ft.TextButton("关闭", on_click=_close_about)],
    )

    def _open_about(_):
        if about_dialog.open:
            return  # 防连击：弹窗已打开，不再重复挂载
        page.open(about_dialog)

    about_btn = ft.IconButton(
        ft.Icons.INFO_OUTLINE, tooltip="关于 / 协议", on_click=_open_about,
    )

    hint_text = ft.Text(
        "点击下方按钮选择文件或文件夹，支持多选",
        size=13,
        color=ft.Colors.OUTLINE,
        text_align=ft.TextAlign.CENTER,
    )

    file_list = ft.ListView(expand=True, spacing=6, auto_scroll=True)
    select_all_cb = ft.Checkbox(
        tristate=True, value=False, on_change=lambda e: _toggle_all(e.control.value),
        tooltip="全选 / 取消全选",
    )
    count_text = ft.Text("", size=12, color=ft.Colors.OUTLINE)

    status_text = ft.Text("", size=13)
    progress = ft.ProgressBar(value=0, visible=False, expand=1)

    def _alive_entries() -> list[dict[str, object]]:
        """列表中仍存在于磁盘上的条目（不区分是否勾选）。"""
        return [s for s in selected if Path(str(s["path"])).exists()]

    def _select_all_state():
        """全选框状态：全勾 True、全不勾 False、部分勾选 None（半选）。"""
        alive = _alive_entries()
        if not alive:
            return False
        if all(s["checked"] for s in alive):
            return True
        if any(s["checked"] for s in alive):
            return None
        return False

    def _refresh_list() -> None:
        """根据 selected 重建文件列表控件，每行带勾选框，并实时标记已失效条目。"""
        file_list.controls.clear()
        total = len(selected)
        checked_n = sum(1 for s in selected if s["checked"])
        count_text.value = f"已选内容（{checked_n}/{total}）" if total else "已选内容"
        select_all_cb.value = _select_all_state()

        if not selected:
            file_list.controls.append(
                ft.Text("暂未选择文件", color=ft.Colors.OUTLINE, size=13)
            )
        else:
            for idx, item in enumerate(selected):
                path = str(item["path"])
                exists = Path(path).exists()
                if exists:
                    icon = (
                        ft.Icons.FOLDER
                        if Path(path).is_dir()
                        else ft.Icons.DESCRIPTION_OUTLINED
                    )
                    icon_color = ft.Colors.PRIMARY
                    subtitle = _format_entry(path)
                else:
                    icon = ft.Icons.WARNING_AMBER
                    icon_color = ft.Colors.ORANGE
                    subtitle = "文件已被移动或删除"

                file_list.controls.append(
                    ft.Row(
                        controls=[
                            ft.Checkbox(
                                value=bool(item["checked"]),
                                disabled=not exists,
                                on_change=lambda e, i=idx: _toggle_item(i, e.control.value),
                            ),
                            ft.Icon(icon, size=18, color=icon_color),
                            ft.Column(
                                controls=[
                                    ft.Text(
                                        str(item["name"]),
                                        size=13,
                                        max_lines=1,
                                        overflow=ft.TextOverflow.ELLIPSIS,
                                        color=None if exists else ft.Colors.OUTLINE,
                                    ),
                                    ft.Text(
                                        subtitle, size=11,
                                        color=icon_color if not exists else ft.Colors.OUTLINE,
                                    ),
                                ],
                                expand=1,
                                spacing=0,
                            ),
                            ft.IconButton(
                                icon=ft.Icons.LOCATION_ON_OUTLINED,
                                icon_size=16,
                                tooltip="打开所在文件夹",
                                on_click=lambda e, i=idx: _locate_item(i),
                            ),
                            ft.IconButton(
                                icon=ft.Icons.CLOSE,
                                icon_size=16,
                                tooltip="移除",
                                on_click=lambda e, i=idx: _remove_item(i),
                            ),
                        ],
                        spacing=6,
                    )
                )
        _refresh_convert_options()
        page.update()

    def _toggle_item(idx: int, value: object) -> None:
        """勾选 / 取消单个条目，联动全选框与可用转换选项。"""
        if busy["running"]:
            return
        selected[idx]["checked"] = bool(value)
        select_all_cb.value = _select_all_state()
        _refresh_convert_options()
        page.update()

    def _toggle_all(value: object) -> None:
        """全选 / 取消全选所有仍存在的条目；失效条目保持禁用不参与。"""
        if busy["running"]:
            return
        for s in selected:
            if Path(str(s["path"])).exists():
                s["checked"] = bool(value)
        _refresh_list()

    def _remove_item(idx: int) -> None:
        if busy["running"]:
            return
        selected.pop(idx)
        _refresh_list()

    def _set_status(message: str, color: str = ft.Colors.ON_SURFACE) -> None:
        status_text.value = message
        status_text.color = color
        page.update()

    def _locate_item(idx: int) -> None:
        ok, msg = open_location(str(selected[idx]["path"]))
        if ok:
            _set_status(f"已在资源管理器中定位：{msg}", ft.Colors.GREEN)
        else:
            _set_status(msg, ft.Colors.RED)

    def _refresh_convert_options() -> None:
        """由注册表根据当前勾选且存在的文件类型，动态生成可用转换目标；不支持的组合禁用并提示。"""
        alive = [
            str(s["path"]) for s in selected
            if s["checked"] and Path(str(s["path"])).exists()
        ]
        converters, status = REGISTRY.options_for(alive)

        options: list[ft.dropdown.Option] = []
        usable = False

        if status == "empty":
            options = [ft.dropdown.Option("", "请先勾选文件", disabled=True)]
        elif status == "unsupported":
            options = [ft.dropdown.Option("", "含暂不支持转换的文件", disabled=True)]
        elif status == "mixed":
            options = [ft.dropdown.Option("", "不同类型的文件请分开选择", disabled=True)]
        elif converters:
            options = [ft.dropdown.Option(c.key, c.label) for c in converters]
            usable = True
        else:
            options = [ft.dropdown.Option("", "当前缺少可用的转换依赖", disabled=True)]

        target_dropdown.options = options
        target_dropdown.value = options[0].key if usable else None
        convert_btn.disabled = not usable or busy["running"]
        target_dropdown.disabled = not usable or busy["running"]

    # ---------- 文件选择回调 ----------
    def on_files_picked(e: ft.FilePickerResultEvent):
        if busy["running"]:
            return
        if e.files:
            for f in e.files:
                if not any(s["path"] == f.path for s in selected):
                    selected.append({"path": f.path, "name": f.name, "checked": True})
            _refresh_list()

    def on_dir_picked(e: ft.FilePickerResultEvent):
        if busy["running"]:
            return
        if e.path:
            if not any(s["path"] == e.path for s in selected):
                selected.append({"path": e.path, "name": Path(e.path).name, "checked": True})
            _refresh_list()

    def on_out_dir_picked(e: ft.FilePickerResultEvent):
        if busy["running"]:
            return
        if e.path:
            output_dir["path"] = e.path
            _refresh_out_dir()

    def _clear_out_dir(_):
        output_dir["path"] = None
        _refresh_out_dir()

    def _refresh_out_dir() -> None:
        """刷新输出目录提示文字与“恢复默认”按钮的可见性。"""
        p = output_dir["path"]
        if p:
            out_dir_text.value = p
            out_dir_text.color = ft.Colors.ON_SURFACE
            out_clear_btn.visible = True
        else:
            out_dir_text.value = "默认：源文件同级目录（自动命名）"
            out_dir_text.color = ft.Colors.OUTLINE
            out_clear_btn.visible = False
        page.update()

    files_picker = ft.FilePicker(on_result=on_files_picked)
    dir_picker = ft.FilePicker(on_result=on_dir_picked)
    out_dir_picker = ft.FilePicker(on_result=on_out_dir_picked)
    page.overlay.append(files_picker)
    page.overlay.append(dir_picker)
    page.overlay.append(out_dir_picker)

    # ---------- 业务处理（子线程执行，避免界面卡死） ----------
    def _update_progress(done: int, total: int, name: str) -> None:
        progress.value = done / total if total else 0
        status_text.value = f"正在处理 {done}/{total}：{name}"
        page.update()

    def _guard_existing() -> list[dict[str, object]]:
        """操作前只取「勾选且仍存在」的条目；未勾选或全部失效时抛出业务错误。"""
        checked = [s for s in selected if s["checked"]]
        if not checked:
            raise archive.ArchiveError("请先勾选要处理的文件。")
        alive = [s for s in checked if Path(str(s["path"])).exists()]
        missing = [s for s in checked if not Path(str(s["path"])).exists()]
        if missing:
            _set_status(
                f"已跳过 {len(missing)} 个已不存在的文件", ft.Colors.ORANGE
            )
        if not alive:
            raise archive.ArchiveError("勾选的文件均已不存在，请重新选择。")
        return alive

    def _run_compress():
        busy["running"] = True
        _set_buttons_enabled(False)
        progress.visible = True
        progress.value = 0
        try:
            alive = _guard_existing()
            inputs = [str(s["path"]) for s in alive]
            out_zip = None
            if output_dir["path"]:
                base = Path(str(alive[0]["path"]))
                stem = base.stem if base.is_file() else base.name
                out_dir = Path(output_dir["path"])
                out_dir.mkdir(parents=True, exist_ok=True)
                out_zip = str(out_dir / f"{stem}.zip")
            zip_path = archive.compress(inputs, out_zip, on_progress=_update_progress)
            progress.value = 1
            _set_status(f"✔ 压缩完成：{zip_path}", ft.Colors.GREEN)
            last_output.value = zip_path
            last_output.visible = True
            open_btn.visible = True
        except archive.ArchiveError as exc:
            _set_status(f"✘ {exc}", ft.Colors.RED)
        except Exception as exc:  # 兜底，避免线程内异常静默
            _set_status(f"✘ 未知错误：{exc}", ft.Colors.RED)
        finally:
            busy["running"] = False
            _set_buttons_enabled(True)
            progress.visible = False
            page.update()

    def _run_extract():
        busy["running"] = True
        _set_buttons_enabled(False)
        progress.visible = True
        progress.value = 0
        try:
            alive = _guard_existing()
            archives = [
                str(s["path"]) for s in alive
                if archive.is_zip(str(s["path"])) or archive.is_tar(str(s["path"]))
            ]
            if not archives:
                raise archive.ArchiveError("请先选择有效的 ZIP 或 tar 压缩包。")
            last_extracted: Optional[str] = None
            for idx, ap in enumerate(archives, start=1):
                dest = str(Path(ap).parent / archive.archive_base_name(ap))
                if archive.is_zip(ap):
                    files = archive.extract(ap, dest, on_progress=_update_progress)
                else:
                    files = archive.extract_tar(ap, dest, on_progress=_update_progress)
                last_extracted = dest
                status_text.value = f"已解压 {idx}/{len(archives)}：{len(files)} 个文件"
                page.update()
            progress.value = 1
            _set_status(f"✔ 解压完成：{last_extracted}", ft.Colors.GREEN)
            last_output.value = last_extracted
            last_output.visible = True
            open_btn.visible = True
        except archive.ArchiveError as exc:
            _set_status(f"✘ {exc}", ft.Colors.RED)
        except Exception as exc:
            _set_status(f"✘ 未知错误：{exc}", ft.Colors.RED)
        finally:
            busy["running"] = False
            _set_buttons_enabled(True)
            progress.visible = False
            page.update()

    def _run_convert():
        busy["running"] = True
        _set_buttons_enabled(False)
        progress.visible = True
        progress.value = 0
        try:
            alive = _guard_existing()
            action = target_dropdown.value
            if not action:
                raise convert.ConvertError("请先选择要转换的目标格式。")

            converter = REGISTRY.get(action)
            if converter is None:
                raise convert.ConvertError("未知的转换操作。")

            paths = [str(s["path"]) for s in alive]
            result = converter.run(paths, output_dir["path"], _update_progress)

            progress.value = 1
            last_output.value = result.open_target
            _set_status(result.summary, ft.Colors.GREEN)
            last_output.visible = True
            open_btn.visible = True
        except convert.ConvertError as exc:
            _set_status(f"✘ {exc}", ft.Colors.RED)
        except archive.ArchiveError as exc:
            _set_status(f"✘ {exc}", ft.Colors.RED)
        except Exception as exc:  # 兜底，避免线程内异常静默
            _set_status(f"✘ 未知错误：{exc}", ft.Colors.RED)
        finally:
            busy["running"] = False
            _set_buttons_enabled(True)
            _refresh_convert_options()
            progress.visible = False
            page.update()

    def _set_buttons_enabled(enabled: bool) -> None:
        compress_btn.disabled = not enabled
        extract_btn.disabled = not enabled
        pick_files_btn.disabled = not enabled
        pick_dir_btn.disabled = not enabled
        clear_btn.disabled = not enabled
        convert_btn.disabled = not enabled
        target_dropdown.disabled = not enabled
        out_pick_btn.disabled = not enabled
        out_clear_btn.disabled = not enabled

    def open_output_folder(_):
        if not last_output.value:
            return
        ok, msg = reveal_path(last_output.value)
        if not ok:
            _set_status(msg, ft.Colors.RED)

    # ---------- 按钮 ----------
    pick_files_btn = ft.OutlinedButton(
        "选择文件",
        icon=ft.Icons.UPLOAD_FILE,
        on_click=lambda _: files_picker.pick_files(allow_multiple=True),
    )
    pick_dir_btn = ft.OutlinedButton(
        "选择文件夹",
        icon=ft.Icons.FOLDER_OPEN,
        on_click=lambda _: dir_picker.get_directory_path(),
    )
    clear_btn = ft.TextButton("清空列表", on_click=lambda _: _remove_all())

    out_dir_text = ft.Text(
        "默认：源文件同级目录（自动命名）", size=12, expand=1,
        color=ft.Colors.OUTLINE, max_lines=1, overflow=ft.TextOverflow.ELLIPSIS,
    )
    out_pick_btn = ft.OutlinedButton(
        "更改目录", icon=ft.Icons.FOLDER_OPEN,
        on_click=lambda _: out_dir_picker.get_directory_path(),
    )
    out_clear_btn = ft.TextButton("恢复默认", on_click=_clear_out_dir, visible=False)

    compress_btn = ft.FilledButton(
        "压缩为 ZIP",
        icon=ft.Icons.ARCHIVE_OUTLINED,
        expand=1,
        on_click=lambda _: page.run_thread(_run_compress),
    )
    extract_btn = ft.OutlinedButton(
        "解压 ZIP",
        icon=ft.Icons.UNARCHIVE_OUTLINED,
        expand=1,
        on_click=lambda _: page.run_thread(_run_extract),
    )

    target_dropdown = ft.Dropdown(
        label="转换目标",
        hint_content="选择图片、PDF、文本或 Word 后可选格式",
        options=[],
        expand=1,
        disabled=True,
    )
    convert_btn = ft.FilledButton(
        "开始转换",
        icon=ft.Icons.SWAP_HORIZ,
        disabled=True,
        on_click=lambda _: page.run_thread(_run_convert),
    )

    last_output = ft.Text("", size=12, color=ft.Colors.OUTLINE, visible=False,
                          selectable=True, max_lines=2, overflow=ft.TextOverflow.ELLIPSIS)
    open_btn = ft.TextButton(
        "打开所在文件夹", icon=ft.Icons.FOLDER_OPEN, visible=False,
        on_click=open_output_folder,
    )

    def _remove_all():
        if busy["running"]:
            return
        selected.clear()
        last_output.visible = False
        open_btn.visible = False
        _set_status("")
        _refresh_list()

    # ---------- 组装页面 ----------
    drop_zone = ft.Container(
        content=ft.Column(
            controls=[hint_text, ft.Row(
                controls=[pick_files_btn, pick_dir_btn],
                alignment=ft.MainAxisAlignment.CENTER,
                spacing=10,
            )],
            horizontal_alignment=ft.CrossAxisAlignment.CENTER,
            spacing=12,
        ),
        border=ft.border.all(1, ft.Colors.OUTLINE_VARIANT),
        border_radius=12,
        padding=20,
        bgcolor=ft.Colors.SURFACE,
    )

    page.add(
        ft.Row(
            controls=[
                ft.Row(controls=[title_text, about_btn], spacing=8),
                top_switch,
            ],
            alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
        ),
        drop_zone,
        ft.Row(controls=[
            ft.Icon(ft.Icons.FOLDER_OUTLINED, size=18, color=ft.Colors.OUTLINE),
            out_dir_text, out_pick_btn, out_clear_btn,
        ], spacing=8, vertical_alignment=ft.CrossAxisAlignment.CENTER),
        ft.Row(controls=[
            ft.Row(controls=[select_all_cb, count_text], spacing=8,
                   vertical_alignment=ft.CrossAxisAlignment.CENTER),
            clear_btn,
        ], alignment=ft.MainAxisAlignment.SPACE_BETWEEN),
        ft.Container(content=file_list, expand=1,
                     border=ft.border.all(1, ft.Colors.OUTLINE_VARIANT),
                     border_radius=12, padding=8),
        ft.Row(controls=[compress_btn, extract_btn], spacing=10),
        ft.Text("格式转换", size=14, weight=ft.FontWeight.W_600),
        ft.Row(controls=[target_dropdown, convert_btn], spacing=10),
        progress,
        status_text,
        ft.Row(controls=[last_output, open_btn], spacing=8,
               alignment=ft.MainAxisAlignment.SPACE_BETWEEN),
    )

    _refresh_list()


if __name__ == "__main__":
    ft.app(target=main)
