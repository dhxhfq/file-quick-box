# FileQuickBox 转换格式矩阵与安全边界

> 本文档梳理：当前已支持的全部转换能力、后续可安全添加的候选方向、
> 明确不可行 / 不做的边界，以及文件完好性、软件许可方面的约束。
> 后续新增转换选项时，须先对照本文档确认落在安全边界内，再在注册表注册条目。

## 一、当前已支持（注册表 40 个条目）

所有处理均为**纯本地离线**：读取源文件，产物写入独立输出目录，不写回、不修改、不删除源文件。

### 1. 图片
- **输入**：`.jpg .jpeg .png .webp .bmp .gif .tif .tiff .avif .ico`
- **可输出**：`.jpg` · `.png` · `.webp` · `.bmp` · `.tiff` · `.gif` · `.ico` · `.avif`
- **其他**：多张图片按顺序合并为一个 PDF
- **底层库**：Pillow
- **质量说明**：PNG / TIFF / BMP / ICO 为无损；JPG / WebP / AVIF / GIF 为有损压缩，
  多次在有损格式间互转会逐次降质，**原图请保留备份**。

### 2. PDF
- **输入**：`.pdf`（可被 PyMuPDF 正常打开）
- **可输出**：
  - 逐页渲染为 `.png` / `.jpg` 图片
  - 逐页导出 `.svg` 矢量图
  - 提取文字层为 `.txt` / `.md` / `.json`
- **页面操作**：多个 PDF 合并为一个；逐页拆分；页面旋转 90° / 180° / 270°
- **底层库**：PyMuPDF（渲染 / 导出）、pypdf（合并 / 拆分 / 旋转）
- **限制**：扫描版图片 PDF 无文字层，提取结果为空，需 OCR（见第三档候选）。

### 3. Word 文档（.docx）
- **输入**：`.docx`
- **可输出**：`.txt` · `.md` · `.html`
- **底层库**：python-docx（读取）、mammoth（转 HTML）
- **质量说明**：段落级 / 语义级转换，不还原复杂排版、精细样式与部分表格。

### 4. 纯文本 / Markdown
- **输入**：`.txt` → 可输出 `.docx` · `.html`
- **输入**：`.md` / `.markdown` → 可输出 `.docx` · `.html`
- **底层库**：python-docx、markdown、标准库

### 5. 网页 HTML
- **输入**：`.html` / `.htm`
- **可输出**：`.txt`（去除标签，跳过 `script` / `style` / `title`）
- **底层库**：标准库 `html.parser`

### 6. 表格数据
- **输入 / 输出**：`.csv` · `.tsv` · `.xlsx` · `.json` 四者互转
- **底层库**：openpyxl（XLSX）、标准库 `csv` / `json`
- **约定**：JSON 需为对象数组（如 `[{"列": "值"}]`）；首行作为表头。

### 7. 压缩归档
- **压缩输出**：`.zip`（多文件 / 文件夹打包，保留顶层目录结构）
- **解压输入**：`.zip`；`.tar` · `.tar.gz` · `.tgz` · `.tar.bz2` · `.tbz2` · `.tar.xz` · `.txz`
- **底层库**：标准库 `zipfile` / `tarfile`

## 二、后续可安全添加的候选（分档评估）

### 档 1：零新增依赖（现有标准库 / 已装库已具备能力）
| 候选方向 | 说明 | 底层 | 风险 |
| --- | --- | --- | --- |
| 图片补冷门格式输出 | PPM / TGA / PCX / DDS / QOI / JPEG2000(JP2) / ICNS，Pillow 已实测可存，按需开放 | Pillow | 低；多为专业 / 冷门格式 |
| 文本编码互转 | `.txt` 在 UTF-8 / GBK / GB18030 之间转码，纯字节解码重编码 | 标准库 `codecs` | 低；需处理解码失败兜底 |
| PDF 加密 / 解密 | 设口令加密；输入口令解密 | pypdf（已确认 `encrypt` / `decrypt` 可用） | 中：加密后忘密码不可恢复，需明确提示 |
| PDF 提取 / 删除指定页 | 按页范围抽取或剔除页面 | pypdf | 低 |
| 表格 ↔ XML | CSV / JSON 与简单 XML 表格互转 | 标准库 `xml` | 低；冷门 |

