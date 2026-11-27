"""
转换器注册表包。

导入本包即完成内置转换器注册，界面层直接使用全局 :data:`REGISTRY`：

    from core.converters import REGISTRY
    converters, status = REGISTRY.options_for(paths)
"""

from .base import Converter, ConvertResult, ProgressCallback
from .registry import REGISTRY, Registry
from . import builtin

builtin.register_builtins()

__all__ = [
    "Converter",
    "ConvertResult",
    "ProgressCallback",
    "Registry",
    "REGISTRY",
]
