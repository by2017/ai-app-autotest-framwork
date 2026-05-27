"""豆包App - 我的页面"""

import time
import allure
from loguru import logger

from core.page import BasePage
from utils.report import step


class MePage(BasePage):
    """豆包 - 我的页面"""

    page_name = "me"
    app_name = "doubao"

    @step("打开我的页面")
    def open(self):
        """通过Tab切换到我的页面"""
        self.tap(ocr_text="我的")
        time.sleep(1)

    @step("检查我的页面加载")
    def is_loaded(self) -> bool:
        return self.exists(ocr_text="设置", timeout=5) or self.exists(element_key="avatar")

    @step("打开设置")
    def open_settings(self):
        """进入设置页面"""
        settings = self.find_safe(element_key="settings_btn") or self.find_safe(ocr_text="设置")
        if settings:
            settings.click()
            time.sleep(1)
            logger.info("已进入设置页")
        else:
            raise AssertionError("未找到设置入口")

    @step("获取用户昵称")
    def get_username(self) -> str:
        """获取当前用户昵称"""
        # 尝试各种定位
        for text_key in ["昵称", "用户名", "账号"]:
            result = self.find_safe(ocr_text=text_key, timeout=2)
            if result:
                return result.text
        return ""
