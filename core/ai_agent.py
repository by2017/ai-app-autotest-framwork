"""AI测试代理 - LLM驱动的智能测试执行

核心能力:
1. 自然语言步骤执行: "点击搜索按钮，输入Python，按回车"
2. 智能页面分析: 截图+XML发给LLM，理解当前页面
3. 智能断言: "应该显示登录成功提示"
4. 自动修复定位: 原生定位失败时，让LLM分析XML找元素
"""

import json
import re
import time
from typing import Optional
from pathlib import Path
from dataclasses import dataclass

from loguru import logger

from core.llm_client import get_llm, LLMMessage
from core.driver import driver_manager


# ─── 提示词模板 ──────────────────────────────────────────────────

SYSTEM_PROMPT = """你是一个专业的移动端自动化测试AI助手。你的职责是帮助解析自然语言测试指令，分析页面结构，并生成精确的操作方案。

## 你能做什么
1. 解析自然语言测试步骤为结构化操作
2. 分析页面XML结构，找到目标元素
3. 分析截图，理解当前页面状态
4. 生成智能断言
5. 当定位失败时，根据页面上下文推断正确元素

## 输出格式
所有输出必须是严格的JSON格式。

## 操作类型
- click: 点击元素
- input: 输入文本
- swipe: 滑动 (up/down/left/right)
- back: 按返回键
- wait: 等待指定秒数
- assert_visible: 断言文本可见
- assert_not_visible: 断言文本不可见
- scroll_to: 滑动查找指定文本
- launch: 启动App
"""

STEP_PARSE_PROMPT = """请将以下自然语言测试步骤解析为结构化的JSON操作序列。

## 当前页面信息
App: {app_name}
当前Activity: {activity}

## 自然语言步骤
{steps}

## 输出格式要求
返回JSON数组，每个元素包含:
- action: 操作类型 (click/input/swipe/back/wait/assert_visible/assert_not_visible/scroll_to)
- target: 目标元素描述 (按钮文字、输入框描述等)
- value: 输入值 (仅input类型需要)
- locator_hint: 定位提示 (id/text/xpath/accessibility_id)
- timeout: 超时秒数 (可选，默认10)

示例:
```json
[
  {{"action": "click", "target": "搜索按钮", "locator_hint": {{"text": "搜索"}}}},
  {{"action": "input", "target": "搜索输入框", "value": "Python教程", "locator_hint": {{"id": "search_et"}}}},
  {{"action": "assert_visible", "target": "搜索结果", "value": "Python"}}
]
```
"""

ANALYZE_PAGE_PROMPT = """请分析当前App页面，回答用户问题。

## 页面XML结构 (部分)
```xml
{xml_snippet}
```

## 用户问题
{question}

## 要求
1. 基于XML结构分析页面
2. 找到目标元素的定位策略
3. 如果是断言，判断是否通过
"""

FIND_ELEMENT_PROMPT = """我需要在App页面上找到一个元素。

## 目标元素
{target_desc}

## 页面XML结构 (部分)
```xml
{xml_snippet}
```

## 要求
返回JSON，包含最可能的定位策略:
```json
{{
  "found": true,
  "strategy": "id|xpath|text|accessibility_id",
  "value": "定位值",
  "confidence": 0.9,
  "reason": "分析原因"
}}
```

如果没有找到匹配元素:
```json
{{"found": false, "reason": "未找到原因", "suggestion": "替代建议"}}
```
"""

ASSERT_PROMPT = """请判断以下断言是否成立。

## 断言描述
{assertion}

## 当前页面XML (部分)
```xml
{xml_snippet}
```

## 要求
返回JSON:
```json
{{
  "passed": true或false,
  "evidence": "支持判断的证据",
  "actual": "页面实际显示的内容"
}}
```
"""


# ─── AI测试代理 ──────────────────────────────────────────────────

@dataclass
class TestStep:
    """结构化测试步骤"""
    action: str
    target: str = ""
    value: str = ""
    locator_hint: dict = None
    timeout: int = 10

    def __post_init__(self):
        if self.locator_hint is None:
            self.locator_hint = {}


