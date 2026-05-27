"""设备工具 - 支持 Android + iOS"""

import subprocess
import re
from typing import Optional
from loguru import logger

from core.config import config


# ─── 平台检测 ─────────────────────────────────────────────────

def get_platform() -> str:
    """获取当前平台: 'android' / 'ios'"""
    return config.get("platform", "android").lower()


# ═══════════════════════════════════════════════════════════════
# Android 工具 (ADB)
# ═══════════════════════════════════════════════════════════════

def adb_command(cmd: str, timeout: int = 30) -> str:
    """执行ADB命令"""
    full_cmd = f"adb {cmd}"
    try:
        result = subprocess.run(
            full_cmd, shell=True, capture_output=True, text=True, timeout=timeout,
        )
        if result.returncode != 0 and result.stderr:
            logger.warning(f"ADB stderr: {result.stderr.strip()}")
        return result.stdout.strip()
    except subprocess.TimeoutExpired:
        logger.error(f"ADB命令超时: {cmd}")
        return ""


def get_connected_devices() -> list[str]:
    """获取已连接设备列表 (Android)"""
    output = adb_command("devices")
    devices = []
    for line in output.splitlines()[1:]:
        parts = line.split()
        if len(parts) >= 2 and parts[1] == "device":
            devices.append(parts[0])
    return devices


def get_current_package() -> str:
    """获取当前前台App包名 (Android)"""
    output = adb_command("shell dumpsys activity activities | grep mResumedActivity")
    match = re.search(r'([a-zA-Z0-9_.]+)/', output)
    return match.group(1) if match else ""


def get_current_activity() -> str:
    """获取当前Activity (Android)"""
    output = adb_command("shell dumpsys activity activities | grep mResumedActivity")
    match = re.search(r'([a-zA-Z0-9_.]+)\}', output)
    return match.group(1) if match else ""


def install_apk(apk_path: str, replace: bool = True) -> bool:
    """安装APK (Android)"""
    flag = "-r" if replace else ""
    output = adb_command(f"install {flag} {apk_path}", timeout=120)
    return "Success" in output


def is_app_installed(package: str) -> bool:
    """检查App是否安装 (Android)"""
    output = adb_command(f"shell pm list packages {package}")
    return package in output


def clear_app_data(package: str):
    """清除App数据 (Android)"""
    adb_command(f"shell pm clear {package}")
    logger.info(f"已清除应用数据: {package}")


def get_screen_size() -> tuple[int, int]:
    """获取屏幕分辨率 (Android)"""
    output = adb_command("shell wm size")
    match = re.search(r'(\d+)x(\d+)', output)
    if match:
        return int(match.group(1)), int(match.group(2))
    return 1080, 1920


# ═══════════════════════════════════════════════════════════════
# iOS 工具 (idb / xcrun / libimobiledevice)
# ═══════════════════════════════════════════════════════════════

def ios_command(cmd: str, timeout: int = 30) -> str:
    """执行iOS相关命令"""
    try:
        result = subprocess.run(
            cmd, shell=True, capture_output=True, text=True, timeout=timeout,
        )
        return result.stdout.strip()
    except subprocess.TimeoutExpired:
        logger.error(f"iOS命令超时: {cmd}")
        return ""
    except FileNotFoundError:
        logger.error(f"命令不存在: {cmd.split()[0]}")
        return ""


def ios_get_connected_devices() -> list[str]:
    """获取已连接的iOS设备列表"""
    # 方式1: idevice_id (libimobiledevice)
    output = ios_command("idevice_id -l")
    if output:
        return [d.strip() for d in output.splitlines() if d.strip()]

    # 方式2: xcrun simctl
    output = ios_command("xcrun simctl list devices booted")
    devices = []
    for line in output.splitlines():
        if "Booted" in line:
            match = re.search(r'\(([0-9A-F-]+)\)', line)
            if match:
                devices.append(match.group(1))
    return devices


def ios_get_bundle_id() -> str:
    """获取当前前台App的Bundle ID (iOS)"""
    # 方式1: 通过Appium driver (推荐)
    try:
        from core.driver import driver_manager
        driver = driver_manager.driver
        # XCUITest 没有直接获取当前bundle_id的API
        # 但可以通过 page_source 的 bundle 属性获取
        info = driver.app_state("current")
        if info:
            return str(info)
    except Exception:
        pass

    # 方式2: 通过 idb
    output = ios_command("idb list-apps --state foreground 2>/dev/null")
    if output:
        return output.splitlines()[0].strip()

    return ""


def ios_is_app_installed(bundle_id: str) -> bool:
    """检查App是否安装 (iOS)"""
    # 方式1: ideviceinstaller
    output = ios_command(f"ideviceinstaller -l 2>/dev/null | grep {bundle_id}")
    if bundle_id in output:
        return True

    # 方式2: xcrun simctl
    output = ios_command(f"xcrun simctl list apps booted 2>/dev/null | grep {bundle_id}")
    return bundle_id in output


def ios_install_app(ipa_path: str) -> bool:
    """安装IPA (iOS)"""
    output = ios_command(f"ideviceinstaller -i {ipa_path}", timeout=120)
    return "Complete" in output or "Success" in output


def ios_get_screen_size() -> tuple[int, int]:
    """获取iOS屏幕分辨率"""
    try:
        from core.driver import driver_manager
        size = driver_manager.driver.get_window_size()
        return size["width"], size["height"]
    except Exception:
        return 1170, 2532  # iPhone 15 Pro 默认


# ═══════════════════════════════════════════════════════════════
# 统一接口 (自动选择平台)
# ═══════════════════════════════════════════════════════════════

def get_all_connected_devices() -> list[str]:
    """获取所有已连接设备 (Android + iOS)"""
    devices = []
    try:
        devices.extend(get_connected_devices())
    except Exception:
        pass
    try:
        devices.extend(ios_get_connected_devices())
    except Exception:
        pass
    return devices


def device_command(cmd: str, timeout: int = 30) -> str:
    """根据当前平台自动选择命令执行方式"""
    if get_platform() == "ios":
        return ios_command(cmd, timeout)
    return adb_command(cmd, timeout)
