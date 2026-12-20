"""发布前静态合规检查；不联网、不构建、不运行应用。"""

from __future__ import annotations

import re
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent
REQUIRED_FILES = ("LICENSE", "README.md", "MATRIX.md", "requirements.txt", "main.py")
LOCKED_DEPENDENCIES = {
    "flet": "0.28.3",
    "pillow": "13.0.0",
    "pymupdf": "2.1",
    "python-docx": "1.2.0",
    "pypdf": "7.2.0",
    "openpyxl": "3.1.5",
    "markdown": "3.11.4",
    "mammoth": "1.13.0",
}
FORBIDDEN_NETWORK_IMPORTS = re.compile(
    r"^\s*(?:import|from)\s+(?:requests|urllib|httpx|socket)\b|\burlopen\s*\(",
    re.MULTILINE,
)


def check_required_files(errors: list[str]) -> None:
    for relative in REQUIRED_FILES:
        if not (ROOT / relative).is_file():
            errors.append(f"缺少必要文件：{relative}")


def check_dependencies(errors: list[str]) -> None:
    requirements = (ROOT / "requirements.txt").read_text(encoding="utf-8")
    for name, version in LOCKED_DEPENDENCIES.items():
        pattern = rf"^\s*{re.escape(name)}=={re.escape(version)}\s*(?:#.*)?$"
        if not re.search(pattern, requirements, re.IGNORECASE | re.MULTILINE):
            errors.append(f"依赖未按锁定版本声明：{name}=={version}")


def check_license_and_offline(errors: list[str]) -> None:
    license_text = (ROOT / "LICENSE").read_text(encoding="utf-8", errors="replace")
    readme = (ROOT / "README.md").read_text(encoding="utf-8", errors="replace")
    matrix = (ROOT / "MATRIX.md").read_text(encoding="utf-8", errors="replace")
    if "GNU AGPL" not in license_text and "AGPL-3.0" not in license_text:
        errors.append("LICENSE 未发现 AGPL-3.0 标识")
    if "AGPL-3.0" not in readme or "AGPL-3.0" not in matrix:
        errors.append("README.md / MATRIX.md 未完整说明 AGPL-3.0")

    for relative in ("core", "ui", "main.py"):
        paths = [ROOT / relative] if (ROOT / relative).is_file() else (ROOT / relative).rglob("*.py")
        for path in paths:
            if path.is_file():
                text = path.read_text(encoding="utf-8", errors="replace")
                if FORBIDDEN_NETWORK_IMPORTS.search(text):
                    errors.append(f"发现网络调用痕迹：{path.relative_to(ROOT)}")


def main() -> int:
    errors: list[str] = []
    check_required_files(errors)
    if not errors:
        check_dependencies(errors)
        check_license_and_offline(errors)
    if errors:
        for error in errors:
            print(f"✘ {error}")
        return 1
    print("✔ 发布静态检查通过：文件、锁定依赖、AGPL-3.0 说明和离线代码边界均符合。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