class AITestAgent:
    """AI驱动的测试代理"""

    def __init__(self, page=None, provider: str = None):
        """
        Args:
            page: BasePage实例，用于执行操作
            provider: LLM provider名称
        """
        self._page = page
        self._llm = get_llm(provider)

    @property
    def llm(self):
        return self._llm

    # ─── 自然语言步骤执行 ──────────────────────────────────────────

    def execute_steps(self, steps_text: str, app_name: str = "doubao") -> list[dict]:
        """
        执行自然语言描述的测试步骤

        Args:
            steps_text: 自然语言步骤
            app_name: App名称

        Returns:
            每步执行结果列表

        用法:
            agent.execute_steps('''
                1. 点击搜索按钮
                2. 在搜索框输入"Python教程"
                3. 点击搜索结果第一条
                4. 页面应该显示"Python"相关内容
            ''')
        """
        # 获取当前页面信息
        activity = ""
        try:
            activity = driver_manager.driver.current_activity
        except Exception:
            pass

        # 让LLM解析步骤
        prompt = STEP_PARSE_PROMPT.format(
            app_name=app_name,
            activity=activity,
            steps=steps_text,
        )
        response = self._llm.ask_json(prompt, system=SYSTEM_PROMPT)

        # 解析步骤
        steps_data = response if isinstance(response, list) else response.get("steps", [])
        if not steps_data and isinstance(response, dict):
            # 兼容不同LLM输出格式
            steps_data = [response]

        results = []
        for i, step_data in enumerate(steps_data):
            step = TestStep(
                action=step_data.get("action", ""),
                target=step_data.get("target", ""),
                value=step_data.get("value", ""),
                locator_hint=step_data.get("locator_hint", {}),
                timeout=step_data.get("timeout", 10),
            )
            logger.info(f"[Step {i+1}/{len(steps_data)}] {step.action}: {step.target}")

            result = self._execute_single_step(step)
            results.append(result)

            if not result.get("success"):
                logger.warning(f"步骤 {i+1} 执行失败: {result.get('error')}")
                break

        return results

    def _execute_single_step(self, step: TestStep) -> dict:
        """执行单个步骤"""
        page = self._page
        if not page:
            return {"success": False, "error": "未设置Page实例"}

        try:
            if step.action == "click":
                elem = self._smart_find(step.target, step.locator_hint, step.timeout)
                if elem:
                    if hasattr(elem, 'click'):
                        elem.click()
                    return {"success": True, "action": "click", "target": step.target}
                return {"success": False, "error": f"未找到: {step.target}"}

            elif step.action == "input":
                elem = self._smart_find(step.target, step.locator_hint, step.timeout)
                if elem:
                    if hasattr(elem, 'clear'):
                        elem.clear()
                    if hasattr(elem, 'send_keys'):
                        elem.send_keys(step.value)
                    return {"success": True, "action": "input", "value": step.value}
                return {"success": False, "error": f"未找到输入框: {step.target}"}

            elif step.action == "swipe":
                direction = step.target.lower() or step.value.lower()
                if hasattr(page, f'swipe_{direction}'):
                    getattr(page, f'swipe_{direction}')()
                return {"success": True, "action": "swipe", "direction": direction}

            elif step.action == "back":
                page.press_back()
                return {"success": True, "action": "back"}

            elif step.action == "wait":
                secs = int(step.value or step.timeout or 3)
                time.sleep(secs)
                return {"success": True, "action": "wait", "seconds": secs}

            elif step.action == "assert_visible":
                result = self.ai_assert(f"页面上应该可见: '{step.target}'")
                return {"success": result, "action": "assert_visible", "passed": result}

            elif step.action == "assert_not_visible":
                result = self.ai_assert(f"页面上不应该可见: '{step.target}'")
                return {"success": result, "action": "assert_not_visible", "passed": result}

            elif step.action == "scroll_to":
                found = page.scroll_to_text(step.target, max_swipes=5)
                return {"success": found, "action": "scroll_to", "found": found}

            else:
                return {"success": False, "error": f"未知操作: {step.action}"}

        except Exception as e:
            return {"success": False, "error": str(e)}

    def _smart_find(self, target: str, locator_hint: dict = None, timeout: int = 10):
        """
        智能查找元素: 原生定位 → OCR → LLM分析XML

        Args:
            target: 元素描述
            locator_hint: 定位提示
            timeout: 超时
        """
        page = self._page
        locator = page._locator

        # 第一步: 按hint尝试原生定位
        if locator_hint:
            try:
                elem = locator.find_element(locator=locator_hint, timeout=min(timeout, 3))
                logger.debug(f"原生定位命中: {target}")
                return elem
            except Exception:
                pass

        # 第二步: 用target文本做OCR
        try:
            elem = page.find(ocr_text=target, timeout=min(timeout, 5))
            logger.debug(f"OCR命中: {target}")
            return elem
        except Exception:
            pass

        # 第三步: 让LLM分析XML找元素
        logger.info(f"原生+OCR均失败，调用LLM分析: '{target}'")
        return self._llm_find_element(target)

    def _llm_find_element(self, target: str):
        """让LLM分析页面XML找到元素"""
        try:
            xml = driver_manager.driver.page_source
            # 截取关键部分 (XML通常很大)
            xml_snippet = xml[:8000]

            prompt = FIND_ELEMENT_PROMPT.format(
                target_desc=target,
                xml_snippet=xml_snippet,
            )
            result = self._llm.ask_json(prompt, system=SYSTEM_PROMPT)

            if result.get("found"):
                strategy = result.get("strategy", "")
                value = result.get("value", "")
                logger.info(f"LLM找到元素: {strategy}={value} (conf={result.get('confidence')})")

                # 用LLM给出的策略定位
                locator = self._page._locator
                if strategy == "id":
                    return locator.find_element(by="id", value=value, timeout=5)
                elif strategy == "xpath":
                    return locator.find_element(by="xpath", value=value, timeout=5)
                elif strategy == "text":
                    return locator.find_element(by="text", value=value, timeout=5)
                elif strategy == "accessibility_id":
                    return locator.find_element(by="accessibility_id", value=value, timeout=5)
            else:
                logger.warning(f"LLM未找到: {result.get('reason')}")

        except Exception as e:
            logger.error(f"LLM查找失败: {e}")

        return None

    # ─── 智能断言 ──────────────────────────────────────────────────

    def ai_assert(self, assertion: str, timeout: int = 10) -> bool:
        """
        AI智能断言 - 用自然语言描述期望

        Args:
            assertion: 自然语言断言
            timeout: 超时

        用法:
            agent.ai_assert("页面上应该显示登录成功")
            agent.ai_assert("搜索结果中应该包含Python")
            agent.ai_assert("输入框内容应该是hello")
        """
        deadline = time.time() + timeout

        while time.time() < deadline:
            try:
                xml = driver_manager.driver.page_source
                xml_snippet = xml[:8000]

                prompt = ASSERT_PROMPT.format(
                    assertion=assertion,
                    xml_snippet=xml_snippet,
                )
                result = self._llm.ask_json(prompt, system=SYSTEM_PROMPT)

                passed = result.get("passed", False)
                evidence = result.get("evidence", "")
                actual = result.get("actual", "")

                if passed:
                    logger.info(f"✓ AI断言通过: {assertion} | 证据: {evidence}")
                    return True
                else:
                    logger.debug(f"AI断言暂未通过: {assertion} | 实际: {actual}")
                    time.sleep(2)

            except Exception as e:
                logger.error(f"AI断言异常: {e}")
                time.sleep(1)

        logger.warning(f"✗ AI断言失败: {assertion}")
        return False

    # ─── 页面分析 ──────────────────────────────────────────────────

    def analyze_page(self, question: str = None) -> str:
        """
        AI分析当前页面

        Args:
            question: 可选问题 (如"当前页面有哪些按钮？")

        Returns:
            LLM分析结果
        """
        xml = driver_manager.driver.page_source
        xml_snippet = xml[:8000]

        q = question or "请分析当前页面：有哪些元素？页面功能是什么？当前状态如何？"
        prompt = ANALYZE_PAGE_PROMPT.format(
            xml_snippet=xml_snippet,
            question=q,
        )
        return self._llm.ask(prompt, system=SYSTEM_PROMPT)

    def describe_page(self) -> dict:
        """
        让AI描述当前页面结构

        Returns:
            {"page_name": "...", "elements": [...], "state": "..."}
        """
        xml = driver_manager.driver.page_source
        prompt = f"""分析以下App页面XML，用JSON描述页面结构:
```xml
{xml[:8000]}
```

返回JSON格式:
{{
    "page_name": "页面名称",
    "page_type": "页面类型(列表/表单/详情/对话/设置等)",
    "main_elements": [
        {{"type": "元素类型", "text": "显示文本", "role": "功能角色"}}
    ],
    "state": "当前页面状态描述",
    "suggested_actions": ["可以执行的操作建议"]
}}"""
        return self._llm.ask_json(prompt, system=SYSTEM_PROMPT)

    # ─── 测试用例生成 ──────────────────────────────────────────────

    def generate_test_steps(self, feature_desc: str, app_name: str = "doubao") -> str:
        """
        根据功能描述生成测试步骤

        Args:
            feature_desc: 功能描述
            app_name: App名称

        用法:
            steps = agent.generate_test_steps("测试豆包的AI对话功能")
        """
        prompt = f"""你是一个资深移动端测试工程师。请根据以下功能描述，生成详细的测试步骤。

## App
{app_name}

## 功能描述
{feature_desc}

## 要求
1. 覆盖正向和异向场景
2. 每个步骤用自然语言描述，简洁明确
3. 包含断言验证
4. 输出格式为编号列表

## 输出示例
1. 启动豆包App，等待首页加载完成
2. 点击底部"首页"Tab，确认页面显示输入框
3. 在输入框中输入"你好"，点击发送按钮
4. 等待AI回复完成
5. 断言：页面上应该显示AI的回复内容
6. 断言：回复内容不为空且长度大于10个字符
"""
        return self._llm.ask(prompt, system=SYSTEM_PROMPT)

    def explain_failure(self, error_message: str, screenshot_path: str = None) -> str:
        """
        AI分析测试失败原因

        Args:
            error_message: 错误信息
            screenshot_path: 失败截图路径
        """
        xml = ""
        try:
            xml = driver_manager.driver.page_source[:4000]
        except Exception:
            pass

        prompt = f"""一个App自动化测试用例失败了，请分析可能的原因。

## 错误信息
{error_message}

## 当前页面XML (部分)
```xml
{xml}
```

## 要求
1. 分析失败的可能原因
2. 给出修复建议
3. 如果是元素定位问题，建议替代定位策略
"""
        return self._llm.ask(prompt, system=SYSTEM_PROMPT)
