"""豆包App - 启动页 / 引导页"""

import time
import allure
from loguru import logger

from core.page import BasePage
from utils.report import step, attach_screenshot


class SplashPage(BasePage):
    """启动页/开屏广告"""

    page_name = "splash"
    app_name = "doubao"

    @step("等待启动页加载")
    def wait_loaded(self, timeout: int = 10):
        """等待App启动完成"""
        self.driver.wait_activity(
            ".launch.DoubaoLaunchActivity", timeout=timeout
        )
        time.sleep(2)
        logger.info("豆包App已启动")

    @step("跳过启动引导/广告")
    def skip_if_present(self):
        """跳过引导页或广告"""
        skip = self.find_safe(element_key="skip_btn")
        if skip:
            skip.click()
            logger.info("已跳过引导页")
            time.sleep(1)
        else:
            logger.info("无引导页，直接进入")

    @step("处理权限弹窗")
    def handle_permissions(self):
        """自动处理系统权限弹窗"""
        # Android权限弹窗通用处理
        allow_texts = ["允许", "同意", "始终允许", "仅在使用中允许", "确定"]
        for text in allow_texts:
            try:
                elem = self.find(ocr_text=text, timeout=2)
                if elem:
                    elem.click()
                    logger.info(f"权限弹窗: 点击了 '{text}'")
                    time.sleep(0.5)
            except Exception:
                continue

    def enter_app(self) -> "HomePage":
        """完成启动流程，返回首页"""
        self.wait_loaded()
        self.handle_permissions()
        self.skip_if_present()
        self.handle_permissions()
        from pages.doubao.home_page import HomePage
        return HomePage()
