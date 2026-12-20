# FileQuickBox

<div align="center">

![FileQuickBox 图标](assets/icon.png)

</div>

> 桌面端轻量文件快捷工具：启动弹出小窗口，选择文件即可一键压缩 / 解压 ZIP、图片与 PDF 互转，本地离线处理，界面不卡顿。
>
> 本项目用于练习 Vibe Coding 完整开发流程：需求拆解 → 技术选型 → 核心模块 → 界面集成 → 测试 → 打包 → 开源发布。
>
> 完整的[转换格式矩阵、候选方向与安全 / 许可边界见 MATRIX.md](MATRIX.md)。
>
> 源码仓库：<https://github.com/dhxhfq/file-quick-box>

## ✨ 功能

### 本地格式转换（纯离线、无外部二进制）

**图片 / PDF**
- 图片格式互转：JPG / PNG / WebP / BMP / TIFF / GIF / ICO / AVIF / TGA / PCX / PPM / QOI 批量互换（基于 Pillow）
- 多张图片按顺序合并为一个 PDF
- PDF 逐页渲染为 PNG / JPG 图片（基于 PyMuPDF）
- PDF 逐页导出为 SVG 矢量图（基于 PyMuPDF）
- PDF 合并多个文件、逐页拆分、页面旋转 90/180/270°（基于 pypdf）

**文档 / 文本**
- 文本 / Markdown → Word；Word → txt / Markdown / HTML（基于 python-docx、mammoth）
- 纯文本 ↔ HTML 网页互转（标准库转义 / 标签提取）
- PDF 提取文字为 txt / Markdown / JSON（扫描版图片 PDF 会提示需 OCR）

**表格 / 标记语言**
- CSV / TSV / XLSX / JSON / 简单 XML 表格互转（基于 openpyxl + 标准库）
- Markdown → HTML 网页

> XML 使用 FileQuickBox 的简单表格结构，仅在支持范围内互转，不作为任意 XML 文档转换器。

> 转换能力由注册表统一调度：每种转换是一个独立可注册条目，按选中文件类型动态列出可用目标；
> 不支持的组合（混选不同类型、缺少依赖）自动禁用并提示。每个条目同时声明输入 / 输出扩展名、批处理能力和依赖信息，界面不再重复推断。

### v1.0 压缩 / 解压

- 选择多个文件或文件夹，批量打包为 ZIP（自动重名，不覆盖已有压缩包）
- 压缩文件夹时保留顶层目录结构；兼容中文文件名
- 选择 ZIP 压缩包，解压到同级目录下的同名文件夹
- 解压 tar / tar.gz / tar.bz2 / tar.xz 归档（标准库 tarfile，保留目录结构）
- 子线程处理任务，界面保持流畅，实时显示进度；运行中可随时取消任务
- 已删除 / 被移动的条目自动标记为失效，操作时跳过并提示，可在资源管理器中定位原位置
- 文件列表带勾选框：可单选 / 多选 / 全选，压缩与转换只处理勾选的条目，混选不同类型时按需取消勾选即可
- 友好的成功 / 失败提示，完成后可一键打开输出所在文件夹
- 压缩 / 转换的输出目录可自定义（默认源文件同级自动命名，也可指定到其他文件夹）
- 窗口可置顶；压缩包内置 Zip Slip 越界路径防护，并限制条目数量 / 单文件 / 累计解压大小，防解压炸弹
- 表格写出做公式注入转义；Markdown / Word 转 HTML 按白名单过滤危险标签与脚本链接；错误提示只显示文件名，不暴露本机目录结构
- 纯本地处理，文件不上传、无需联网、不注册账号

### 文件维护

- 批量重命名支持 `{name}` / `{index}` 模板与 `{index:02d}` 补零序号，文件扩展名自动保留
- 重命名前统一校验目标路径，已存在时拒绝覆盖；先改临时名再落最终名，中途失败会尽力恢复原名
- 支持 SHA-256 / SHA-1 / MD5 哈希计算，按 1MB 分块流式读取，大文件不会整体载入内存
- 哈希与重命名结果可一键复制；处理期间显示进度并支持取消

