"""OCR引擎 - 轻量级文字识别，支持 rapidocr / tesseract"""

import re
from dataclasses import dataclass
from typing import Optional
from pathlib import Path

from PIL import Image
import numpy as np
from loguru import logger

from core.config import config


@dataclass
class OCRResult:
    """单条OCR识别结果"""
    text: str
    confidence: float
    bbox: list[tuple[int, int]]   # 四个角坐标 [(x1,y1), (x2,y2), (x3,y3), (x4,y4)]

    @property
    def center(self) -> tuple[int, int]:
        """计算中心点坐标"""
        xs = [p[0] for p in self.bbox]
        ys = [p[1] for p in self.bbox]
        return (sum(xs) // 4, sum(ys) // 4)

    @property
    def x(self) -> int:
        return self.center[0]

    @property
    def y(self) -> int:
        return self.center[1]

    @property
    def width(self) -> int:
        xs = [p[0] for p in self.bbox]
        return max(xs) - min(xs)

    @property
    def height(self) -> int:
        ys = [p[1] for p in self.bbox]
        return max(ys) - min(ys)


class OCREngine:
    """OCR识别引擎"""

    def __init__(self):
        ocr_cfg = config.ocr_config
        self.confidence_threshold = ocr_cfg.get("confidence_threshold", 0.6)
        self._engine = None
        self._engine_type = ocr_cfg.get("engine", "rapid")
        self._init_engine(ocr_cfg)

    def _init_engine(self, ocr_cfg: dict):
        """延迟初始化OCR引擎"""
        if self._engine_type == "rapid":
            try:
                from rapidocr_onnxruntime import RapidOCR
                self._engine = RapidOCR(
                    det_use_cuda=False,
                    cls_use_cuda=False,
                    rec_use_cuda=False,
                )
                logger.info("OCR引擎初始化完成: RapidOCR (ONNX)")
            except ImportError:
                logger.error("rapidocr-onnxruntime 未安装，请执行: pip install rapidocr-onnxruntime")
                raise
        else:
            raise ValueError(f"不支持的OCR引擎: {self._engine_type}")

    def recognize(self, image_input, region: tuple = None) -> list[OCRResult]:
        """
        识别图片中的文字

        Args:
            image_input: PIL.Image对象 / 图片文件路径 / numpy数组
            region: (x, y, w, h) 可选，只识别指定区域

        Returns:
            OCRResult列表，按置信度过滤
        """
        # 统一转为numpy数组
        if isinstance(image_input, (str, Path)):
            img = np.array(Image.open(image_input))
        elif isinstance(image_input, Image.Image):
            img = np.array(image_input)
        elif isinstance(image_input, np.ndarray):
            img = image_input
        else:
            raise TypeError(f"不支持的图片类型: {type(image_input)}")

        # 区域裁剪
        offset_x, offset_y = 0, 0
        if region:
            x, y, w, h = region
            offset_x, offset_y = x, y
            img = img[y:y+h, x:x+w]

        # OCR识别
        result, _ = self._engine(img)
        if not result:
            return []

        # 解析结果: [[bbox, text, confidence], ...]
        ocr_results = []
        for item in result:
            bbox_raw, text, confidence = item
            if confidence < self.confidence_threshold:
                continue
            # 坐标偏移修正 (裁剪区域)
            bbox = [(int(p[0]) + offset_x, int(p[1]) + offset_y) for p in bbox_raw]
            ocr_results.append(OCRResult(
                text=text.strip(),
                confidence=round(confidence, 3),
                bbox=bbox,
            ))

        logger.debug(f"OCR识别到 {len(ocr_results)} 条文本")
        return ocr_results

    def find_text(
        self,
        image_input,
        target: str,
        region: tuple = None,
        fuzzy: bool = False,
        regex: bool = False,
    ) -> Optional[OCRResult]:
        """
        在图片中查找指定文本

        Args:
            image_input: 图片
            target: 目标文本
            region: 搜索区域
            fuzzy: 模糊匹配 (包含关系)
            regex: 正则匹配

        Returns:
            匹配的OCRResult，未找到返回None
        """
        results = self.recognize(image_input, region)

        for r in results:
            if regex and re.search(target, r.text):
                return r
            elif fuzzy and target in r.text:
                return r
            elif r.text == target:
                return r

        return None

    def find_all_text(
        self,
        image_input,
        target: str,
        region: tuple = None,
        fuzzy: bool = True,
    ) -> list[OCRResult]:
        """查找所有匹配文本"""
        results = self.recognize(image_input, region)
        matched = []
        for r in results:
            if fuzzy and target in r.text:
                matched.append(r)
            elif r.text == target:
                matched.append(r)
        return matched


# 全局单例
ocr_engine: Optional[OCREngine] = None


def get_ocr() -> OCREngine:
    global ocr_engine
    if ocr_engine is None:
        ocr_engine = OCREngine()
    return ocr_engine
