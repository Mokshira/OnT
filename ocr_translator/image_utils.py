from __future__ import annotations

import base64
import hashlib
from io import BytesIO

from PIL import Image
from PyQt6.QtGui import QImage


def image_to_base64(image: Image.Image) -> str:
    """文字截图兼顾上传体积，复杂大图优先编码速度；始终无损编码原图。"""
    level = 3
    if image.width * image.height >= 1_000_000:
        # 小样本只用于估计颜色丰富度，不对整图统计颜色或改变提交的像素。
        sample = image.resize((32, 32), Image.Resampling.NEAREST)
        if sample.getcolors(256) is None:
            level = 2
    with BytesIO() as buffer:
        image.save(buffer, format="PNG", compress_level=level)
        return base64.b64encode(buffer.getbuffer()).decode("ascii")


def _pixels(image: QImage) -> memoryview:
    """只读借用像素，不触发 Qt 写时复制；调用方需保持 image 存活。"""
    ptr = image.constBits()
    ptr.setsize(image.sizeInBytes())
    return memoryview(ptr)


def qimage_to_pil_image(qimage: QImage) -> Image.Image:
    """生成独立的 RGB 图片，避免先复制整块 RGBA 字节再转 RGB。"""
    if qimage.isNull():
        raise ValueError("图片数据无效。")
    rgbx = qimage.convertToFormat(QImage.Format.Format_RGBX8888)
    return Image.frombytes(
        "RGB", (rgbx.width(), rgbx.height()), _pixels(rgbx),
        "raw", "RGBX", rgbx.bytesPerLine(), 1,
    )


def prepare_clipboard_image(
    image: QImage, previous_hash: str | None
) -> tuple[Image.Image, str] | None:
    """在 PIL 转换和 PNG 编码前去重；只比较实际提交的 RGB 内容和尺寸。"""
    if image.isNull():
        raise ValueError("剪贴板中的图片数据无效。")
    rgbx = image.convertToFormat(QImage.Format.Format_RGBX8888)
    if rgbx.bytesPerLine() != rgbx.width() * 4:
        # 外部缓冲区可能带有不属于图片内容的行尾填充。
        rgbx = rgbx.copy()
    digest = hashlib.sha256(f"{rgbx.width()}x{rgbx.height()}:".encode("ascii"))
    digest.update(_pixels(rgbx))
    fingerprint = digest.hexdigest()
    if fingerprint == previous_hash:
        return None
    return qimage_to_pil_image(rgbx), fingerprint
