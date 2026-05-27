# App-Auto: Appium + OCR 自动化测试框架

> 专业的移动端自动化测试框架，融合 Appium 原生定位 + 轻量级 OCR 文字识别
>
> 解决痛点：**自定义 View / Canvas / 游戏引擎** 等无法用原生定位的场景

## 核心架构

```
┌───────────────────────────────────────────────────────────────┐
│                         测试用例层                              │
│              pytest + allure + parametrize                     │
├───────────────────────────────────────────────────────────────┤
│                       Page Object层                            │
│         BasePage → SplashPage / HomePage / ChatPage            │
├───────────────────────────────────────────────────────────────┤
│                      混合定位层 (核心)                          │
│     SmartLocator: 原生定位优先 → OCR文字兜底                    │
│     ┌──────────────┐  ┌──────────────┐                        │
│     │ Appium原生定位 │  │  OCR文字识别  │                       │
│     │ id/xpath/text │  │  RapidOCR    │                       │
│     │ (快速/稳定)    │  │  (万能兜底)   │                       │
│     └──────────────┘  └──────────────┘                        │
├───────────────────────────────────────────────────────────────┤
│                       核心引擎层                                │
│   Driver管理 │ OCR引擎 │ 配置管理 │ 日志/报告/截图              │
├───────────────────────────────────────────────────────────────┤
│                         基础设施                                │
│          Appium Server │ Android SDK │ ADB                     │
└───────────────────────────────────────────────────────────────┘
```

## 混合定位策略 (核心亮点)

```
元素定位请求
    │
    ▼
① accessibility_id ─── 命中 → 返回元素 (最快最稳)
    │ 未命中
    ▼
② resource_id ──────── 命中 → 返回元素 (快且准)
    │ 未命中
    ▼
③ xpath ────────────── 命中 → 返回元素 (灵活)
    │ 未命中
    ▼
④ OCR文字识别 ──────── 截图→识别→返回虚拟元素 (万能兜底)
    │ 未命中
    ▼
⑤ 抛出NoSuchElementException
```

## 快速开始

### 1. 环境准备

```bash
# Python 3.10+
python3 -m venv venv && source venv/bin/activate

# 安装依赖
pip install -e .

# 安装Appium Server (需要Node.js)
npm install -g appium
appium driver install uiautomator2

# 确认Android SDK (需要adb)
adb devices
```

### 2. 修改配置

```yaml
# config/config.yaml
device:
  device_name: "your_device_id"   # adb devices获取
  platform_version: "14"

# config/locators/doubao.yaml
app:
  package: "com.lark.doubao"      # 豆包包名
  activity: ".launch.DoubaoLaunchActivity"
```

### 3. 启动Appium

```bash
appium --allow-insecure=adb_shell
```

### 4. 运行测试

```bash
# 运行冒烟测试
pytest -m smoke -v

# 运行豆包App全部测试
pytest tests/test_doubao.py -v

# 运行单个测试
pytest tests/test_doubao.py::TestAIChat::test_simple_question -v

# 生成Allure报告
pytest --alluredir=reports/allure-results
allure serve reports/allure-results
```

## 项目结构

```
app-auto-framework/
├── core/                          # 核心引擎
│   ├── config.py                  # 配置管理 (YAML + 环境变量)
│   ├── driver.py                  # Appium Driver管理
│   ├── ocr_engine.py              # OCR识别引擎
│   ├── locator.py                 # 混合定位器 (原生 + OCR)
│   ├── page.py                    # Page Object基类
│   └── runner.py                  # 命令行运行器
├── pages/                         # Page Object
│   └── doubao/                    # 豆包App页面
│       ├── splash_page.py         # 启动页
│       ├── home_page.py           # 首页
│       ├── chat_page.py           # 对话页
│       └── me_page.py             # 我的页
├── utils/                         # 工具库
│   ├── report.py                  # Allure报告集成
│   ├── device.py                  # ADB设备工具
│   ├── image.py                   # 图像预处理
│   └── decorators.py              # 通用装饰器
├── tests/                         # 测试用例
│   └── test_doubao.py             # 豆包App测试 (17个用例)
├── config/                        # 配置文件
│   ├── config.yaml                # 全局配置
│   └── locators/
│       └── doubao.yaml            # 豆包定位器配置
├── conftest.py                    # Pytest Fixtures
├── pytest.ini                     # Pytest配置
└── pyproject.toml                 # 项目配置
```

## 编写测试用例

### 最简示例

```python
import pytest
import allure

@allure.feature("AI对话")
class TestChat:

    @allure.story("基础对话")
    @pytest.mark.smoke
    def test_ask_question(self, splash, home):
        """通过豆包App发送问题并验证回答"""
        # 1. 启动App
        splash.enter_app()
        time.sleep(2)

        # 2. 发送问题 (混合定位：先尝试原生，失败回退OCR)
        home.ask_question("什么是Python？")
        time.sleep(3)

        # 3. 等待回答
        answered = home.wait_for_answer(timeout=30)
        assert answered, "AI回答超时"

        # 4. 验证回答
        answer = home.get_last_answer()
        assert answer and len(answer) > 10, "回答内容过短"
```

### 自定义Page Object

```python
from core.page import BasePage
from utils.report import step

class LoginPage(BasePage):
    page_name = "login"
    app_name = "my_app"

    @step("输入手机号: {phone}")
    def input_phone(self, phone: str):
        self.input_text(element_key="phone_input", text=phone)

    @step("点击登录按钮")
    def tap_login(self):
        self.tap(element_key="login_btn")

    @step("验证OCR定位登录按钮")
    def tap_login_by_ocr(self):
        # 当原生定位失败时，自动回退OCR
        self.tap(ocr_text="登录")
```

### 混合定位配置 (YAML)

```yaml
# config/locators/my_app.yaml
pages:
  login:
    phone_input:
      id: "com.example:id/phone_et"
      xpath: '//android.widget.EditText[@resource-id="com.example:id/phone_et"]'
    login_btn:
      accessibility_id: "登录"
      id: "com.example:id/login_btn"
      text: "登录"                    # 最终回退: OCR查找"登录"
```

## OCR优化技巧

| 场景 | 建议 |
|------|------|
| 小字体 | `image.enhance_for_ocr(scale=2.0)` 放大后再识别 |
| 低对比度 | `image.enhance_for_ocr()` 自动增强对比度 |
| 只搜索部分区域 | `ocr.find_text(img, "目标", region=(0, 800, 1080, 1120))` |
| 正则匹配 | `ocr.find_text(img, r"版本\\d+", regex=True)` |
| 批量查找 | `ocr.find_all_text(img, "确定", fuzzy=True)` |

## 适配新App的步骤

1. **创建定位器配置**: `config/locators/新app.yaml`
2. **创建Page Object**: `pages/新app/xxx_page.py`
3. **创建测试用例**: `tests/test_xxx.py`
4. **在conftest.py中添加Fixture**

```bash
# 参考豆包App的完整示例
pages/doubao/     → Page Object
config/locators/doubao.yaml → 定位器
tests/test_doubao.py → 测试用例
```

## 环境要求

| 组件 | 版本要求 |
|------|---------|
| Python | >= 3.10 |
| Node.js | >= 18 |
| Appium | >= 2.0 |
| Android SDK | API 28+ |
| adb | 任意版本 |

## License

MIT
