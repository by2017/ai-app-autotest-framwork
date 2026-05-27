"""Pytest配置"""

import pytest


def pytest_addoption(parser):
    parser.addoption("--app", default="doubao", help="App名称")
    parser.addoption("--device", default=None, help="设备ID")


def pytest_collection_modifyitems(config, items):
    """自动标记测试"""
    for item in items:
        # 所有测试默认添加doubao标记
        if "doubao" not in [m.name for m in item.own_markers]:
            item.add_marker(pytest.mark.doubao)
