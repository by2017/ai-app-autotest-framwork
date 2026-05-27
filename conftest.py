"""Pytest Fixtures - 测试夹具管理

提供:
- Appium Driver 生命周期管理
- 各页面对象实例化
- 截图和报告集成
- 测试数据准备
"""

import sys
import time
from pathlib import Path

import pytest
from loguru import logger

# 将项目根目录加入sys.path
PROJECT_ROOT = Path(__file__).parent
sys.path.insert(0, str(PROJECT_ROOT))

from core.config import config
from core.driver import driver_manager
from utils.report import attach_screenshot, attach_page_source


def pytest_configure():
    """初始化日志"""
    log_cfg = config.get("logging", {})
    logger.add(
        log_cfg.get("file", "logs/app-auto.log"),
        level=log_cfg.get("level", "INFO"),
        rotation=log_cfg.get("rotation", "10 MB"),
        retention=log_cfg.get("retention", "7 days"),
        encoding="utf-8",
    )


# ─── Driver Fixtures ────────────────────────────────────────────

@pytest.fixture(scope="session")
def app_driver():
    """
    Session级别的Driver (整个测试会话复用一个Driver)
    适合: UI功能测试，避免重复启动App
    """
    from core.config import config as cfg
    locator_data = cfg.load_locator("doubao")
    app_info = locator_data.get("app", {})

    driver = driver_manager.create_driver(
        app_package=app_info.get("package", "com.lark.doubao"),
        app_activity=app_info.get("activity"),
    )
    yield driver
    driver_manager.quit()


@pytest.fixture(scope="function")
def fresh_driver():
    """
    Function级别的Driver (每个测试用例重启App)
    适合: 需要干净状态的测试
    """
    from core.config import config as cfg
    locator_data = cfg.load_locator("doubao")
    app_info = locator_data.get("app", {})

    driver = driver_manager.create_driver(
        app_package=app_info.get("package"),
        app_activity=app_info.get("activity"),
    )
    yield driver
    driver_manager.quit()


# ─── Page Fixtures ──────────────────────────────────────────────

@pytest.fixture
def splash(app_driver):
    """启动页"""
    from pages.doubao.splash_page import SplashPage
    return SplashPage(app_driver)


@pytest.fixture
def home(app_driver):
    """首页"""
    from pages.doubao.home_page import HomePage
    return HomePage(app_driver)


@pytest.fixture
def chat(app_driver):
    """对话页"""
    from pages.doubao.chat_page import ChatPage
    return ChatPage(app_driver)


@pytest.fixture
def me(app_driver):
    """我的页"""
    from pages.doubao.me_page import MePage
    return MePage(app_driver)


# ─── 自动截图 Hook ──────────────────────────────────────────────

@pytest.hookimpl(tryfirst=True, hookwrapper=True)
def pytest_runtest_makereport(item, call):
    """测试用例失败时自动截图"""
    outcome = yield
    report = outcome.get_result()
    if report.when == "call" and report.failed:
        try:
            driver = driver_manager.driver
            if driver_manager.is_alive:
                attach_screenshot(driver, f"失败_{item.name}")
                attach_page_source(driver, f"源码_{item.name}")
                # 本地保存截图
                save_dir = config.get("screenshot.save_dir", "screenshots")
                Path(save_dir).mkdir(parents=True, exist_ok=True)
                driver.save_screenshot(f"{save_dir}/FAIL_{item.name}_{int(time.time())}.png")
        except Exception as e:
            logger.warning(f"失败截图保存异常: {e}")
