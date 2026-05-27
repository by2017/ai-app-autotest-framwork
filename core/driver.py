"""Driver管理器 - Appium会话生命周期管理

支持 Android (UiAutomator2) + iOS (XCUITest) 双端
"""

import time
from typing import Optional
from pathlib import Path

from appium import webdriver
from appium.options.android import UiAutomator2Options
from appium.webdriver.appium_service import AppiumService
from loguru import logger

from core.config import config


def _ios_options_available():
    """检查iOS依赖是否可用"""
    try:
        from appium.options.iOS import XCUITestOptions
        return True
    except ImportError:
        try:
            from appium.options.ios import XCUITestOptions
            return True
        except ImportError:
            return False


class DriverManager:
    """Appium Driver 单例管理器 - 支持 Android + iOS"""

    _instance = None
    _driver = None
    _platform = None  # "android" / "ios"

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance

    @property
    def platform(self) -> str:
        """当前平台"""
        if self._platform:
            return self._platform
        return config.get("platform", "android").lower()

    def create_driver(
        self,
        # Android 参数
        app_package: str = None,
        app_activity: str = None,
        # iOS 参数
        bundle_id: str = None,
        # 通用参数
        platform: str = None,
        extra_caps: dict = None,
    ) -> webdriver.Remote:
        """
        创建Appium Driver

        Args:
            app_package: Android App包名
            app_activity: Android 启动Activity
            bundle_id: iOS App Bundle ID
            platform: "android" / "ios" (覆盖配置)
            extra_caps: 额外capability
        """
        if self._driver:
            logger.warning("Driver已存在，先关闭旧会话")
            self.quit()

        self._platform = (platform or self.platform).lower()

        if self._platform == "ios":
            return self._create_ios_driver(bundle_id, extra_caps)
        else:
            return self._create_android_driver(app_package, app_activity, extra_caps)

    def _create_android_driver(self, app_package, app_activity, extra_caps):
        """创建Android Driver"""
        options = UiAutomator2Options()

        # 设备caps
        caps = self._android_caps()
        for k, v in caps.items():
            options.set_capability(k, v)

        # App caps
        if app_package:
            options.set_capability("appium:appPackage", app_package)
        if app_activity:
            options.set_capability("appium:appActivity", app_activity)
        if app_package:
            options.set_capability("appium:autoLaunch", True)

        # 额外caps
        if extra_caps:
            for k, v in extra_caps.items():
                options.set_capability(k, v)

        server = config.appium_server
        logger.info(f"[Android] 连接Appium: {server}")
        logger.info(f"[Android] 设备: {caps.get('appium:deviceName', 'unknown')}")

        self._driver = webdriver.Remote(command_executor=server, options=options)

        implicit = config.timeouts.get("implicit_wait", 10)
        self._driver.implicitly_wait(implicit)
        logger.info(f"[Android] Driver创建成功, sessionId={self._driver.session_id}")

        return self._driver

    def _create_ios_driver(self, bundle_id, extra_caps):
        """创建iOS Driver"""
        # 动态导入iOS options
        try:
            from appium.options.iOS import XCUITestOptions
        except ImportError:
            from appium.options.ios import XCUITestOptions

        options = XCUITestOptions()

        # 设备caps
        caps = self._ios_caps()
        for k, v in caps.items():
            options.set_capability(k, v)

        # App caps
        if bundle_id:
            options.set_capability("appium:bundleId", bundle_id)

        # 额外caps
        if extra_caps:
            for k, v in extra_caps.items():
                options.set_capability(k, v)

        server = config.appium_server
        logger.info(f"[iOS] 连接Appium: {server}")
        logger.info(f"[iOS] 设备: {caps.get('appium:deviceName', 'unknown')}")

        self._driver = webdriver.Remote(command_executor=server, options=options)

        implicit = config.timeouts.get("implicit_wait", 10)
        self._driver.implicitly_wait(implicit)
        logger.info(f"[iOS] Driver创建成功, sessionId={self._driver.session_id}")

        return self._driver

    def _android_caps(self) -> dict:
        """Android capability"""
        device = config.get("android", {})
        return {
            "appium:platformName": "Android",
            "appium:automationName": device.get("automation_name", "UiAutomator2"),
            "appium:deviceName": device.get("device_name", "emulator-5554"),
            "appium:platformVersion": device.get("platform_version", "14"),
            "appium:noReset": device.get("no_reset", False),
            "appium:newCommandTimeout": device.get("new_command_timeout", 300),
            "appium:autoGrantPermissions": device.get("auto_grant_permissions", True),
        }

    def _ios_caps(self) -> dict:
        """iOS capability"""
        device = config.get("ios", {})
        caps = {
            "appium:platformName": "iOS",
            "appium:automationName": device.get("automation_name", "XCUITest"),
            "appium:deviceName": device.get("device_name", "iPhone 15"),
            "appium:platformVersion": device.get("platform_version", "17.0"),
            "appium:noReset": device.get("no_reset", False),
            "appium:newCommandTimeout": device.get("new_command_timeout", 300),
        }

        # 真机必填
        udid = device.get("udid", "")
        if udid:
            caps["appium:udid"] = udid

        xcode_org_id = device.get("xcode_org_id", "")
        if xcode_org_id:
            caps["appium:xcodeOrgId"] = xcode_org_id
            caps["appium:xcodeSigningId"] = device.get("xcode_signing_id", "iPhone Developer")

        # WDA 配置
        wda_port = device.get("wda_local_port", 8100)
        if wda_port:
            caps["appium:wdaLocalPort"] = wda_port

        if device.get("use_new_wda", False):
            caps["appium:useNewWDA"] = True

        if device.get("show_xcode_log", False):
            caps["appium:showXcodeLog"] = True

        return caps

    @property
    def driver(self) -> webdriver.Remote:
        if self._driver is None:
            raise RuntimeError("Driver未初始化，请先调用 create_driver()")
        return self._driver

    @property
    def is_alive(self) -> bool:
        try:
            if self._driver:
                _ = self._driver.session_id
                return True
        except Exception:
            pass
        return False

    def restart_app(self, package: str = None, bundle_id: str = None):
        """重启App"""
        d = self.driver
        if self.platform == "ios" and bundle_id:
            d.terminate_app(bundle_id)
            time.sleep(1)
            d.activate_app(bundle_id)
            logger.info(f"[iOS] App已重启: {bundle_id}")
        elif package:
            d.terminate_app(package)
            time.sleep(1)
            d.activate_app(package)
            logger.info(f"[Android] App已重启: {package}")

    def screenshot(self, save_path: str = None) -> bytes:
        """截取当前屏幕"""
        png = self.driver.get_screenshot_as_png()
        if save_path:
            Path(save_path).parent.mkdir(parents=True, exist_ok=True)
            with open(save_path, "wb") as f:
                f.write(png)
            logger.debug(f"截图保存: {save_path}")
        return png

    def get_page_source_xml(self) -> str:
        """获取页面XML结构"""
        return self.driver.page_source

    def quit(self):
        """关闭Driver"""
        if self._driver:
            try:
                self._driver.quit()
                logger.info("Driver已关闭")
            except Exception as e:
                logger.warning(f"关闭Driver异常: {e}")
            finally:
                self._driver = None


# 全局单例
driver_manager = DriverManager()


# ─── 向后兼容: 保留旧的 device_caps / ocr_config 属性 ────────

# 让 config.device_caps 仍然可用 (指向android配置)
_orig_config_cls = type(config)


def _compat_device_caps(self) -> dict:
    """向后兼容: config.device_caps 返回当前平台caps"""
    if driver_manager.platform == "ios":
        return driver_manager._ios_caps()
    return driver_manager._android_caps()


# Monkey-patch 向后兼容
if not hasattr(type(config), 'device_caps'):
    type(config).device_caps = property(_compat_device_caps)
