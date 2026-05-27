"""混合定位器 - 四级回退链: 原生 → OpenCV → OCR → LLM

这是整个框架最核心的设计:

    元素定位请求
        │
        ▼
    ① Appium原生定位 (id/xpath/accessibility) → 命中即返回
        │ 未命中
        ▼
    ② OpenCV本地视觉 (模板/特征/颜色/形状) → 命中即返回
        │ 未命中
        ▼
    ③ OCR文字识别 (RapidOCR) → 命中即返回
        │ 未命中
        ▼
    ④ LLM大模型分析 (分析XML+截图) → 最终兜底
        │ 未命中
        ▼
    ⑤ 抛出 NoSuchElementException
"""

from __future__ import annotations

import io
import time
from typing import Optional, Union
from pathlib import Path

import cv2
import numpy as np
from PIL import Image
from appium.webdriver import Remote as WebDriver
from appium.webdriver.common.appiumby import AppiumBy
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import (
    TimeoutException, NoSuchElementException, StaleElementReferenceException
)
from loguru import logger

from core.config import config
from core.ocr_engine import get_ocr, OCRResult
from core.cv_engine import cv_engine, CVMatch, CVRegion
from core.driver import driver_manager


class SmartLocator:
    """智能混合定位器 - 四级回退"""

    def __init__(self, driver: WebDriver = None, app_name: str = None):
        self._driver = driver
        self._app_name = app_name
        self._locators = {}
        self._llm_agent = None  # 延迟初始化
        if app_name:
            self._locators = config.load_locator(app_name)

    @property
    def driver(self) -> WebDriver:
        if self._driver:
            return self._driver
        return driver_manager.driver

    def load_page(self, page_name: str) -> dict:
        """加载页面定位器配置"""
        pages = self._locators.get("pages", {})
        return pages.get(page_name, {})

    def find_element(
        self,
        locator: dict = None,
        by: str = None,
        value: str = None,
        timeout: int = None,
        ocr_text: str = None,
        ocr_fuzzy: bool = True,
        template: str = None,
        template_confidence: float = None,
        enable_llm: bool = True,
    ):
        """
        智能查找元素

        方式1: find_element(locator={'id': 'xxx', 'text': 'yyy'})
        方式2: find_element(by='id', value='xxx')
        方式3: find_element(ocr_text='发送')
        方式4: find_element(template='path/to/image.png')  # OpenCV模板匹配
        """
        timeout = timeout or config.timeouts.get("explicit_wait", 15)

        # ── 方式4: OpenCV模板匹配 ──
        if template and not locator and not by and not ocr_text:
            return self._find_by_cv_template(template, template_confidence, timeout)

        # ── 方式3: 纯OCR定位 ──
        if ocr_text and not locator and not by:
            return self._find_with_fallback(
                target_text=ocr_text,
                timeout=timeout,
                ocr_fuzzy=ocr_fuzzy,
                enable_llm=enable_llm,
            )

        # ── 方式1: 原生定位 ──
        if locator:
            result = self._try_native_locators(locator, timeout=min(timeout, 5))
            if result:
                return result
            # 原生全部失败 → 走回退链
            text = locator.get("text") or locator.get("accessibility_id")
            if text:
                logger.info(f"原生定位失败，进入回退链: '{text}'")
                return self._find_with_fallback(
                    target_text=text,
                    timeout=timeout,
                    ocr_fuzzy=ocr_fuzzy,
                    enable_llm=enable_llm,
                )
            raise NoSuchElementException(f"定位失败: {locator}")

        # ── 方式2: 指定by/value ──
        if by and value:
            return self._find_by_native(by, value, timeout)

        raise ValueError("必须提供 locator / by+value / ocr_text / template 之一")

    # ─── 原生定位 ──────────────────────────────────────────────────

    def _try_native_locators(self, locator: dict, timeout: int = 5):
        """按优先级尝试原生定位策略"""
        strategies = [
            ("accessibility_id", AppiumBy.ACCESSIBILITY_ID),
            ("id", AppiumBy.ID),
            ("xpath", AppiumBy.XPATH),
            ("text", None),
        ]

        for key, by_type in strategies:
            val = locator.get(key)
            if not val:
                continue
            try:
                if key == "text":
                    by_type = AppiumBy.XPATH
                    val = f'//*[@text="{val}"]'
                elem = WebDriverWait(self.driver, timeout).until(
                    EC.presence_of_element_located((by_type, val))
                )
                logger.debug(f"原生定位成功: {key}={locator.get(key)}")
                return elem
            except (TimeoutException, NoSuchElementException):
                continue
        return None

    def _find_by_native(self, by: str, value: str, timeout: int):
        """原生定位"""
        by_map = {
            "id": AppiumBy.ID,
            "xpath": AppiumBy.XPATH,
            "accessibility_id": AppiumBy.ACCESSIBILITY_ID,
            "class": AppiumBy.CLASS_NAME,
            "text": AppiumBy.XPATH,
        }
        by_type = by_map.get(by, by)
        if by == "text":
            value = f'//*[@text="{value}"]'
        return WebDriverWait(self.driver, timeout).until(
            EC.presence_of_element_located((by_type, value))
        )

    # ─── 四级回退链 ────────────────────────────────────────────────

    def _find_with_fallback(
        self,
        target_text: str,
        timeout: int,
        ocr_fuzzy: bool = True,
        enable_llm: bool = True,
    ):
        """
        四级回退链: 原生(文本) → OpenCV → OCR → LLM
        """
        deadline = time.time() + timeout
        screenshot = None

        while time.time() < deadline:
            # 截图一次，三级复用
            png_bytes = self.driver.get_screenshot_as_png()
            screenshot = Image.open(io.BytesIO(png_bytes))

            # ── Level 2: 原生text定位 (快) ──
            try:
                elem = WebDriverWait(self.driver, 2).until(
                    EC.presence_of_element_located((AppiumBy.XPATH, f'//*[@text="{target_text}"]'))
                )
                logger.debug(f"[L2-原生text] 命中: '{target_text}'")
                return elem
            except (TimeoutException, NoSuchElementException):
                pass

            # ── Level 3: OpenCV (本地, 快) ──
            cv_result = self._try_cv_localization(screenshot, target_text)
            if cv_result:
                logger.info(f"[L3-OpenCV] 命中: '{target_text}' at ({cv_result.x}, {cv_result.y})")
                if config.get("screenshot.on_ocr_action", True):
                    self._save_debug_image(screenshot, cv_result)
                return CVElement(self.driver, cv_result)

            # ── Level 4: OCR (本地, 中速) ──
            ocr_result = get_ocr().find_text(screenshot, target_text, fuzzy=ocr_fuzzy)
            if ocr_result:
                logger.info(f"[L4-OCR] 命中: '{ocr_result.text}' at ({ocr_result.x}, {ocr_result.y})")
                if config.get("screenshot.on_ocr_action", True):
                    self._save_debug_image(screenshot, ocr_result)
                return CVElement(self.driver, ocr_result)

            time.sleep(config.timeouts.get("retry_interval", 1))

        # ── Level 5: LLM (远程, 慢但万能) ──
        if enable_llm:
            logger.info(f"[L5-LLM] 前三级定位失败，调用LLM分析: '{target_text}'")
            llm_result = self._find_by_llm(target_text)
            if llm_result:
                return llm_result

        raise NoSuchElementException(f"四级回退全部失败: '{target_text}'")

    # ─── OpenCV本地视觉 ────────────────────────────────────────────

    def _try_cv_localization(self, screenshot: Image.Image, target_text: str) -> Optional[CVMatch]:
        """
        OpenCV本地视觉定位

        策略:
        1. 如果有模板图片 → 模板匹配
        2. 按颜色特征定位按钮
        3. UI形状检测 + 位置推断
        """
        # 检查是否有配置的模板图片
        templates_dir = Path(__file__).parent.parent / "config" / "templates" / (self._app_name or "")
        if templates_dir.exists():
            # 查找匹配名称的模板图片
            for tpl_file in templates_dir.glob("*.png"):
                tpl_name = tpl_file.stem  # 文件名不含扩展名
                if target_text in tpl_name or tpl_name in target_text:
                    result = cv_engine.find_template(
                        screenshot, str(tpl_file), multi_scale=True
                    )
                    if result:
                        return result

        # UI元素检测 (按钮/输入框形状)
        img_np = cv_engine._to_cv(screenshot)
        regions = cv_engine.detect_ui_elements(img_np)

        # 如果检测到足够多的UI元素，记录数量但不做盲猜
        if regions:
            logger.debug(f"OpenCV检测到 {len(regions)} 个UI元素 (无精确匹配)")

        return None

    def find_by_template(
        self,
        template_path: str,
        confidence: float = None,
        multi_scale: bool = True,
        timeout: int = 10,
    ) -> Optional[CVElement]:
        """
        通过模板图片定位 (显式调用)

        Args:
            template_path: 模板图片路径
            confidence: 置信度阈值
            multi_scale: 多尺度匹配
            timeout: 超时

        用法:
            locator.find_by_template("config/templates/doubao/send_btn.png")
        """
        deadline = time.time() + timeout
        while time.time() < deadline:
            png_bytes = self.driver.get_screenshot_as_png()
            screenshot = Image.open(io.BytesIO(png_bytes))

            result = cv_engine.find_template(
                screenshot, template_path, confidence=confidence, multi_scale=multi_scale
            )
            if result:
                logger.info(f"模板匹配命中: ({result.x}, {result.y}) conf={result.confidence}")
                return CVElement(self.driver, result)

            time.sleep(0.5)

        logger.warning(f"模板匹配超时: {template_path}")
        return None

    def find_by_color(
        self,
        target_color: tuple,
        tolerance: int = 30,
        element_type: str = "button",
    ) -> Optional[CVElement]:
        """
        按颜色定位

        Args:
            target_color: BGR颜色值
            tolerance: 容差
            element_type: button / region
        """
        png_bytes = self.driver.get_screenshot_as_png()
        screenshot = cv_engine._to_cv(png_bytes)

        if element_type == "button":
            result = cv_engine.find_button_by_color(screenshot, target_color, tolerance)
            if result:
                return CVElement(self.driver, CVMatch(
                    x=result.center[0], y=result.center[1],
                    confidence=0.8,
                    bbox=result.bbox,
                    method="color_button",
                ))
        else:
            regions = cv_engine.find_by_color(screenshot, target_color, tolerance)
            if regions:
                r = regions[0]
                return CVElement(self.driver, CVMatch(
                    x=r.center[0], y=r.center[1],
                    confidence=0.7,
                    bbox=r.bbox,
                    method="color_region",
                ))

        return None

    # ─── LLM大模型 (最终兜底) ──────────────────────────────────────

    def _find_by_llm(self, target_text: str):
        """让LLM分析页面XML + 截图找到元素"""
        try:
            from core.ai_agent import AITestAgent
            if self._llm_agent is None:
                self._llm_agent = AITestAgent(provider=config.get("llm.default_provider"))

            xml = self.driver.page_source
            xml_snippet = xml[:6000]

            prompt = f"""在App页面上查找元素。

## 目标: {target_text}

## 页面XML (部分):
```xml
{xml_snippet}
```

返回JSON:
{{"found": true, "strategy": "id|xpath|text|accessibility_id", "value": "定位值", "confidence": 0.9}}
或
{{"found": false, "reason": "原因"}}"""

            result = self._llm_agent.llm.ask_json(prompt, system="你是App自动化测试元素定位专家。")

            if result.get("found"):
                strategy = result.get("strategy", "")
                value = result.get("value", "")
                logger.info(f"[L5-LLM] 命中: {strategy}={value}")

                by_map = {
                    "id": AppiumBy.ID,
                    "xpath": AppiumBy.XPATH,
                    "text": AppiumBy.XPATH,
                    "accessibility_id": AppiumBy.ACCESSIBILITY_ID,
                }
                by_type = by_map.get(strategy)
                if by_type:
                    if strategy == "text":
                        value = f'//*[@text="{value}"]'
                    elem = WebDriverWait(self.driver, 5).until(
                        EC.presence_of_element_located((by_type, value))
                    )
                    return elem
            else:
                logger.warning(f"[L5-LLM] 未找到: {result.get('reason')}")

        except Exception as e:
            logger.error(f"[L5-LLM] 异常: {e}")

        return None

    # ─── 辅助方法 ──────────────────────────────────────────────────

    def _save_debug_image(self, img: Image.Image, result):
        """保存调试图片"""
        try:
            from PIL import ImageDraw
            draw = ImageDraw.Draw(img)
            if hasattr(result, 'bbox') and result.bbox:
                if isinstance(result.bbox, tuple) and len(result.bbox) == 4:
                    x1, y1, x2, y2 = result.bbox
                    draw.rectangle([x1, y1, x2, y2], outline="red", width=2)
                elif isinstance(result.bbox, list):
                    draw.polygon([p for p in result.bbox], outline="red", width=2)
            x, y = result.x if hasattr(result, 'x') else 0, result.y if hasattr(result, 'y') else 0
            draw.text((x, y - 15), getattr(result, 'text', ''), fill="red")
            ts = int(time.time())
            save_dir = config.get("screenshot.save_dir", "screenshots")
            img.save(f"{save_dir}/locate_{ts}.png")
        except Exception:
            pass

    def take_screenshot_cv(self) -> np.ndarray:
        """截图返回OpenCV格式"""
        png_bytes = self.driver.get_screenshot_as_png()
        return cv_engine._to_cv(png_bytes)

    def compare_screenshots(self, img1=None, img2=None) -> dict:
        """对比两次截图"""
        if img1 is None:
            img1 = self.take_screenshot_cv()
        if img2 is None:
            img2 = self.take_screenshot_cv()
        return cv_engine.compare_images(img1, img2)


