"""Page Object 基类 - 所有页面的父类

提供:
- 统一的元素定位接口 (原生 + OCR混合)
- 智能等待和重试
- 截图和日志
- 手势操作封装
"""

import time
from typing import Optional
from pathlib import Path

from appium.webdriver import Remote as WebDriver
from selenium.common.exceptions import (
    NoSuchElementException, TimeoutException, StaleElementReferenceException
)
from loguru import logger

from core.config import config
from core.driver import driver_manager
from core.locator import SmartLocator, CVElement


class BasePage:
    """页面对象基类"""

    page_name: str = "base"       # 子类覆盖
    app_name: str = None          # 子类覆盖 (对应locator配置名)

    def __init__(self, driver: WebDriver = None):
        self._driver = driver
        self._locator = SmartLocator(driver, app_name=self.app_name)
        self._retry_count = config.timeouts.get("retry_count", 3)
        self._retry_interval = config.timeouts.get("retry_interval", 1)

    @property
    def driver(self) -> WebDriver:
        if self._driver:
            return self._driver
        return driver_manager.driver

    # ─── 元素定位 ───────────────────────────────────────────────

    def find(self, element_key: str = None, ocr_text: str = None, **kwargs):
        """
        查找元素 (统一定位入口)

        使用定位器配置:
            page.find("send_btn")  # 从YAML配置中查找

        直接OCR定位:
            page.find(ocr_text="发送")

        直接指定:
            page.find(by="id", value="xxx")
        """
        if element_key:
            page_locators = self._locator.load_page(self.page_name)
            locator = page_locators.get(element_key)
            if not locator:
                raise KeyError(f"页面 '{self.page_name}' 中不存在元素 '{element_key}'")
            return self._locator.find_element(locator=locator)

        if ocr_text:
            return self._locator.find_element(ocr_text=ocr_text, **kwargs)

        return self._locator.find_element(**kwargs)

    def find_safe(self, element_key: str = None, ocr_text: str = None, **kwargs):
        """安全查找 - 不抛异常，找不到返回None"""
        try:
            return self.find(element_key=element_key, ocr_text=ocr_text, **kwargs)
        except (NoSuchElementException, TimeoutException):
            return None

    def exists(self, element_key: str = None, ocr_text: str = None, timeout: int = 3) -> bool:
        """判断元素是否存在"""
        return self.find_safe(element_key=element_key, ocr_text=ocr_text) is not None

    # ─── 操作封装 (带自动重试) ──────────────────────────────────

    def tap(self, element_key: str = None, ocr_text: str = None, **kwargs):
        """点击元素 (带重试)"""
        for attempt in range(self._retry_count):
            try:
                elem = self.find(element_key=element_key, ocr_text=ocr_text, **kwargs)
                if isinstance(elem, CVElement):
                    elem.click()
                else:
                    elem.click()
                logger.info(f"点击: {element_key or ocr_text}")
                return
            except StaleElementReferenceException:
                logger.warning(f"元素过期，重试 {attempt + 1}/{self._retry_count}")
                time.sleep(self._retry_interval)
            except Exception as e:
                if attempt == self._retry_count - 1:
                    self._screenshot_on_failure()
                    raise
                time.sleep(self._retry_interval)

    def double_tap(self, element_key: str = None, ocr_text: str = None, **kwargs):
        """双击"""
        elem = self.find(element_key=element_key, ocr_text=ocr_text, **kwargs)
        if isinstance(elem, CVElement):
            x, y = elem._x, elem._y
        else:
            loc = elem.location
            sz = elem.size
            x = loc["x"] + sz["width"] // 2
            y = loc["y"] + sz["height"] // 2
        self.driver.execute_script("mobile: doubleClickGesture", {"x": x, "y": y})

    def long_press(self, element_key: str = None, duration: int = 1000, **kwargs):
        """长按"""
        elem = self.find(element_key=element_key, **kwargs)
        if isinstance(elem, CVElement):
            elem.long_click(duration)
        else:
            from appium.webdriver.common.touch_action import TouchAction
            TouchAction(self.driver).long_press(elem, duration=duration).release().perform()

    def input_text(self, element_key: str = None, text: str = "", clear_first: bool = True, **kwargs):
        """输入文本"""
        elem = self.find(element_key=element_key, **kwargs)
        if clear_first:
            elem.clear()
        elem.send_keys(text)
        logger.info(f"输入文本: '{text[:30]}...' -> {element_key}")

    def input_text_by_ocr(self, ocr_text: str, input_text: str, clear_first: bool = True):
        """通过OCR定位输入框并输入"""
        elem = self.find(ocr_text=ocr_text)
        if clear_first and hasattr(elem, 'clear'):
            try:
                elem.clear()
            except Exception:
                pass
        if hasattr(elem, 'send_keys'):
            elem.send_keys(input_text)
        else:
            # OCR元素，先点击获取焦点，再用adb输入
            elem.click()
            time.sleep(0.5)
            self.adb_input(input_text)
        logger.info(f"OCR输入: '{input_text[:30]}...'")

    def get_text(self, element_key: str = None, ocr_text: str = None, **kwargs) -> str:
        """获取元素文本"""
        elem = self.find(element_key=element_key, ocr_text=ocr_text, **kwargs)
        if isinstance(elem, CVElement):
            return elem.text
        return elem.text or elem.get_attribute("contentDescription") or ""

    # ─── 手势操作 ───────────────────────────────────────────────

    def swipe_up(self, duration: int = 800):
        """上滑"""
        size = self.driver.get_window_size()
        x = size["width"] // 2
        self.driver.swipe(x, size["height"] * 7 // 10, x, size["height"] * 3 // 10, duration)

    def swipe_down(self, duration: int = 800):
        """下滑"""
        size = self.driver.get_window_size()
        x = size["width"] // 2
        self.driver.swipe(x, size["height"] * 3 // 10, x, size["height"] * 7 // 10, duration)

    def swipe_left(self, duration: int = 600):
        """左滑"""
        size = self.driver.get_window_size()
        y = size["height"] // 2
        self.driver.swipe(size["width"] * 8 // 10, y, size["width"] * 2 // 10, y, duration)

    def swipe_right(self, duration: int = 600):
        """右滑"""
        size = self.driver.get_window_size()
        y = size["height"] // 2
        self.driver.swipe(size["width"] * 2 // 10, y, size["width"] * 8 // 10, y, duration)

    def scroll_to_text(self, text: str, max_swipes: int = 10) -> bool:
        """滑动查找指定文本"""
        for i in range(max_swipes):
            if self.exists(ocr_text=text):
                return True
            self.swipe_up()
            time.sleep(0.5)
        return False

    def tap_by_coordinates(self, x: int, y: int):
        """坐标点击"""
        self.driver.execute_script("mobile: clickGesture", {"x": x, "y": y})

    # ─── ADB辅助 ────────────────────────────────────────────────

    def adb_input(self, text: str):
        """ADB直接输入 (处理Unicode中文)"""
        import subprocess
        # 转义特殊字符
        escaped = text.replace('"', '\\"').replace("'", "\\'")
        subprocess.run(
            ["adb", "shell", "input", "text", escaped],
            capture_output=True, timeout=10,
        )

    def adb_tap(self, x: int, y: int):
        """ADB坐标点击"""
        import subprocess
        subprocess.run(
            ["adb", "shell", "input", "tap", str(x), str(y)],
            capture_output=True, timeout=10,
        )

    def press_back(self):
        """按返回键"""
        self.driver.back()

    def press_home(self):
        """按Home键"""
        self.driver.press_keycode(3)

    # ─── 截图和断言辅助 ──────────────────────────────────────────

    def screenshot(self, name: str = None) -> str:
        """截图保存"""
        name = name or f"{self.page_name}_{int(time.time())}"
        save_dir = config.get("screenshot.save_dir", "screenshots")
        path = f"{save_dir}/{name}.png"
        Path(save_dir).mkdir(parents=True, exist_ok=True)
        self.driver.save_screenshot(path)
        logger.info(f"截图: {path}")
        return path

    def screenshot_bytes(self) -> bytes:
        """截图返回bytes"""
        return self.driver.get_screenshot_as_png()

    def _screenshot_on_failure(self):
        """失败自动截图"""
        if config.get("screenshot.on_failure", True):
            self.screenshot(f"FAIL_{self.page_name}_{int(time.time())}")

    def assert_text_visible(self, text: str, timeout: int = 10):
        """断言文本可见"""
        try:
            self.find(ocr_text=text, timeout=timeout)
            logger.info(f"断言通过: '{text}' 可见")
        except (NoSuchElementException, TimeoutException):
            self._screenshot_on_failure()
            raise AssertionError(f"断言失败: 文本 '{text}' 未在页面上找到")

    def assert_text_not_visible(self, text: str, timeout: int = 3):
        """断言文本不可见"""
        result = self.find_safe(ocr_text=text, timeout=timeout)
        if result is not None:
            self._screenshot_on_failure()
            raise AssertionError(f"断言失败: 文本 '{text}' 不应出现在页面上")
        logger.info(f"断言通过: '{text}' 不可见")

    # ─── 等待 ───────────────────────────────────────────────────

    def wait_for_element(self, element_key: str, timeout: int = 15):
        """等待元素出现"""
        return self.find(element_key=element_key, timeout=timeout)

    def wait_for_text(self, text: str, timeout: int = 15):
        """等待文本出现"""
        return self.find(ocr_text=text, timeout=timeout)

    def wait_for_activity(self, activity: str, timeout: int = 15):
        """等待Activity"""
        deadline = time.time() + timeout
        while time.time() < deadline:
            current = self.driver.current_activity
            if activity in current:
                return True
            time.sleep(0.5)
        raise TimeoutException(f"等待Activity超时: {activity}")

    def wait_idle(self, seconds: float = 1.0):
        """等待页面空闲"""
        time.sleep(seconds)

    # ─── OpenCV视觉操作 ────────────────────────────────────────────

    def find_by_template(self, template_path: str, confidence: float = None, timeout: int = 10):
        """
        OpenCV模板匹配定位

        Args:
            template_path: 模板图片路径
            confidence: 置信度 (默认0.8)
            timeout: 超时

        用法:
            page.find_by_template("config/templates/doubao/send_btn.png")
        """
        return self._locator.find_by_template(template_path, confidence=confidence, timeout=timeout)

    def find_by_color(self, target_color: tuple, tolerance: int = 30, element_type: str = "button"):
        """
        OpenCV颜色定位

        Args:
            target_color: BGR颜色值，如 (0, 120, 255) = 橙色
            tolerance: 颜色容差
            element_type: button / region
        """
        return self._locator.find_by_color(target_color, tolerance, element_type)

    def tap_template(self, template_path: str, confidence: float = None, timeout: int = 10):
        """OpenCV模板匹配并点击"""
        elem = self.find_by_template(template_path, confidence, timeout)
        if elem:
            elem.click()
            return True
        return False

    def tap_color(self, target_color: tuple, tolerance: int = 30):
        """OpenCV颜色匹配并点击"""
        elem = self.find_by_color(target_color, tolerance)
        if elem:
            elem.click()
            return True
        return False

    def wait_for_screen_change(self, timeout: int = 10, threshold: float = 0.95) -> bool:
        """等待屏幕变化 (页面跳转/动画完成)"""
        from core.cv_engine import cv_engine
        baseline = self._locator.take_screenshot_cv()
        return cv_engine.wait_for_change(
            self._locator.take_screenshot_cv,
            baseline=baseline,
            timeout=timeout,
            threshold=threshold,
        )

    def detect_ui_elements(self) -> list:
        """OpenCV检测页面UI元素 (按钮/输入框等)"""
        from core.cv_engine import cv_engine
        img = self._locator.take_screenshot_cv()
        return cv_engine.detect_ui_elements(img)

    def compare_with_previous(self, prev_screenshot=None) -> dict:
        """对比当前页面和之前截图的差异"""
        return self._locator.compare_screenshots(prev_screenshot)