### 档 2：轻量纯 Python 依赖（需重新评估体积、许可与兼容性后再上）
| 候选方向 | 依赖 | 现状结论 |
| --- | --- | --- |
| PDF → Word | pdf2docx（附带 OpenCV-headless 约 48MB） | 暂缓：体积大、复杂排版 / 表格还原有限 |
| 7z 压缩 / 解压 | py7zr + 6 个原生扩展 | **已评估放弃**：强制带 pycryptodomex / brotli / zstd 等原生库，打包明显增大；对方需额外装解压软件，不符合“双击即用、轻量”初心 |

### 档 3：AI 模型 / 外部引擎（门槛高，最后评估）
| 候选方向 | 依赖 / 引擎 | 说明 |
| --- | --- | --- |
| 图片 / 扫描 PDF OCR → 文本 | RapidOCR 等模型 | 引入模型体积与内存占用 |
| 语音 → 文字 | Whisper 类模型 | 仅识别语音，音乐不在范围 |
| 音视频转码 | FFmpeg 外部二进制 | 需内置或检测本机 FFmpeg |

## 三、明确不可行 / 不做（技术与安全边界）

- **Word → PDF、Word → 图片**：纯 Python 无法可靠排版渲染，需本机安装 MS Office / LibreOffice；
  本工具不内置外部办公程序，故不提供。
- **跨信息类型转换**：如图像 ↔ 音频、音乐旋律 → 文字，不存在通用物理对应关系，通用工具无法实现。
- **损坏文件“修复 / 复原”**：工具只做格式转换与归档解包，**不承诺救回已损坏、截断或加密损坏的文件**；
  转换前会校验可打开性，无法识别的文件直接报错跳过，不会强行写出残缺产物。
- **RAR 解压**：需外部 `unrar` 二进制，不内置。
- **不破解、不绕过**任何密码保护 / 版权保护；加密 PDF 解密须由使用者提供正确口令。

## 四、文件完好性与安全保障（工程层面已落实）

- **源文件只读**：所有转换读取源文件，产物写到独立输出目录，绝不写回源路径。
- **不覆盖已有产物**：目标文件重名时自动追加 `(1)`、`(2)` … 序号。
- **归档越界防护**：解压逐条校验落点仍在目标目录内，`..` 等逃逸路径直接拒绝（Zip Slip / tar Slip）。
- **失效条目校验**：操作前检查文件是否仍存在，已移动 / 删除的条目跳过并提示。
- **异常隔离**：业务错误抛出中文 `ConvertError` / `ArchiveError`；任务在子线程执行，界面不卡死；
  任何失败都不影响源文件。
- **压缩包防护**：ZIP 内置越界路径校验；中文文件名做 GBK 兜底解码。
- **解压炸弹上限**：逐条校验条目数量、单条目解压后大小与累计解压总大小，超出阈值直接拒绝解压。
- **表格公式注入防护**：写出 CSV / TSV / XLSX 时，以 `= + - @` 等公式引导符开头的单元格统一加前导单引号，强制按文本处理，避免被 Excel / WPS 当作公式执行。
- **输出 HTML 过滤**：Markdown / Word 转 HTML 时按标签白名单清洗，剥离 `script` / `iframe` 等危险标签、`on*` 事件属性与 `javascript:` 等危险链接协议。
- **错误提示收口**：业务错误只展示文件名，不在提示里带出本机完整目录路径。
- **任务可取消**：运行中的压缩 / 解压 / 转换可随时取消，核心循环在逐文件 / 逐页检查点响应中断。
- **输出目录可控**：默认源文件同级自动命名，也可由用户指定文件夹。

## 五、软件许可边界（合规要求）

