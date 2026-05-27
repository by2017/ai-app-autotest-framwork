"""豆包App - AI驱动的智能测试用例

这些测试用例展示了LLM集成的三大核心能力:
1. 自然语言步骤执行
2. AI智能断言
3. 页面理解和分析
"""

import time
import pytest
import allure


# ════════════════════════════════════════════════════════════════════
# 测试类1: 自然语言测试步骤执行
# ════════════════════════════════════════════════════════════════════

@allure.epic("豆包App")
@allure.feature("AI驱动测试")
class TestNaturalLanguageSteps:
    """用自然语言描述测试步骤，AI自动解析并执行"""

    @allure.story("自然语言: 简单对话")
    @allure.severity(allure.severity_level.CRITICAL)
    @pytest.mark.ai
    @pytest.mark.smoke
    def test_nl_simple_chat(self, splash, home):
        """自然语言: 打开豆包，发送问题，验证回答"""
        from core.ai_agent import AITestAgent

        # 启动App
        splash.enter_app()
        time.sleep(2)

        agent = AITestAgent(page=home)

        results = agent.execute_steps("""
            1. 在输入框中输入"你好，请做个自我介绍"
            2. 点击发送按钮
            3. 等待5秒
            4. 断言页面上应该显示AI的回复内容
        """)

        home.screenshot("nl_simple_chat")
        assert all(r.get("success") for r in results), \
            f"步骤执行失败: {[r for r in results if not r.get('success')]}"

    @allure.story("自然语言: 多步搜索")
    @allure.severity(allure.severity_level.CRITICAL)
    @pytest.mark.ai
    def test_nl_search_flow(self, splash, home):
        """自然语言: 导航到发现Tab，搜索内容"""
        from core.ai_agent import AITestAgent

        splash.enter_app()
        time.sleep(2)

        agent = AITestAgent(page=home)
        results = agent.execute_steps("""
            1. 点击底部的"发现"Tab
            2. 等待2秒
            3. 断言当前页面显示了"发现"相关内容
            4. 点击底部的"首页"Tab
            5. 断言当前页面显示了输入框
        """)

        home.screenshot("nl_search_flow")
        assert all(r.get("success") for r in results), \
            f"失败: {[r for r in results if not r.get('success')]}"


# ════════════════════════════════════════════════════════════════════
# 测试类2: AI智能断言
# ════════════════════════════════════════════════════════════════════

@allure.epic("豆包App")
@allure.feature("AI断言")
class TestAIAssertions:
    """AI智能断言 - 用自然语言描述期望"""

    @allure.story("AI断言: 页面元素存在")
    @allure.severity(allure.severity_level.CRITICAL)
    @pytest.mark.ai
    def test_ai_assert_element_exists(self, splash, home):
        """AI断言: 首页应该有输入框"""
        from core.ai_agent import AITestAgent

        splash.enter_app()
        time.sleep(2)

        agent = AITestAgent(page=home)

        assert agent.ai_assert("页面上有一个可以输入文字的输入框"), \
            "AI断言失败: 应该有输入框"

        home.screenshot("ai_assert_element")

    @allure.story("AI断言: 对话回答验证")
    @allure.severity(allure.severity_level.CRITICAL)
    @pytest.mark.ai
    def test_ai_assert_answer_quality(self, splash, home):
        """AI断言: 发送问题后应该得到有意义的回答"""
        from core.ai_agent import AITestAgent

        splash.enter_app()
        time.sleep(2)

        # 发送问题
        home.ask_question("什么是人工智能？")
        time.sleep(5)
        home.wait_for_answer(timeout=30)

        agent = AITestAgent(page=home)

        # AI断言: 回答应该和人工智能相关
        assert agent.ai_assert("页面上显示了关于人工智能的回复内容"), \
            "AI断言失败: 回答内容不相关"

        # AI断言: 回答应该足够详细
        assert agent.ai_assert("回复内容长度足够，不是一个简短的敷衍回答"), \
            "AI断言失败: 回答太短"

        home.screenshot("ai_assert_answer")


# ════════════════════════════════════════════════════════════════════
# 测试类3: 页面理解和分析
# ════════════════════════════════════════════════════════════════════

