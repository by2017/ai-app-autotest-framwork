"""图像预处理工具 - 提升OCR识别率"""

import numpy as np
from PIL import Image, ImageEnhance, ImageFilter


def enhance_for_ocr(img: Image.Image, scale: float = 2.0) -> Image.Image:
    """
    图像预处理提升OCR识别率

    Args:
        img: 原始图片
        scale: 放大倍率 (小字体需要)
    """
    # 1. 放大 (提升小字识别率)
    if scale != 1.0:
        new_size = (int(img.width * scale), int(img.height * scale))
        img = img.resize(new_size, Image.LANCZOS)

    # 2. 提升对比度
    enhancer = ImageEnhance.Contrast(img)
    img = enhancer.enhance(1.5)

    # 3. 锐化
    img = img.filter(ImageFilter.SHARPEN)

    return img


def crop_region(img: Image.Image, x: int, y: int, w: int, h: int) -> Image.Image:
    """裁剪指定区域"""
    return img.crop((x, y, x + w, y + h))


def crop_bottom_half(img: Image.Image) -> Image.Image:
    """裁剪下半屏 (输入区域通常在下方)"""
    h = img.height
    return img.crop((0, h // 2, img.width, h))


def crop_top_half(img: Image.Image) -> Image.Image:
    """裁剪上半屏"""
    return img.crop((0, 0, img.width, img.height // 2))


def to_grayscale(img: Image.Image) -> Image.Image:
    """转灰度"""
    return img.convert("L")
