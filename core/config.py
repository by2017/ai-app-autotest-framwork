"""配置管理器 - 支持YAML配置 + 环境变量覆盖"""

import os
from pathlib import Path
from typing import Any
import yaml
from loguru import logger

PROJECT_ROOT = Path(__file__).parent.parent
CONFIG_DIR = PROJECT_ROOT / "config"


class Config:
    """全局配置单例"""

    _instance = None
    _data: dict = {}

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance._load()
        return cls._instance

    def _load(self):
        """加载主配置"""
        config_file = CONFIG_DIR / "config.yaml"
        if config_file.exists():
            with open(config_file, "r", encoding="utf-8") as f:
                self._data = yaml.safe_load(f) or {}
        # 环境变量覆盖 (格式: APP_AUTO_DEVICE__DEVICE_NAME=xxx)
        for key, val in os.environ.items():
            if key.startswith("APP_AUTO_"):
                parts = key[9:].lower().split("__")
                d = self._data
                for p in parts[:-1]:
                    d = d.setdefault(p, {})
                d[parts[-1]] = val

    def get(self, key_path: str, default: Any = None) -> Any:
        """点分路径获取配置: config.get('device.device_name')"""
        keys = key_path.split(".")
        val = self._data
        for k in keys:
            if isinstance(val, dict):
                val = val.get(k)
            else:
                return default
            if val is None:
                return default
        return val

    def load_locator(self, app_name: str) -> dict:
        """加载App定位器配置"""
        loc_file = CONFIG_DIR / "locators" / f"{app_name}.yaml"
        if loc_file.exists():
            with open(loc_file, "r", encoding="utf-8") as f:
                return yaml.safe_load(f) or {}
        logger.warning(f"定位器配置不存在: {loc_file}")
        return {}

    @property
    def appium_server(self):
        return self.get("appium.server", "http://127.0.0.1:4723")

    @property
    def device_caps(self) -> dict:
        device = self.get("device", {})
        caps = {
            "platformName": device.get("platform", "Android"),
            "appium:automationName": device.get("automation_name", "UiAutomator2"),
            "appium:deviceName": device.get("device_name", "emulator-5554"),
            "appium:platformVersion": device.get("platform_version", "14"),
            "appium:noReset": device.get("no_reset", False),
            "appium:newCommandTimeout": device.get("new_command_timeout", 300),
            "appium:autoGrantPermissions": device.get("auto_grant_permissions", True),
        }
        return {k: v for k, v in caps.items() if v is not None}

    @property
    def ocr_config(self) -> dict:
        return self.get("ocr", {})

    @property
    def timeouts(self) -> dict:
        return self.get("timeouts", {})


config = Config()