## 📸 界面预览

![界面预览](assets/screenshot.png)

## 🛠 技术栈

- **语言**：Python 3.11+
- **界面框架**：[Flet](https://flet.dev/) 0.28（命令式 API，跨平台桌面客户端）
- **压缩 / 解压**：Python 标准库 `zipfile`，无第三方二进制依赖
- **文件维护**：Python 标准库 `pathlib` / `hashlib`，支持安全批量重命名与文件哈希
- **图片处理**：[Pillow](https://pillow.readthedocs.io/)（常见与 TGA / PCX / PPM / QOI 格式互转、多图合并 PDF）
- **PDF 渲染 / 导出**：[PyMuPDF](https://pymupdf.readthedocs.io/)（PDF 转图片、提取文字 / Markdown / JSON）；[pypdf](https://pypdf.readthedocs.io/)（合并 / 拆分 / 旋转）
- **文档处理**：[python-docx](https://python-docx.readthedocs.io/)（文本 ↔ Word）、[mammoth](https://pypi.org/project/mammoth/)（Word → HTML）
- **表格 / 标记语言**：[openpyxl](https://openpyxl.readthedocs.io/)（XLSX 读写）、Python 标准库 `csv` / `json` / `xml.etree.ElementTree`（表格互转）、[markdown](https://python-markdown.github.io/)（Markdown → HTML）

## 📁 目录结构

```
file-quick-box/
├── main.py                  # 程序入口：启动 Flet 应用
├── ui/                      # Flet 界面层，与 core 业务逻辑解耦
│   ├── app.py                # 页面组装、控件事件与界面状态协调
│   ├── about.py              # 关于窗口、版权与第三方许可说明
│   ├── file_list.py          # 文件列表呈现与选择交互
│   ├── platform.py           # Windows 文件定位等平台辅助
│   ├── state.py              # 界面状态数据结构与选择状态逻辑
│   └── tasks.py              # 后台界面任务到 core API 的编排
├── core/
│   ├── __init__.py
│   ├── archive.py           # 压缩 / 解压核心逻辑（与界面解耦，可单独测试）
│   ├── convert.py          # 图片 / PDF / 文档转换核心逻辑（与界面解耦，可单独测试）
│   ├── pdf_ops.py           # PDF 合并 / 拆分 / 旋转、PDF→Markdown/JSON
│   ├── data_ops.py          # 表格 CSV/TSV/XLSX/JSON/XML 互转、Markdown/Word→HTML
│   ├── file_ops.py          # 批量重命名与 SHA-256 / SHA-1 / MD5 哈希
│   ├── errors.py            # 跨模块任务取消异常与检查辅助
│   └── converters/          # 转换器注册表：条目声明、调度与内置注册
│       ├── base.py          #   Converter / ConvertResult 抽象
│       ├── registry.py      #   归类、筛选与按 key 反查
│       └── builtin.py       #   内置转换器条目注册
├── tests/
│   ├── test_archive.py       # 压缩 / 解压自动化测试（unittest）
│   ├── test_convert.py       # 图片 / PDF 转换自动化测试（unittest）
│   ├── test_doc_convert.py   # 文本 / Word / PDF 文字提取自动化测试
│   ├── test_pdf_ops.py       # PDF 合并 / 拆分 / 旋转 / 导出测试
│   ├── test_data_ops.py      # 表格 / Markdown / HTML 互转测试
│   ├── test_file_ops.py      # 批量重命名 / 冲突与回滚 / 文件哈希测试
│   ├── test_registry.py      # 注册表归类、过滤与调度测试
│   ├── test_ui_state.py      # 界面状态与选择逻辑测试
│   └── test_ui_tasks.py      # 后台任务编排测试
├── assets/                  # 图标、截图等静态资源
├── installer/               # Inno Setup 安装脚本与简中语言文件
├── tools/                   # 发布前静态检查脚本（不联网、不构建）
│   └── check_release.py      # 依赖、许可证和离线边界检查
├── requirements.txt         # Python 运行依赖清单
├── requirements-build.txt   # 打包工具依赖（PyInstaller）
├── .gitignore
└── LICENSE                  # AGPL-3.0
```

## 🚀 本地运行

1. 安装 Python 3.11 或更高版本（勾选 Add to PATH）。
2. 在项目根目录打开终端（PowerShell）：

```powershell
# 建议创建虚拟环境
python -m venv .venv
.venv\Scripts\Activate.ps1

# 安装依赖
python -m pip install -r requirements.txt

# 启动程序
python main.py
```

## 🧪 运行测试

```powershell
python -m unittest discover -s tests -v
```

发布前可先运行静态检查：

```powershell
python tools\check_release.py
```

该检查只核对必要文件、锁定依赖、AGPL-3.0 说明和核心代码离线边界，不替代桌面人工验证或安装器测试。

## 📦 打包成 Windows 安装程序

本项目采用 **PyInstaller 路线（`flet pack -D` 文件夹模式）+ Inno Setup 安装器**：复用 `flet_desktop` 自带的预编译运行时，
**不需要下载 Flutter SDK 或安装 Visual Studio C++ 工具链**。

选用文件夹模式（onedir）而非单文件（onefile）：onefile 每次启动都要把整包解压到临时目录，启动约 4 秒；
onedir 省去这步解压，启动约 1.4 秒。最终由 Inno Setup 把 onedir 目录打成单个安装器 `setup.exe`，
用户双击安装即可，自动创建桌面 / 开始菜单快捷方式并带卸载项。

```powershell
# 1. 安装运行依赖
python -m pip install -r requirements.txt

# 2. 安装打包工具（仅打包时需要）
python -m pip install -r requirements-build.txt

# 3. 打 onedir 文件夹产物（无控制台黑窗，-i 嵌入应用图标）
flet pack main.py -D --name FileQuickBox --product-name FileQuickBox -i assets/icon.ico -y

# 4. 安装 Inno Setup 6（仅首次，winget 一键安装）
winget install --id JRSoftware.InnoSetup -e --scope machine --silent

# 5. 编译安装器（产物在 dist\installer\FileQuickBoxSetup-1.1.0.exe）
& "C:\Program Files (x86)\Inno Setup 6\ISCC.exe" installer\FileQuickBox.iss
```

产物说明：

- `dist\FileQuickBox\`：onedir 中间目录（exe + `_internal\`），供安装器打包，一般不直接分发。
- `dist\installer\FileQuickBoxSetup-1.1.0.exe`：**对外分发的安装器**（lzma2 压缩，约 128MB）。

> 说明：
> - 安装器默认仅为当前用户安装到 `%LocalAppData%\Programs\FileQuickBox`，免管理员权限；卸载时在"应用和功能"或开始菜单卸载项即可完整清除。
> - 体积主要来自 Flet 运行时与 PyMuPDF 的 MuPDF 原生库；`flet build windows` 是另一条原生编译路线，但需要下载约 1GB 的 Flutter 工具链并配置 C++ 编译环境，当前暂不采用。
> - 目前仅面向 Windows 验证；代码结构未写死平台路径，后续可扩展 macOS / Linux。

## 🗺 后续路线图

**第一档（纯离线、已落地）**

- [x] 图片格式互转（JPG / PNG / WebP / BMP / TIFF / GIF / ICO / AVIF / TGA / PCX / PPM / QOI，基于 Pillow）
- [x] 多张图片合并为 PDF
- [x] PDF 逐页渲染为 PNG / JPG、导出 SVG 矢量图（基于 PyMuPDF）
- [x] 文本 / Markdown ↔ Word（基于 python-docx，段落级还原）
- [x] 纯文本 ↔ HTML 网页互转（标准库）
- [x] PDF 提取文字层为 txt / Markdown / JSON（基于 PyMuPDF）
- [x] PDF 合并 / 拆分 / 页面旋转（基于 pypdf）
- [x] CSV / TSV / XLSX / JSON / 简单 XML 表格互转（基于 openpyxl 与标准库）
- [x] Markdown → HTML、Word → HTML（基于 markdown、mammoth）
- [x] 解压 tar / tar.gz / tar.bz2 / tar.xz 归档（标准库 tarfile）
- [x] 转换器注册表架构：新增格式只需注册一个条目，不改界面

**第二档（需评估依赖与还原质量）**

- [ ] PDF → Word（pdf2docx，额外带 OpenCV 约 48MB，复杂排版 / 表格还原有限）
- [ ] Office 文档互转：Word → PDF、Word → 图片 纯 Python 无法可靠实现，需检测本机安装的 MS Office / LibreOffice 后再启用，否则提示缺环境；不内置外部程序

**第三档（AI 模型，体积 / 内存门槛较高，最后再评估）**

- [ ] 图片 OCR → 文本 / Word（RapidOCR，免装 Tesseract）
- [ ] 语音录音 → 文字（Whisper 类模型；仅识别语音，音乐不在范围内）

**通用体验优化**

- [ ] 文件 / 文件夹拖拽进窗口（系统文件拖放；Flet 0.28 仅提供控件间拖放、未暴露系统文件拖放事件，需框架升级或引入原生 Flutter 插件，当前暂不支持）
- [x] 转换 / 压缩输出目录自定义选择（默认源文件同级，可改为指定文件夹）
- [x] 批量重命名、文件哈希计算（标准库，防覆盖与失败回滚）
- [ ] 音视频转码（需内置或检测 FFmpeg）
- [ ] 最小化到系统托盘

**工程结构优化**

- [x] 将启动入口、界面状态、文件列表、许可弹窗和后台任务编排拆分到 `ui/`；核心文件处理仍由 `core/` 独立提供。
- [ ] 当内置转换器条目继续增长时，再按图片 / PDF / 文档 / 表格拆分注册定义，并保持注册表接口不变。
- [ ] 增加 Windows 桌面人工冒烟检查记录，覆盖文件选择、输出目录、取消任务、关于 / 协议弹窗与安装包启动。

> **格式转换边界**：同一信息类型内可重编码互转（如图像格式、音频格式）；跨信息类型需要专门引擎或 AI 模型（OCR、ASR）；
> 不存在物理对应关系的转换（如音乐旋律 → 文字、图片 → 音频）通用工具无法实现。软件只对选中文件类型展示合法可用的目标格式。

## 📄 开源协议

本项目基于 [GNU AGPL-3.0](LICENSE) 开源：可自由学习、修改与二次发布，但**衍生作品须同样以 AGPL-3.0 开源**，不能闭源商用。

> 说明：项目捆绑的 [PyMuPDF](https://pymupdf.readthedocs.io/) 为 AGPL-3.0 / 商业双授权，本项目选择其 AGPL-3.0 条款整体发布；界面框架 [Flet](https://flet.dev/) 为 Apache-2.0，其余运行依赖与传递组件均为 MIT / BSD / Apache-2.0 / PSF 等宽松许可，唯一弱 copyleft 组件 certifi（MPL-2.0）与 AGPL-3.0 兼容（完整清单详见 [MATRIX.md](MATRIX.md) 第五节）。分发打包成品时，须随附本仓库源码地址。

## 🙏 参考与借鉴思路

功能与交互设计参考了下列同类开源项目（仅借鉴产品思路与功能清单，代码全部自行编写）：

- [flipfile](https://github.com/wcksnrdn/flipfile)（MIT）：桌面悬浮、按文件类型出操作、纯本地离线
- [file-converter-assistant](https://github.com/prettyYin/file-converter-assistant)：PySide6 + PyMuPDF + Tesseract，分类转换与依赖划分参考
- [pdf-img-converter](https://github.com/aggelosy/pdf-img-converter)：PyQt5 + PyMuPDF / Pillow，批量 PDF 转图片管线
- [OpenConvert-desktop](https://github.com/OpenConvert/OpenConvert-desktop)（GPL-3.0）：批量处理、质量档位、历史记录等功能清单
- [PeaZip](https://peazip.github.io/)（LGPLv3）：压缩 / 解压格式与安全设计