@allure.epic("豆包App")
@allure.feature("页面理解")
class TestPageUnderstanding:
    """AI页面理解能力"""

    @allure.story("分析首页结构")
    @allure.severity(allure.severity_level.NORMAL)
    @pytest.mark.ai
    def test_analyze_home_page(self, splash, home):
        """AI分析首页结构"""
        from core.ai_agent import AITestAgent

        splash.enter_app()
        time.sleep(2)

        agent = AITestAgent(page=home)
        analysis = agent.describe_page()

        home.screenshot("analyze_home")
        print(f"\n页面分析结果: {analysis}")

        assert analysis.get("page_name"), "AI未识别页面名称"
        assert analysis.get("page_type"), "AI未识别页面类型"

    @allure.story("分析对话页")
    @allure.severity(allure.severity_level.NORMAL)
    @pytest.mark.ai
    def test_analyze_after_chat(self, splash, home):
        """AI分析对话后的页面状态"""
        from core.ai_agent import AITestAgent

        splash.enter_app()
        time.sleep(2)

        home.ask_question("你好")
        time.sleep(5)
        home.wait_for_answer(timeout=20)

        agent = AITestAgent(page=home)
        answer = agent.analyze_page("当前页面上是否有AI的回复？回复的大致内容是什么？")

        home.screenshot("analyze_chat")
        print(f"\nAI分析: {answer}")
        assert answer and len(answer) > 20, "AI分析过于简短"


# ════════════════════════════════════════════════════════════════════
# 测试类4: 测试用例生成
# ════════════════════════════════════════════════════════════════════

@allure.epic("豆包App")
@allure.feature("AI生成测试")
class TestAIGeneration:
    """AI自动生成测试用例"""

    @allure.story("生成对话测试步骤")
    @allure.severity(allure.severity_level.NORMAL)
    @pytest.mark.ai
    def test_generate_chat_tests(self):
        """AI生成豆包对话功能的测试步骤"""
        from core.ai_agent import AITestAgent

        agent = AITestAgent()
        steps = agent.generate_test_steps(
            "测试豆包App的AI对话功能，包括发送消息、接收回复、多轮对话",
            app_name="doubao",
        )

        print(f"\nAI生成的测试步骤:\n{steps}")
        assert steps and len(steps) > 100, "生成的测试步骤过于简短"

    @allure.story("失败原因分析")
    @allure.severity(allure.severity_level.NORMAL)
    @pytest.mark.ai
    def test_explain_failure(self):
        """AI分析测试失败原因"""
        from core.ai_agent import AITestAgent

        agent = AITestAgent()
        analysis = agent.explain_failure(
            "NoSuchElementException: 未找到元素 id=com.lark.doubao:id/send_btn, "
            "timeout=15s, locator={id: send_btn, accessibility_id: '发送'}"
        )

        print(f"\n失败分析:\n{analysis}")
        assert analysis and "建议" in analysis or "原因" in analysis, "分析缺乏实质内容"


# ════════════════════════════════════════════════════════════════════
# 测试类5: 多模型切换
# ════════════════════════════════════════════════════════════════════

@allure.epic("豆包App")
@allure.feature("多模型")
class TestMultiModel:
    """多LLM模型切换测试"""

    @allure.story("模型切换")
    @allure.severity(allure.severity_level.NORMAL)
    @pytest.mark.ai
    def test_switch_model(self, splash, home):
        """测试不同模型执行相同任务"""
        from core.ai_agent import AITestAgent
        from core.llm_client import get_llm

        splash.enter_app()
        time.sleep(2)

        # 遍历配置中的所有模型
        llm = get_llm()
        for provider_name in llm._providers:
            try:
                llm.use(provider_name)
                agent = AITestAgent(page=home, provider=provider_name)

                analysis = agent.analyze_page("这个页面是什么页面？")
                print(f"\n[{provider_name}] 分析: {analysis[:100]}...")
                home.screenshot(f"model_{provider_name}")
            except Exception as e:
                print(f"\n[{provider_name}] 跳过 (连接失败): {e}")
                continue
