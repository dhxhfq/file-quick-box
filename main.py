"""
FileQuickBox - 桌面端轻量文件快捷工具。
Copyright (C) 2026 dhxhfq
SPDX-License-Identifier: AGPL-3.0

功能范围：
- 选择多个文件 / 文件夹，打包为 ZIP；选择 ZIP 解压到同级同名文件夹；
- 图片格式互转、多图合并 PDF、PDF 逐页转图片；
- 文本 / Markdown ↔ Word、PDF 提取文字 / Markdown / JSON；
- PDF 合并 / 拆分 / 旋转；CSV / XLSX / JSON 表格互转；Markdown / Word → HTML；
- 批量重命名与 SHA-256 / SHA-1 / MD5 文件哈希；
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

from core import archive, convert, file_ops
from core.converters import REGISTRY
from core.errors import TaskCanceledError

# ---------- 版权与协议信息（GNU AGPL-3.0）----------
# 发布到 GitHub 后把 SOURCE_URL 填成仓库地址，便于按 AGPL-3.0 向分发对象提供对应源码；
# 留空时，弹窗会提示源码随项目仓库 / 随附 LICENSE 提供。
AUTHOR = "dhxhfq"
COPYRIGHT_YEAR = 2026
SOURCE_URL = "https://github.com/dhxhfq/file-quick-box"
LICENSE_NAME = "GNU AGPL-3.0"

# 界面标题栏 logo：64px PNG 转 base64 内嵌，避免打包后外部资源路径缺失导致裂图。
LOGO_ICON_BASE64 = "iVBORw0KGgoAAAANSUhEUgAAAEAAAABACAYAAACqaXHeAAAbDUlEQVR42r2be7RlVXXmf3PtfR73fetW3SqEAhF5CIjxAZGgggpBIQZjtFBHEh20rx4J0nZ6GB+INQqNrekQjC+CUYLEmEh1hiZ2SACDIo0NhDRKUzzCQ95gveu+zrln7zVn/7Eee98iyei/+joc1L3n3nP2WmvOb37z++YS/o2vLddasf188QCFwDv/5MBpi7U7e1jxi6ocbWabarXp2hxmICKEfxgYGIZIASaAhTc1MML3gqHmMPOgmn9HRHAY6sP3quE9TRUQDEFNQcBMKUQonQzE7Odi9rPCccf6vl3/1793/y0ir6sPXsvBX/LvLf66667r/emjr/6tlbp8b+XtFDrjznvDfI35KjyUCCKChXUjAoJiJpgZBrj4vmYSP9IwSwv0YIYTFzYQw0zB4lYpIC78ftxjMNQMw1ADEYdIieEQHM4PKIWfjhX1Va9ef/9V2y583RJbrGD7czdBnvP9FnNsF//2L+8+e7+OX+bLsRfXleFHywh4MxPDxFGgqmLEDYh/LpIWGxepGhYn8TRjtGjcADNNW4J5jQ8Ud9PSKzmGMCxEiEnYAA1xEd4g7KyJFFL0KcsuRb304FSx+OHrtx71N2w1xzZimD5nA0zYgmO7+F/5/O5Lhm7m0tocWg1qTJ2Ic+1HEAM1ReMpORFEXDgdDNQIWZFCI22K5EWG1zS9iHqPc4IgqBpmHoubavGk29GT3s/MMJWYIGHDMFMzU9cZL50Txv2+z/zo00debAdtQopOztj6w4Lt4s+5fP8frfbWXzocrXqtl9VwpREWHz5MwgGZIgiO8ME054ipxn+FtWt6qPi7ZoZqDGMzLKeBgAmaliFpM8LnmqYF52wBU0QNhwfzIX0UsJAXOlrRanXgB51DPv6qj/3sStkmuuXaZt3Szvk3Xb77E6Px9Z9aXVqpzHypFBJjF8lR05xCe+khT30ELUdz7BpPLGycqs8nKGFXEdP4N2FjzSSDqpoGjMQQCYCLxLCPKZVSRlURCREmMULUwqco1N3+uk5v9cnP3PLZoy/essWK7dvFS1r8+V/ZfdY+nb2xqkY1aoW3lB4OtG5AIgJefPacREZ4ADMLD48gZpiEEJUYNaoesVZYW4oRCYAWN07iT9F40BbDO36+KDg0fk543aMxIpuNjOlAeALnO51+OW5Pv+mHnznh77Zca4Ww1dzWV/xz/9aHjr3bl2Mv1HqkZuISOOWFmmUgkrgoa5U4MzKwSUbrlN/SgGJ631YUqCloTBkDE8GFpA8nGxeftgevSHw5R0rEDImgrC18EAklF1WVsi9Olx4/fuP+E7+59J2BY5vo3Y8ddQHjUy/01bA2E6emLdyN1Td+WEb5WI9Vw8OnjWlCMP69hoQNG2rNzxNgmbZ4Q8iEvK2pLGIRFwAfUkYIpdK8hveIBdfEhWfKB6AxYgxwzuqhpzf//Mf2TL6PbdtUrr3nnu5XbzjsrrozdbyNhqZGYjaISQSihLy25qTVwDSGfHxqJ039Dzkc/tYhGRzDKcXX1HDtMhfzyiykhUXEkwi+Li5WxKGmWMx7LKQQElAqfG6MnviMiUJIZ0xcvf+BN00OfqFwJ13ymmWb/LCv6oCcTWACgpOET9La6UhqLP1eAjRpoiUWRBeYAs40n64TiYgfsUFCmIaHDBsTQjr+rRJSAkuIS5Oi0qo4Gt4X1ywh4Q2RcIqJWo1Id34nq7eUK6PeudLpI35ZDVdgmpM4F7ZEYEioGslILFWpVovAag1eI2aseQ8JYYsL2RyACVPLJyeAOEevSCQqYkFkfQl70qabuRhtGXTCiYvm0w8RGmi5k4xXKp1+Mai7v1pWVpxqaggm6YQbwLH4oJZ5eIPRlktg6YyRdwxHns2zxkyfHLoNktKiwYm9RU4Q070QY2VkPPRzT1kKfQe1hmcQIVBvs1hyafhAJlbSgHbEfcuf5+PPBTEv5j21cWqpyAstlDkBjTU5kJHA0lJAxDKVm51AUgpnjDxMdSs+eW6X04/rMdl3BzHshiitZd8HfW9Q1cb3/88SW//7AVZGHSY64GttpWAIgIRJ0mb1KeryBoVIDVhCi8Ah5keoyAtLMzaa92CRvogLIBc/THFIZl/pQSLYSHjzQmouf3ufF28eA4zFgf9XuqwYxpkPNqCXKHO3I3TLgnNePsPmuYIPXb2XZw4UzIwLlTegiGUxcssI0rRTKtX93Ee4vM+SUtZMwqG7ubJSV4porGThXAO9JEYCGYwSm0sMzxWwf9l468uEF28eY+eBEZ/cvocHdxmdQiKDa063CdcIWAAqFAJ7Fit+91cmecdr1mOqnHTkJNdcWPChP9vFXY875mdKqjqBneQIyNUltaJYxspMJWJTlkiUy0AqlA1QRZAVcOLwou02vlW9NXYAoSHCPCc+r8QMbrx7mb/foRy6vk9dtTpCyy1iAKdQk0kRVzhhzwCWRyF1/u6f9nLcYX2O2TzJVb9zCB+9ZifX3T1ifqaDj5HpXEgFiRuhEbhN16KVxWoSuIAm9pTX63Imxq7NNEaDFBHrG9YWfk/i72rm9C5XAGGiV9Bx0C1d/n+ngE4RoqJbGN0Cuk4oCqF0QqcQOmWDG/c86dly2dPc9/gSU+Ndvvj+53HB6QU79w0xHIUIYuH3vVnEq/CcrlWmTTXSc6VBDIeZC5sRNsC1+iIX+mxrgEZihKT/gqA+dnMHdesiglfDm+FV8aqxbxdMA4hqbNYwcN4QHxShdnrMTRXsXOry7i/+nB/cvQ/nCj75jkO55C3jLC4OGNXx1DWRPWvKtiVarrSOLeBYIkjqiew7IERCzNxAKKj5vLCkvri40+KSdMWaxE7sjdS6amyNE3qbYCKxE9dYnwMzEGvkicGq0evAiD4f+Ope/vLm3YDwnjds4o8vmEVHQwarGnM51cOwIB/bbMnHKo2+Ep9J42ZYUKJcBJXYQKARMV2WCyT+j8znI5PLnKCRxJqOJj6EBgxIpyFquBhZAQsst8QuHsbh6x0d8XTFM9XvcvG39vKF7z7J6shz7ilzXP3BeWZ7NaNKYxEIoKg+6hAxQkMTFtenGiqbNZhgQAlBiPCx9c0SVUj4RnigiYKkxRXxg4UEnjTCYO4eFbMiLrI56awmxLQoC8ftDw654Ezj109bzynHTOBVKKJUuDKsETGqynPysdP8199Q3nvFHrplN4S7NYgdAsPlymZoxAlBxCMU4TVTSolAkltdihAFKbxjw4OAcxLUHQ3tqJciq7OrIx+boZhz4hBTlAKJv58rQYKkyGBrMyb6wg/vr/nD7+zkfWfPcfh8/yDC1AubGUP82M09JrpGVWneeNdSkpJa1K5gkiM7SiRqyOmXLQcVSX2Mxvh4PgpTiVE5abh4DKGolDFRViwtVSjCqpaMdR2FA/WK92nxlgGqcKFnqOrwdD7yjF4HFpdHHDatbJhyTZ4SGOjy0HPyUV0+9e7DeezZAW/+/SfxdBFH7CodJmTRJYFtVCVi9UqFPKRLGaDUrVl8ymO1prMLb9SwGZPABqpa6fQcbz55jMd31zyyS9m1pKyMoHQwXpLfB+LiK5ifUjZMSs5Vr8ojuz3T4wV7Bo5nFjXrAQIUTlhcETZMN6JLLldJjbZQTcxrox/EztA0Kk+mYA5zIVLKpu1JXVuklfGUXYu20tL5E0YsDZUPvKbgva+fBYzlQc1ju2rufWqVv//pkDt/JvQ7DXMb1cLsuOebF65n42w3R5M44RPffJZv/bhibqqgLF3oBFXBxYgyob+mzzAwj1gZOUtNVRmFk3ygiOIsapORPsdOB1Mow0nHxflIcLK+b40YSUN6VJtOsFPAFd9fYff+Ie8+Y4bnzfU54YiSE44Y47DZBf7n/Qfod7p4hU4hLAw8F549xsbZPlXtw8MieK/c/8QqZVngc7mKKaAhbFUV07XNU+OWKKNK2TgFuxY8Jg4X+xpVzX5U0hXTul3mAN5HxabVX0UE0XQSMRoKF/5431LNUes9/+G1Y5x50iSb1nVBoKoCKv/VrQv5JERgMDJesMF4+2nTaJCeAkY44fb7FrjzkYrxXlpokLlFoj+gGuWv1tpbTHRp6Dnl6ILrtj2f95w1wcKyp5CoOJvPeJK9iOgMlJLyJnPBRBJi80ALTc0oHSyuwEyv4qJz+7ztFycY65UAPPzMCnsOjDj52FkefHqZm+5ZZWp8HFOjKGDfqvKRX51gol9S157CJRUJtt+6gLkCh+AtPoVE8qSKODuoKQkY5QOQUVU1R22aYHK8w7GH9tB6H5jL+gFqQUVOFSKWpdI01OYkfGgSEVsOVXqW0hkHlpTjD1E+9/Zpjto0Bijfu2Mff3vnMjffO+QPfnMO5+CaH+xnpS4ZdwFXBqvwok3GW145hWqQytSEoijYtW/IrfevMjvRQ2Jt1tw0yRrNwFrMU9dIdMqG6QIzeGrXaiBFmdNIywVJbXTYhDL7Cy162HBqzZ2Tc8LiwDjhEOWr75lldqLHA08s86m/3sMdP1PKTpeyN8bT+5Vbdhzgup+MmJ7oUGtA/pXhiAteO81YN52+y+3yt3+0j4d3GvOzSu3Dg3ZLo1OARHvMW/Id2lJ9JGsIvcI47fgJROD+JwaBqaqh6ogtYm6BJXmKBqVIDvpW12dNKxyNjtrDVK/mD985w+xEjx/fd4CLrt7DkvbojXWY6hiDGr544xD8Mr1ul04RwnuwCiduLjjvlGnUFBdIPM6F/D6wUnPeKRNM9F0G2PueXGXXgtJxLttqCcS8QlkEZbks4MCS8kvHdnnp0ZMsLo+47b4VJsfK8F6qTWuc/Q1JdgVlqgChRkb+LEleDoJ1IcL+gedj5/Y4Yn6MB59a5qKr91C5Pl3nOOMY4SPnzXDljQf49h0Vc5NdKh+6v9IZw1HNe14/RbeTTl9azqxw8TsPf45s9q1/3MnvXbOX+XVdzENZBLDzMaL2L47wPtT5rqv48Ns2UTjHd27ZxaM7PRvmutS+MVElGi5ETxOCYFOq+lbXZLlhQUJtFgJrO3yd8eunTKKqfO67ezgw6rFpXcmz+z1v/IVxNm/oc9TGZVZHQ3S8iGqMsTBQTtosnPOyKbw27FIahyX6hXHprmDP/iFf+4c9TPQLzIcKsnexxoAdT4y49M8f50f3rLBSldhoxOfft4GXHT3D7n0DvvDdPUyM9/CRYCURJDlVlrrDCG4udVNYo8unfPEaWuLlVePkIwumxzvc/egytz6ozEx2qLxDBFZWQ25WtUarq6FWmHLhOTN0yiKIqGWBc25NF0d2nhyY50NXPMoDzxr9bgj/wdDzhpd2Ofkox4Fl48oblvnJY8qGKeXKCzfylldvRL3nd7/yKE/tNfpdCI/eqJAtuhDxLgBoaalpaCsSbQXWQl4ed0gIqdseGLCqBdNiiHnEPM6lblCaGo1R18pMX3nRoWVUZ6ypLMl0kWizqVCWwqXXPMFNO2o2re9jagwr4wXzxhUXHsGP79nPL1/yOMds7nPOS/v8znnzbJ4fZzCs+M9feogb7hoxN9sNQGrRPJG22xTdaNHcopdt4Eud0prWUgQxZf2kUBbCroXG3DQJXqy0yQkgFro2J8LyUHjnZc8y3Q/Ia2YU4vnaRYezaa6PesMbdErH9h88y5XXL7BpbhxfQ6cUVoYVb33VOsyEx34+4GNvm+VdZ81zxKZxAH76L/u5+OuPc+cjyty6Pr6OzZe0iE9op5qhDVyudmUyOkRiY5Jpbtgxr0a3A9tvW2F5UHPzAxXjYwWqgisaQaTlkSNJj9dQynYtFzyzAB0XGNsrXlAwv64XS23QA//3v+zn49fsZGZ6LKC9E6raMz8lnHfqLCLG+a/dSFEE0nXfo4v8xY27+Kub9zOsSuZm+lS1RgtNWqcu2TxLJknbjSibsteYl5bYk4VT65eOu54wbntohfFuQbcMYkMRVVhrk/O4AZKGG8zolI5+J4ijg5HnrJeM48QxqjzdThA7f/tLT2JFj1KCEVKWwv6BcsFZ0xwy12dUeUQce/cN+JO/eYKrrj/ActVhZqrPVC/0Ei7PFdEAn1nLXw4b7lrdpIuEKLCq7DUlORnUh1ra7zjWTXXolC6anRbHWdZ6/Wn3ffL8kpCqRu2h65RTjxuLCOyoa88Hv/woT+8vmOg5ao0Amng+ysJyRbcTImV+3Rgff9cxfP63j2Cs5yiLqPyskfAbIyfLX9qS0dVwDQbQvEE2FxpzNXluEmWw/HCxYkjL/bC2ptASJS3u9HBkHL6h4IQj+qEGl8Invv44N99b87z1Y6xWsfwiqIepvuMbNy1y3W0LHLmx5NjNXU48coyXHzPBzn0Vda2NdZ4bepeNWLOG+oZplXDYkq39TITi7qTxtTQfkAwGa091WSxXaQzCrRmk0GxGto1QcIVjsOp5xVE9+t0SEP78hmf42veX2Dg3xqhu6HqwH0ML3uuW7Fo2nry/5oc7Rni/gNYVZsaGdWOo1xx7wS12eSxL4uG61Na2DNrUFpTWMj2CKWKZkBUtH9hi95Vqqlhr+qM18yHZRk8SlGRLCpTTXtQHhNt27OOTf7Gbudk+XkPj04y5uSTpgSndQuhNFKxWBSc9v+C3zpxldbXmM9/ayUjLwF802eSh9RVt2V0Wnyv2NaHC+1C6s82M4bNqkqxlWhKyJGMR8+1Zvfa4YdTc4jRHLo+mVJUx3Vde95IJdu8b8sGvPEXZ7VLGCYwsaWlserQBVI2jb8NVZW5CeOvpGzj7lFmq2pMc82CS1KG8abLdtVkgjWWeLU4zSoukR1XiAKTlQUbJMzo5OHM0hNQo1rqe8cMa/ShFTxAhRxVc/I1neeyZITuXS9ZNldQ+ucyKSTOQJfiYC4aoIC4kW62hNB9YqoPLJIpomkchzyslV4v2RJIlNahxNErTRr/P7plYNkoShbTWnFD64ywytix6adEqaft0GJ1Owff+eUTphJnJTmBsJIFGmrEb85jEoackZmZjNmh+zjUGZz7ZZjSxJewkih+UpuBIuag0WQTBxPrsoJG3xnVqmaPNYfuYX4kCV3XYsCBggljwBqQIlFow1k8HWlx7pSzC5og1+l/o75tSLC7827nQAle1ZXe4kDQsHVheY+NbHra0OIkWfCdZ8/yCJSpsjW1EM8hMayZIaE9gavSIQsu7NAzd3LGHdqkqz+4Fnzcv8H8fPUHLoZnH45Jw4SV4E8mUydw9oHzpjP1LynGbJ1GDlYFnNDI6PcEZ+FY3m3AnPG2B4RGrc8q2fc4S9XkmN5ePPKbWGppo+35JkvJGpxRuunuFd71+HWe+bB1ffr9y58MVvdLltEm8O43WWLvUWsPZ7WCeao36XNXGoetL3v2GeZzAP965l8UVmO+BjzwlWXlxPLZlyEjT4MU5xjyAefJHn7Taijgb1CpnXuPFhMgH4qC0JWERl1voA8urfPTN47z/jZv4//H1Tzv28JuffoSR9egWRYNPse6rNXPI6RjFpNl0cYTh9xGlE92DddebeRNDNM/gNSeUXKHUXQfgDK2mqmdirOSz313mJ488zrkvn2B+phMFj6zEt6xj1k5ysXayq+3j5aYm/nCwWnPrTw9w9fV7GWkn6wWSAY8WyUn+hqwdf0mRAnTwi6WoPSiuWI8mz7OxnMMD+LjgZiawGWGVvEmT4x2uu6vif9y5Kziurb4iqawW5/YSQ8wVtP3zNEGOy91bdOxR7xnVMDXZp19KvnugtGeR2/wkiiwS1kEkaE5RKUsnZg+XHVffVkl5qlojiaRWUohjqIkAJd4s1mgC1kTJ7ESB0sd8MwZi7cWmGBXJ5CZZY80s0UGCbKtPSQMRvg4XNUTSlMhaFxhLUng0QPKli1CxTMxECgS93U25wfcYLWMmjjgdkromiQvUpJoRXRpr+ZLesqTu1TDfMENLmnycTUhz1WkKxZI8Zc1Fq2aaI7a2EQjVfBi78Q3lTqMwmml6rCpxJjfdKWgqQh6pc05HTPTq77lPHTG8RXSww4oxLNyCatX/VmuqqUy6fFOkmdAMq5PUG6T5IU0aXGtExULvbqkdy+PzyZRNXL11AHGT270+RmCIcQaJvGmEsidgUmDSUPo0KSlFH2dLD50+99RN7uQPnFz1Cv8l5zpiFqzH4LGvtcysdTsktZqqafzMZ7PRWkMVgU1KdmYkydKWeki3Zg4v3ftZM6ov2hrRTxPm+pxBqKCFWLbIA0FzeXw/tfImpq7oy1jHrrj88vMHjq3mfvmEztXF6q4HKcZLU69pp8NdAI+15oKLPKoauVXLPcoTpmsGK4M7q8mCa8vSke5mI6KFnV6bRiydcQa2PLhFngHI43vSasxTJKdmS0yl7BdFveeJI3vP/ClsdW7Lvci2C14wnClHHyisxsQp1lzfUE8sD2EB3qzVDUjWEpLHmAct1NphB15b0yXxI+LfKQ3UmwlOgxCbSE0WYrJ00VKf8zWbNKvkMl6p1q3RH0woteNEpsYH//Fvr/q1RbacGIIrXSB65X+65yPD3mGfrVcXKtSXZi7oM6I5P9NFybVlLXH/g8dhw3xKGFmJE2hJbuNg2I5lV0NkeVt7HyholGu9S2lXjFYT1uqw4vSImJnUZX+6M6ZPffqevzztknSR0gFs3y7+jK0/KG//4xd/rj985r8VnamO4QzBp0Emi45qHk3Jc4BGthBM2pdhcoPSiGNuzeLXXJJM6USa83O5cZEoadOi1JIvVQTkD6JLczBhNMbFllW06E52uvUzX9nRWvxzb47GF1550X3/ZYWJP6DoOa2WfVyca2azyYMG6pv7wO08zhNm6W6PRTJysGYYF9FUFJrLlW2OQHsMTvJYb2qbEVqSXb50q+LGygJPTxa23vftUy81zDWjH62LkwBsF88WK27/wvGXzbH3jNIv31F2pwrXmSwMEbRWMVUzUSw8pjgXQ9IF1Feyohy62zSfm26eSL7/Q/sWjCU3R9aMZzc4wpo7gsnCi42bmXoTMxXEhwow5srOdNmV4Y6Z3r433vvtUy+1rWsX/29fno6YYFtxr1647x1D7b135PklivF+mBWuMV/nIp/JjdFMZNLw8kx3zbcrXHg1jee1y622Lk5ZmlKts1nTcH8fJr4A5wpEShDB+WUrhTvHu/XXzzv6nm9s23bB8P/18nRrE64ttm8/P+fJGz52/0sWRp0zV2t7lXpe5I1NILNeXVlrqz9Q4p3fteVLkDCknPNYWjdFNbb90rr50WKGRqblok2agKd0aoIsCLarEHu4LPT2mTFu+F9/dsqtXvN1+IK4loO//i9UPQc1muQV3AAAAABJRU5ErkJggg=="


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
    # 取消请求标志：运行中由取消按钮置 True，核心循环在检查点读取并中断任务。
    cancel = {"requested": False}
    # 输出目录：None 表示默认（源文件同级，由底层自动命名/建子目录）。
    output_dir: dict[str, Optional[str]] = {"path": None}

    # ---------- 控件定义 ----------
    title_text = ft.Text("FileQuickBox", size=20, weight=ft.FontWeight.BOLD)
    logo_image = ft.Image(
        src_base64=LOGO_ICON_BASE64, width=28, height=28, fit=ft.ImageFit.CONTAIN,
    )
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

    def _set_tools_status(
        message: str, color: str = ft.Colors.ON_SURFACE
    ) -> None:
        tools_status.value = message
        tools_status.color = color
        page.update()

    def _request_tools_cancel(_):
        """弹窗内取消当前文件工具任务。"""
        if busy["running"] and not cancel["requested"]:
            cancel["requested"] = True
            message = "正在取消…"
            status_text.value = message
            status_text.color = ft.Colors.ORANGE
            _set_tools_status(message, ft.Colors.ORANGE)

    def _open_file_tools(_):
        if busy["running"]:
            return
        if not tools_dialog.open:
            page.open(tools_dialog)

    def _close_file_tools(_):
        if busy["running"]:
            _set_tools_status("任务正在运行，请等待完成或先取消。", ft.Colors.ORANGE)
            return
        page.close(tools_dialog)

    def _copy_tools_result(_):
        value = tools_result.value or ""
        if not value:
            _set_tools_status("暂无可复制的结果。", ft.Colors.ORANGE)
            return
        try:
            page.set_clipboard(value)
        except Exception as exc:
            _set_tools_status(f"复制失败：{exc}", ft.Colors.RED)
            return
        _set_tools_status("已复制到剪贴板。", ft.Colors.GREEN)

    def _update_tools_progress(done: int, total: int, name: str) -> None:
        tools_progress.value = done / total if total else 0
        tools_status.value = f"正在处理 {done}/{total}：{name}"
        tools_status.color = ft.Colors.ON_SURFACE
        page.update()

    def _run_batch_rename():
        if busy["running"]:
            return
        busy["running"] = True
        cancel["requested"] = False
        _set_buttons_enabled(False)
        tools_progress.visible = True
        tools_progress.value = 0
        tools_result.value = ""
        tools_copy_btn.disabled = True
        _set_tools_status("准备重命名…", ft.Colors.OUTLINE)
        try:
            alive = _guard_existing()
            try:
                start_index = int((rename_start.value or "").strip())
            except ValueError as exc:
                raise file_ops.FileOpError("起始序号必须是整数。") from exc
            pattern = rename_pattern.value or ""
            results = file_ops.batch_rename(
                [str(item["path"]) for item in alive],
                pattern,
                start_index,
                on_progress=_update_tools_progress,
                should_cancel=lambda: cancel["requested"],
            )
            if not results:
                _set_tools_status("模板未改变任何文件名。", ft.Colors.ORANGE)
                return

            rename_map = {
                os.path.normcase(os.path.abspath(item.old_path)): item.new_path
                for item in results
            }
            for item in selected:
                key = os.path.normcase(os.path.abspath(str(item["path"])))
                new_path = rename_map.get(key)
                if new_path:
                    item["path"] = new_path
                    item["name"] = Path(new_path).name

            tools_result.value = "\n".join(
                f"{Path(item.old_path).name} → {Path(item.new_path).name}"
                for item in results
            )
            tools_copy_btn.disabled = False
            _set_tools_status(
                f"✔ 已重命名 {len(results)} 个条目。", ft.Colors.GREEN
            )
            last_output.value = results[0].new_path
            last_output.visible = True
            open_btn.visible = True
            _refresh_list()
        except TaskCanceledError:
            _set_tools_status("⏹ 任务已取消，文件名未改变或已恢复。", ft.Colors.ORANGE)
        except file_ops.FileOpError as exc:
            _set_tools_status(f"✘ {exc}", ft.Colors.RED)
        except archive.ArchiveError as exc:
            _set_tools_status(f"✘ {exc}", ft.Colors.RED)
        except Exception as exc:
            _set_tools_status(f"✘ 未知错误：{exc}", ft.Colors.RED)
        finally:
            busy["running"] = False
            cancel["requested"] = False
            _set_buttons_enabled(True)
            tools_progress.visible = False
            page.update()

    def _run_hash_files():
        if busy["running"]:
            return
        busy["running"] = True
        cancel["requested"] = False
        _set_buttons_enabled(False)
        tools_progress.visible = True
        tools_progress.value = 0
        tools_result.value = ""
        tools_copy_btn.disabled = True
        _set_tools_status("准备计算哈希…", ft.Colors.OUTLINE)
        try:
            alive = _guard_existing()
            algorithm = hash_algorithm.value or "sha256"
            results = file_ops.hash_files(
                [str(item["path"]) for item in alive],
                algorithm,
                on_progress=_update_tools_progress,
                should_cancel=lambda: cancel["requested"],
            )
            label = file_ops.HASH_ALGORITHMS[algorithm]
            if len(results) == 1:
                tools_result.value = (
                    f"{Path(results[0].path).name}\n{label}: {results[0].digest}"
                )
            else:
                tools_result.value = "\n".join(
                    f"{Path(item.path).name}\t{label}\t{item.digest}"
                    for item in results
                )
            tools_copy_btn.disabled = False
            _set_tools_status(
                f"✔ 已完成 {len(results)} 个文件的 {label} 计算。",
                ft.Colors.GREEN,
            )
        except TaskCanceledError:
            _set_tools_status("⏹ 任务已取消。", ft.Colors.ORANGE)
        except file_ops.FileOpError as exc:
            _set_tools_status(f"✘ {exc}", ft.Colors.RED)
        except archive.ArchiveError as exc:
            _set_tools_status(f"✘ {exc}", ft.Colors.RED)
        except Exception as exc:
            _set_tools_status(f"✘ 未知错误：{exc}", ft.Colors.RED)
        finally:
            busy["running"] = False
            cancel["requested"] = False
            _set_buttons_enabled(True)
            tools_progress.visible = False
            page.update()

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
        cancel["requested"] = False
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
            zip_path = archive.compress(
                inputs, out_zip, on_progress=_update_progress,
                should_cancel=lambda: cancel["requested"],
            )
            progress.value = 1
            _set_status(f"✔ 压缩完成：{zip_path}", ft.Colors.GREEN)
            last_output.value = zip_path
            last_output.visible = True
            open_btn.visible = True
        except TaskCanceledError:
            _set_status("⏹ 任务已取消", ft.Colors.ORANGE)
        except archive.ArchiveError as exc:
            _set_status(f"✘ {exc}", ft.Colors.RED)
        except Exception as exc:  # 兜底，避免线程内异常静默
            _set_status(f"✘ 未知错误：{exc}", ft.Colors.RED)
        finally:
            busy["running"] = False
            cancel["requested"] = False
            _set_buttons_enabled(True)
            progress.visible = False
            page.update()

    def _run_extract():
        busy["running"] = True
        cancel["requested"] = False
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
                    files = archive.extract(
                        ap, dest, on_progress=_update_progress,
                        should_cancel=lambda: cancel["requested"],
                    )
                else:
                    files = archive.extract_tar(
                        ap, dest, on_progress=_update_progress,
                        should_cancel=lambda: cancel["requested"],
                    )
                last_extracted = dest
                status_text.value = f"已解压 {idx}/{len(archives)}：{len(files)} 个文件"
                page.update()
            progress.value = 1
            _set_status(f"✔ 解压完成：{last_extracted}", ft.Colors.GREEN)
            last_output.value = last_extracted
            last_output.visible = True
            open_btn.visible = True
        except TaskCanceledError:
            _set_status("⏹ 任务已取消", ft.Colors.ORANGE)
        except archive.ArchiveError as exc:
            _set_status(f"✘ {exc}", ft.Colors.RED)
        except Exception as exc:
            _set_status(f"✘ 未知错误：{exc}", ft.Colors.RED)
        finally:
            busy["running"] = False
            cancel["requested"] = False
            _set_buttons_enabled(True)
            progress.visible = False
            page.update()

    def _run_convert():
        busy["running"] = True
        cancel["requested"] = False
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
            result = converter.run(
                paths, output_dir["path"], _update_progress,
                lambda: cancel["requested"],
            )

            progress.value = 1
            last_output.value = result.open_target
            _set_status(result.summary, ft.Colors.GREEN)
            last_output.visible = True
            open_btn.visible = True
        except TaskCanceledError:
            _set_status("⏹ 任务已取消", ft.Colors.ORANGE)
        except convert.ConvertError as exc:
            _set_status(f"✘ {exc}", ft.Colors.RED)
        except archive.ArchiveError as exc:
            _set_status(f"✘ {exc}", ft.Colors.RED)
        except Exception as exc:  # 兜底，避免线程内异常静默
            _set_status(f"✘ 未知错误：{exc}", ft.Colors.RED)
        finally:
            busy["running"] = False
            cancel["requested"] = False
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
        tools_btn.disabled = not enabled
        convert_btn.disabled = not enabled
        target_dropdown.disabled = not enabled
        out_pick_btn.disabled = not enabled
        out_clear_btn.disabled = not enabled
        rename_pattern.disabled = not enabled
        rename_start.disabled = not enabled
        rename_btn.disabled = not enabled
        hash_algorithm.disabled = not enabled
        hash_btn.disabled = not enabled
        # 取消按钮仅在任务运行中出现并保持可用
        cancel_btn.visible = not enabled
        cancel_btn.disabled = False
        tools_cancel_btn.visible = not enabled
        tools_cancel_btn.disabled = False
        if enabled:
            # 任务结束后不能无条件启用转换按钮，应按当前勾选内容重新计算。
            _refresh_convert_options()

    def open_output_folder(_):
        if not last_output.value:
            return
        ok, msg = reveal_path(last_output.value)
        if not ok:
            _set_status(msg, ft.Colors.RED)

    def _request_cancel(_):
        """运行中点击取消：置位取消标志；核心循环在检查点读取后中断。"""
        if busy["running"] and not cancel["requested"]:
            cancel["requested"] = True
            _set_status("正在取消…", ft.Colors.ORANGE)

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
    tools_btn = ft.TextButton(
        "文件工具",
        icon=ft.Icons.BUILD_OUTLINED,
        on_click=_open_file_tools,
    )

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
        hint_text="选择图片、PDF、文本或 Word 后可选格式",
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

    cancel_btn = ft.OutlinedButton(
        "取消任务",
        icon=ft.Icons.STOP_CIRCLE_OUTLINED,
        visible=False,
        on_click=_request_cancel,
    )

    rename_pattern = ft.TextField(
        label="重命名模板",
        value="{name}_{index:02d}",
        dense=True,
        helper_text="可用 {name}、{index}；文件扩展名会自动保留",
    )
    rename_start = ft.TextField(
        label="起始序号",
        value="1",
        width=110,
        dense=True,
        keyboard_type=ft.KeyboardType.NUMBER,
    )
    rename_btn = ft.FilledButton(
        "开始重命名",
        icon=ft.Icons.DRIVE_FILE_RENAME_OUTLINE,
        on_click=lambda _: page.run_thread(_run_batch_rename),
    )
    hash_algorithm = ft.Dropdown(
        label="哈希算法",
        value="sha256",
        width=150,
        options=[
            ft.dropdown.Option(key, label)
            for key, label in file_ops.HASH_ALGORITHMS.items()
        ],
    )
    hash_btn = ft.FilledButton(
        "计算哈希",
        icon=ft.Icons.FINGERPRINT,
        on_click=lambda _: page.run_thread(_run_hash_files),
    )
    tools_status = ft.Text("", size=12)
    tools_progress = ft.ProgressBar(value=0, visible=False)
    tools_result = ft.TextField(
        label="处理结果",
        multiline=True,
        min_lines=4,
        max_lines=8,
        read_only=True,
    )
    tools_copy_btn = ft.TextButton(
        "复制结果",
        icon=ft.Icons.CONTENT_COPY,
        disabled=True,
        on_click=_copy_tools_result,
    )
    tools_cancel_btn = ft.TextButton(
        "取消任务",
        icon=ft.Icons.STOP_CIRCLE_OUTLINED,
        visible=False,
        on_click=_request_tools_cancel,
    )

    tools_dialog = ft.AlertDialog(
        modal=True,
        scrollable=True,
        title=ft.Text("文件工具"),
        content=ft.Container(
            width=410,
            content=ft.Column(
                controls=[
                    ft.Text(
                        "仅处理当前勾选且仍存在的文件或文件夹。",
                        size=12,
                        color=ft.Colors.OUTLINE,
                    ),
                    ft.Text("批量重命名", size=14, weight=ft.FontWeight.W_600),
                    rename_pattern,
                    ft.Row(
                        controls=[rename_start, rename_btn],
                        spacing=10,
                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                    ),
                    ft.Divider(height=1),
                    ft.Text("文件哈希", size=14, weight=ft.FontWeight.W_600),
                    ft.Row(
                        controls=[hash_algorithm, hash_btn],
                        spacing=10,
                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                    ),
                    tools_result,
                    ft.Row(
                        controls=[tools_copy_btn],
                        alignment=ft.MainAxisAlignment.END,
                    ),
                    tools_progress,
                    tools_status,
                ],
                tight=True,
                spacing=10,
            ),
        ),
        actions=[
            tools_cancel_btn,
            ft.TextButton("关闭", on_click=_close_file_tools),
        ],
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
                ft.Row(controls=[logo_image, title_text, about_btn], spacing=8),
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
            ft.Row(controls=[tools_btn, clear_btn], spacing=0),
        ], alignment=ft.MainAxisAlignment.SPACE_BETWEEN),
        ft.Container(content=file_list, expand=1,
                     border=ft.border.all(1, ft.Colors.OUTLINE_VARIANT),
                     border_radius=12, padding=8),
        ft.Row(controls=[compress_btn, extract_btn], spacing=10),
        ft.Text("格式转换", size=14, weight=ft.FontWeight.W_600),
        ft.Row(controls=[target_dropdown, convert_btn], spacing=10),
        ft.Row(controls=[cancel_btn], alignment=ft.MainAxisAlignment.CENTER),
        progress,
        status_text,
        ft.Row(controls=[last_output, open_btn], spacing=8,
               alignment=ft.MainAxisAlignment.SPACE_BETWEEN),
    )

    _refresh_list()


if __name__ == "__main__":
    ft.app(target=main)
