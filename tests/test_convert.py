"""
文件转换核心模块的自动化测试（unittest）。

运行方式（在项目根目录）：
    python -m unittest discover -s tests -v
"""

from __future__ import annotations

import shutil
import sys
import tempfile
import unittest
from pathlib import Path

import pymupdf
from PIL import Image

# 把项目根目录加入导入路径，保证 `core` 包可被找到
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core import convert  # noqa: E402
from core.errors import TaskCanceledError  # noqa: E402


def _make_image(path: Path, color: tuple[int, int, int], size: tuple[int, int] = (80, 60)) -> None:
    Image.new("RGB", size, color).save(path)


class TestConvert(unittest.TestCase):
    def setUp(self) -> None:
        """每个用例前创建独立临时目录与两张测试图。"""
        self.tmp = Path(tempfile.mkdtemp())
        self.img1 = self.tmp / "one.png"
        self.img2 = self.tmp / "two.png"
        _make_image(self.img1, (120, 160, 200))
        _make_image(self.img2, (200, 120, 160))
        self.images = [str(self.img1), str(self.img2)]

    def tearDown(self) -> None:
        """每个用例后清理临时目录，避免在系统 Temp 残留垃圾。"""
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_convert_images_to_each_format(self) -> None:
        """PNG 可转成已支持的图片格式，产物能被 Pillow 重新打开。"""
        for fmt, ext in [
            ("JPEG", ".jpg"), ("WEBP", ".webp"), ("BMP", ".bmp"),
            ("TIFF", ".tiff"), ("GIF", ".gif"), ("ICO", ".ico"),
            ("AVIF", ".avif"), ("TGA", ".tga"), ("PCX", ".pcx"),
            ("PPM", ".ppm"), ("QOI", ".qoi"),
        ]:
            outputs = convert.convert_images(self.images, fmt)
            self.assertEqual(len(outputs), 2)
            for out in outputs:
                self.assertTrue(Path(out).exists())
                self.assertTrue(out.lower().endswith(ext))
                with Image.open(out) as im:
                    im.verify()

    def test_new_image_formats_can_be_used_as_inputs(self) -> None:
        """新增格式既可输出，也能重新读取并继续转换。"""
        for fmt, ext in [
            ("TGA", ".tga"), ("PCX", ".pcx"), ("PPM", ".ppm"), ("QOI", ".qoi"),
        ]:
            source = convert.convert_images([str(self.img1)], fmt)[0]
            self.assertTrue(source.lower().endswith(ext))
            output = convert.convert_images([source], "PNG")[0]
            with Image.open(output) as im:
                im.verify()

    def test_new_formats_normalize_palette_and_alpha_modes(self) -> None:
        """不支持透明度的 PCX / PPM 应铺白底，QOI 应保留透明通道。"""
        rgba = self.tmp / "transparent.png"
        rgba_image = Image.new("RGBA", (2, 1), (20, 40, 60, 255))
        rgba_image.putpixel((0, 0), (1, 2, 3, 0))
        rgba_image.save(rgba)

        palette = self.tmp / "palette.png"
        palette_image = Image.new("P", (2, 1))
        palette_image.putpalette([255, 0, 0, 0, 255, 0] + [0] * 762)
        palette_image.putdata([0, 1])
        palette_image.save(palette)

        transparent_palette = self.tmp / "transparent_palette.png"
        palette_image.info["transparency"] = 0
        palette_image.save(transparent_palette)

        for fmt in ("PCX", "PPM"):
            output = convert.convert_images([str(rgba)], fmt)[0]
            with Image.open(output) as im:
                self.assertEqual(im.mode, "RGB")
                self.assertEqual(im.getpixel((0, 0)), (255, 255, 255))

        qoi_rgba = convert.convert_images([str(rgba)], "QOI")[0]
        with Image.open(qoi_rgba) as im:
            self.assertEqual(im.mode, "RGBA")
            self.assertEqual(im.getpixel((0, 0))[3], 0)

        qoi_output = convert.convert_images([str(palette)], "QOI")[0]
        with Image.open(qoi_output) as im:
            self.assertEqual(im.mode, "RGB")
            self.assertEqual(im.getpixel((0, 0)), (255, 0, 0))

        transparent_qoi = convert.convert_images([str(transparent_palette)], "QOI")[0]
        with Image.open(transparent_qoi) as im:
            self.assertEqual(im.mode, "RGBA")
            self.assertEqual(im.getpixel((0, 0))[3], 0)

    def test_images_to_pdf_two_pages(self) -> None:
        """两张图片合并后应得到一个两页 PDF。"""
        pdf = convert.images_to_pdf(self.images)
        self.assertTrue(Path(pdf).exists())
        doc = pymupdf.open(pdf)
        self.assertEqual(doc.page_count, 2)
        doc.close()

    def test_pdf_to_images_roundtrip(self) -> None:
        """PDF 逐页渲染应得到与页数一致的图片，且尺寸非零。"""
        pdf = convert.images_to_pdf(self.images)
        outputs = convert.pdf_to_images(pdf, "PNG", dpi=120)
        self.assertEqual(len(outputs), 2)
        for out in outputs:
            self.assertTrue(Path(out).exists())
            with Image.open(out) as im:
                self.assertGreater(im.width, 0)
                self.assertGreater(im.height, 0)

    def test_non_image_rejected(self) -> None:
        """传入非图片文件应抛出业务错误。"""
        txt = self.tmp / "note.txt"
        txt.write_text("not an image", encoding="utf-8")
        with self.assertRaises(convert.ConvertError):
            convert.convert_images([str(txt)], "JPEG")

    def test_missing_path_rejected(self) -> None:
        """不存在的路径应抛出业务错误。"""
        with self.assertRaises(convert.ConvertError):
            convert.images_to_pdf([str(self.tmp / "nope.png")])

    def test_bad_pdf_rejected(self) -> None:
        """伪造的损坏 PDF 应被拒绝。"""
        fake = self.tmp / "fake.pdf"
        fake.write_text("this is not a pdf", encoding="utf-8")
        with self.assertRaises(convert.ConvertError):
            convert.pdf_to_images(str(fake))

    def test_invalid_target_format_rejected(self) -> None:
        """不支持的图片目标格式应抛出业务错误。"""
        with self.assertRaises(convert.ConvertError):
            convert.convert_images(self.images, "XYZ")

    def test_duplicate_output_not_overwritten(self) -> None:
        """重复转换同名输出应自动加后缀，两份产物都保留。"""
        first = convert.convert_images([str(self.img1)], "JPEG")
        second = convert.convert_images([str(self.img1)], "JPEG")
        self.assertNotEqual(first[0], second[0])
        self.assertTrue(Path(first[0]).exists())
        self.assertTrue(Path(second[0]).exists())

    def test_convert_images_canceled(self) -> None:
        """取消回调置位时，逐图循环应在检查点中断并抛取消异常。"""
        with self.assertRaises(TaskCanceledError):
            convert.convert_images(self.images, "PNG", should_cancel=lambda: True)


if __name__ == "__main__":
    unittest.main()
