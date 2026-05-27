"""报告工具 - Allure报告集成"""

import time
from pathlib import Path
from functools import wraps

import allure
from loguru import logger

from core.config import config


def attach_screenshot(driver, name: str = "screenshot"):
    """截图附加到Allure报告"""
    try:
        png = driver.get_screenshot_as_png()
        allure.attach(png, name=name, attachment_type=allure.attachment_type.PNG)
    except Exception as e:
        logger.warning(f"Allure截图附加失败: {e}")


def attach_page_source(driver, name: str = "page_source"):
    """页面源码附加到报告"""
    try:
        source = driver.page_source
        allure.attach(source, name=name, attachment_type=allure.attachment_type.XML)
    except Exception:
        pass


def attach_text(text: str, name: str = "info"):
    """文本附加到报告"""
    allure.attach(text, name=name, attachment_type=allure.attachment_type.TEXT)


def step(title: str):
    """
    Allure步骤装饰器 - 记录测试步骤

    用法:
        @step("点击发送按钮")
        def click_send(self):
            ...
    """
    def decorator(func):
        @wraps(func)
        def wrapper(*args, **kwargs):
            with allure.step(title):
                try:
                    result = func(*args, **kwargs)
                    return result
                except Exception as e:
                    # 失败时自动截图
                    try:
                        from core.driver import driver_manager
                        attach_screenshot(driver_manager.driver, f"失败_{title}")
                    except Exception:
                        pass
                    raise
        return wrapper
    return decorator
