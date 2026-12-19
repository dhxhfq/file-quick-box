"""FileQuickBox 程序入口。"""

from __future__ import annotations

import flet as ft

from ui.app import main, open_location, reveal_path


if __name__ == "__main__":
    ft.app(target=main)