class CVElement:
    """
    OpenCV/OCR虚拟元素 - 封装视觉定位结果

    和OCRElement类似，但支持更多OpenCV操作
    """

    def __init__(self, driver: WebDriver, result):
        self._driver = driver
        self._result = result
        self._x, self._y = result.x, result.y

        # 判断是CVMatch还是OCRResult
        self._is_cv = isinstance(result, CVMatch)

    @property
    def text(self) -> str:
        return getattr(self._result, 'text', f"CV({self._x},{self._y})")

    @property
    def confidence(self) -> float:
        return self._result.confidence

    @property
    def location(self) -> dict:
        return {"x": self._x, "y": self._y}

    @property
    def size(self) -> dict:
        if self._result.bbox:
            if isinstance(self._result.bbox, tuple) and len(self._result.bbox) == 4:
                x1, y1, x2, y2 = self._result.bbox
                return {"width": x2 - x1, "height": y2 - y1}
        return {"width": 0, "height": 0}

    @property
    def method(self) -> str:
        return getattr(self._result, 'method', 'ocr')

    def click(self):
        """点击"""
        logger.info(f"[{self.method}] 点击 ({self._x}, {self._y}) '{self.text}'")
        self._driver.execute_script("mobile: clickGesture", {"x": self._x, "y": self._y})

    def tap(self):
        self.click()

    def long_click(self, duration: int = 1000):
        """长按"""
        logger.info(f"[{self.method}] 长按 ({self._x}, {self._y})")
        self._driver.execute_script("mobile: longClickGesture", {
            "x": self._x, "y": self._y, "duration": duration,
        })

    def double_click(self):
        """双击"""
        self._driver.execute_script("mobile: doubleClickGesture", {"x": self._x, "y": self._y})

    def __repr__(self):
        return f"<CVElement [{self.method}] '{self.text}' ({self._x},{self._y}) conf={self.confidence}>"
