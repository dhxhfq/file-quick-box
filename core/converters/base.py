"""
转换器注册表的基础抽象。

设计目标（对标成熟同类工具的插件式结构）：
- 每种转换是一个独立的 :class:`Converter` 条目，声明自己的输入类别、匹配规则、
  依赖就绪检查与执行函数；
- 新增一种格式时，只需写一个 Converter 并注册，**不需要改动界面编排逻辑**；
- 界面层只负责：按选中文件类型向注册表要可用选项、把选中的 Converter 交给线程执行。

与底层 ``core.convert`` 的关系：本模块只做"调度抽象"，真正的转换实现仍在
``core.convert`` 等核心模块里，Converter 条目只是对它们的薄封装。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable, Optional

from ..errors import CancelCheck

# 进度回调签名：(已处理数量, 总数量, 当前处理项名称)
ProgressCallback = Callable[[int, int, str], None]

# 执行函数签名：(输入路径列表, 输出目录[可空], 进度回调, 取消检查回调) -> 转换结果
ConverterRunner = Callable[
    [list[str], Optional[str], Optional[ProgressCallback], Optional[CancelCheck]],
    "ConvertResult",
]


@dataclass
class ConvertResult:
    """一次转换执行后的统一返回结果。"""

    #: 生成的文件绝对路径列表
    outputs: list[str]
    #: 界面状态栏展示的成功摘要（中文）
    summary: str
    #: "打开所在位置"定位用的路径；单文件产物为文件本身（可被选中），
    #: 多文件产物为所在目录的绝对路径
    open_target: str


@dataclass
class Converter:
    """
    一个可注册的转换条目。

    Attributes:
        key: 内部唯一标识，同时作为界面下拉项的 value，如 ``"img:PNG"``。
        label: 下拉项展示的中文文案。
        category: 输入类别，如 ``"image"`` / ``"pdf"`` / ``"text"`` / ``"docx"``；
            同一选中批次只允许出现一个类别，混选时界面提示分开选择。
        match: 判断某路径是否可作为本转换器的输入（通常按扩展名 + 可打开校验）。
        run: 实际执行转换的函数，封装底层核心模块。
        available: 依赖是否就绪的检查；返回 ``False`` 时该条目不在界面出现。
        single: 是否只允许单个输入文件（如 PDF 逐页处理）。
    """

    key: str
    label: str
    category: str
    match: Callable[[str], bool]
    run: ConverterRunner
    available: Callable[[], bool] = field(default=lambda: True)
    single: bool = False
    input_extensions: tuple[str, ...] = ()
    output_extensions: tuple[str, ...] = ()
    supports_batch: bool = True
    dependency: str = "Python 标准库"
    quality_note: str = ""

    def __post_init__(self) -> None:
        if self.single:
            self.supports_batch = False

    @property
    def display_label(self) -> str:
        """供界面显示的标签；有质量提示时统一追加，避免界面硬编码。"""
        if self.quality_note:
            return f"{self.label}（{self.quality_note}）"
        return self.label
