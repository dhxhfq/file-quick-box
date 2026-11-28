"""跨模块共享的任务取消异常与检查辅助。

核心处理函数在逐文件 / 逐页循环的检查点调用 :func:`check_cancel`；
用户在界面上点击取消后，回调返回 ``True``，这里抛出 :class:`TaskCanceledError`，
由界面层以中性色提示「已取消」，不计入业务失败。
"""

from __future__ import annotations

from typing import Callable, Optional

# 取消回调签名：返回 ``True`` 表示用户已请求取消当前任务
CancelCheck = Callable[[], bool]


class TaskCanceledError(Exception):
    """用户主动取消任务；非业务错误，界面以中性色提示，不计入失败。"""


def check_cancel(should_cancel: Optional[CancelCheck]) -> None:
    """在循环检查点调用；收到取消请求时抛 :class:`TaskCanceledError`。"""
    if should_cancel is not None and should_cancel():
        raise TaskCanceledError("任务已取消。")