**本项目整体采用 [GNU AGPL-3.0](LICENSE) 发布**：衍生作品须同样以 AGPL-3.0 开源，不能闭源商用。
新增依赖前必须核对许可证；优先 MIT / BSD / Apache / PSF 等宽松许可以缩小传染面；
若要再引入 GPL / AGPL / LGPL 等强传染协议的库，须先评估与 AGPL-3.0 的兼容性；不照搬任何受限源码（产品思路可借鉴）。

### 5.1 直接依赖（requirements.txt）

| 组件 | 许可证 | 说明 |
| --- | --- | --- |
| **FileQuickBox（本项目代码）** | **AGPL-3.0** | 整体按 AGPL-3.0 开源；衍生作品同协议 |
| Flet / flet_desktop | Apache-2.0 | 界面框架；宽松许可，与 AGPL-3.0 兼容 |
| Python 标准库（zipfile / tarfile / csv / json / codecs / html.parser / xml） | PSF | 宽松，可随项目分发 |
| Pillow | MIT-CMU | 宽松 |
| pypdf | BSD-3-Clause | 宽松 |
| openpyxl | MIT | 宽松 |
| python-docx | MIT | 宽松 |
| mammoth | BSD-2-Clause | 宽松 |
| markdown | BSD-3-Clause | 宽松 |
| **PyMuPDF** | **AGPL-3.0 或 Artifex 商业双授权** | 本项目选用其 **AGPL-3.0** 条款，与整体协议一致；若日后需要闭源分发，须购买 Artifex 商业授权，或替换为宽松许可的渲染库 |

### 5.2 打包产物内捆绑的传递依赖

下表为 `flet pack` 实际收进 onedir 目录的第三方运行时组件及其许可证（均为宽松许可，与 AGPL-3.0 兼容）：

| 组件 | 许可证 | 来源 |
| --- | --- | --- |
| numpy | BSD-3-Clause（合集：0BSD / MIT / Zlib / CC0-1.0） | PyMuPDF / 图片处理传递依赖 |
| lxml | BSD-3-Clause | python-docx 传递依赖 |
| pydantic / pydantic-core | MIT | Flet 传递依赖 |
| psutil | BSD-3-Clause | Flet 传递依赖 |
| watchfiles | MIT | Flet 文件监听 |
| websockets | BSD-3-Clause | Flet 桌面通信 |
| httptools | MIT | Flet 传输层 |
| opentelemetry-api | Apache-2.0 | Flet 可观测性 |
| click | BSD-3-Clause | 命令行 |
| charset-normalizer | MIT | 编码识别 |
| PyYAML | MIT | 配置解析 |
| setuptools | MIT | 运行时引导 |
| tzdata | Apache-2.0 | 时区数据 |
| et_xmlfile | MIT | openpyxl 传递依赖 |
| **certifi** | **MPL-2.0** | CA 证书包；弱文件级 copyleft，与 AGPL-3.0 兼容，分发时保留其许可与证书文件即可 |

> 除上表 PyMuPDF（AGPL-3.0，主动选择）与 certifi（MPL-2.0）外，产物内其余第三方组件均为 MIT / BSD / Apache-2.0 / PSF 宽松许可，**不含 GPL / LGPL 等强传染组件**。

### 5.3 构建工具（不随成品分发）

- **PyInstaller**（`requirements-build.txt`）：GPLv2-or-later + 特殊 bootloader 例外。该例外允许用它打包任意许可证的应用；生成的可执行产物**不受 GPL 传染**，也无需在成品中附带 PyInstaller 许可或署名。它仅在本机打包期使用，不进入安装包。
- **Inno Setup**：外部打包工具，编译器在本机使用，不在产物内重新分发。

> 后续若引入新库，须在本表登记许可证与体积；与 AGPL-3.0 不兼容、或许可未明确的库一律不接入。
> 分发打包成品（exe / 安装器）时，须随附本仓库源码地址，以满足 AGPL-3.0 对对应源码的提供要求。
