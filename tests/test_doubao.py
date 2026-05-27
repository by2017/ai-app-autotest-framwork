"""豆包App - 完整功能测试用例

测试覆盖:
1. App启动和初始化
2. AI对话核心功能
3. Tab导航
4. 设置页
5. 边界场景和异常处理
"""

import time
import pytest
import allure


# ════════════════════════════════════════════════════════════════════
# 测试类1: App启动
# ════════════════════════════════════════════════════════════════════

@allure.epic("豆包App")
@allure.feature("启动流程")
class TestAppLaunch:
    """App启动和初始化测试"""

    @allure.story("冷启动")
    @allure.severity(allure.severity_level.BLOCKER)
    @pytest.mark.smoke
    def test_cold_start(self, splash, home):
        """验证App冷启动能正常进入首页"""
        home_page = splash.enter_app()
        assert home_page.is_loaded(), "首页未正常加载"
        home_page.screenshot("cold_start_success")

    @allure.story("权限弹窗处理")
    @allure.severity(allure.severity_level.CRITICAL)
    @pytest.mark.smoke
    def test_handle_permissions(self, splash):
        """验证权限弹窗能自动处理"""
        splash.wait_loaded()
        splash.handle_permissions()
        # 不应有权限弹窗阻塞
        time.sleep(2)
        splash.screenshot("permissions_handled")

    @allure.story("引导页跳过")
    @allure.severity(allure.severity_level.NORMAL)
    def test_skip_guide(self, splash):
        """验证引导页/广告可以跳过"""
        splash.wait_loaded()
        splash.skip_if_present()
        time.sleep(1)
        splash.screenshot("guide_skipped")


# ════════════════════════════════════════════════════════════════════
# 测试类2: AI对话核心功能
# ════════════════════════════════════════════════════════════════════

@allure.epic("豆包App")
@allure.feature("AI对话")
class TestAIChat:
    """AI对话核心功能测试"""

    @allure.story("发送简单问题")
    @allure.severity(allure.severity_level.BLOCKER)
    @pytest.mark.smoke
    def test_simple_question(self, splash, home):
        """验证发送简单问题能得到回复"""
        # 启动App
        splash.enter_app()
        time.sleep(2)

        # 发送问题
        home.ask_question("你好，请做个自我介绍")
        time.sleep(3)

        # 等待回答完成
        answered = home.wait_for_answer(timeout=30)
        assert answered, "AI回答超时"

        # 验证有回复内容
        answer = home.get_last_answer()
        home.screenshot("simple_question_answered")
        assert answer, "未获取到AI回答"
        assert len(answer) > 5, f"回答内容过短: {answer}"

    @allure.story("发送中文问题")
    @allure.severity(allure.severity_level.CRITICAL)
    @pytest.mark.smoke
    def test_chinese_question(self, splash, home):
        """验证中文输入和识别"""
        splash.enter_app()
        time.sleep(2)

        home.ask_question("请用中文解释什么是人工智能")
        time.sleep(3)
        answered = home.wait_for_answer(timeout=30)
        assert answered, "中文问题回答超时"
        home.screenshot("chinese_question_answered")

    @allure.story("多轮对话")
    @allure.severity(allure.severity_level.CRITICAL)
    def test_multi_turn_chat(self, splash, home):
        """验证多轮对话上下文连续性"""
        splash.enter_app()
        time.sleep(2)

        # 第一轮
        home.ask_question("我的名字叫小明")
        time.sleep(3)
        home.wait_for_answer(timeout=20)
        home.screenshot("multi_turn_1")

        # 第二轮
        home.ask_question("我叫什么名字？")
        time.sleep(3)
        home.wait_for_answer(timeout=20)
        answer = home.get_last_answer()
        home.screenshot("multi_turn_2")
        # 验证上下文记忆
        assert answer and "小明" in answer, f"上下文记忆失败，回答: {answer}"

    @allure.story("长文本输入")
    @allure.severity(allure.severity_level.NORMAL)
    def test_long_input(self, splash, home):
        """验证长文本输入不崩溃"""
        splash.enter_app()
        time.sleep(2)

        long_text = "请帮我写一篇关于" + "人工智能" * 20 + "的文章"
        home.ask_question(long_text)
        time.sleep(3)
        home.wait_for_answer(timeout=30)
        home.screenshot("long_input_handled")

    @allure.story("空输入")
    @allure.severity(allure.severity_level.NORMAL)
    def test_empty_input(self, splash, home):
        """验证空输入不会崩溃"""
        splash.enter_app()
        time.sleep(2)

        # 不输入任何内容直接点发送
        home.send_message()
        time.sleep(2)
        home.screenshot("empty_input_handled")

    @allure.story("连续快速发送")
    @allure.severity(allure.severity_level.NORMAL)
    def test_rapid_send(self, splash, home):
        """验证快速连续发送不会崩溃"""
        splash.enter_app()
        time.sleep(2)

        for i in range(3):
            home.type_question(f"测试消息 {i+1}")
            time.sleep(0.3)
            home.send_message()
            time.sleep(1)

        time.sleep(5)
        home.screenshot("rapid_send_handled")


# ════════════════════════════════════════════════════════════════════
# 测试类3: 导航功能
# ════════════════════════════════════════════════════════════════════

@allure.epic("豆包App")
@allure.feature("导航")
class TestNavigation:
    """Tab导航测试"""

    @allure.story("切换到发现Tab")
    @allure.severity(allure.severity_level.NORMAL)
    def test_switch_to_discover(self, splash, home):
        """验证切换到发现Tab"""
        splash.enter_app()
        time.sleep(2)
        home.switch_tab("发现")
        home.screenshot("tab_discover")
        # 验证页面切换成功 (用OCR检查页面特征)
        home.assert_text_visible("发现", timeout=5)

    @allure.story("切换到我的Tab")
    @allure.severity(allure.severity_level.NORMAL)
    def test_switch_to_me(self, splash, home, me):
        """验证切换到我的Tab"""
        splash.enter_app()
        time.sleep(2)
        home.switch_tab("我的")
        home.screenshot("tab_me")

    @allure.story("切换回首页Tab")
    @allure.severity(allure.severity_level.NORMAL)
    def test_switch_back_home(self, splash, home):
        """验证切换到其他Tab后能切回首页"""
        splash.enter_app()
        time.sleep(2)
        home.switch_tab("发现")
        time.sleep(1)
        home.switch_tab("首页")
        time.sleep(1)
        assert home.is_loaded(), "切回首页后加载失败"
        home.screenshot("tab_home_back")


# ════════════════════════════════════════════════════════════════════
# 测试类4: 设置页
# ════════════════════════════════════════════════════════════════════

@allure.epic("豆包App")
@allure.feature("设置")
class TestSettings:
    """设置页测试"""

    @allure.story("进入设置页")
    @allure.severity(allure.severity_level.NORMAL)
    def test_open_settings(self, splash, home, me):
        """验证能进入设置页"""
        splash.enter_app()
        time.sleep(2)
        home.switch_tab("我的")
        time.sleep(1)
        me.open_settings()
        me.screenshot("settings_opened")


# ════════════════════════════════════════════════════════════════════
# 测试类5: OCR定位验证
# ════════════════════════════════════════════════════════════════════

@allure.epic("豆包App")
@allure.feature("OCR定位")
class TestOCRLocator:
    """OCR定位能力验证"""

    @allure.story("OCR文字识别精度")
    @allure.severity(allure.severity_level.BLOCKER)
    def test_ocr_accuracy(self, splash, home):
        """验证OCR能正确识别页面文字"""
        splash.enter_app()
        time.sleep(2)

        # OCR识别当前页面所有文字
        from core.ocr_engine import get_ocr
        from PIL import Image
        import io

        png = home.screenshot_bytes()
        img = Image.open(io.BytesIO(png))
        results = get_ocr().recognize(img)

        home.screenshot("ocr_recognized")
        assert len(results) > 0, "OCR未识别到任何文字"

        # 输出识别结果
        for r in results:
            print(f"  识别: '{r.text}' conf={r.confidence} at {r.center}")

    @allure.story("OCR查找特定文本")
    @allure.severity(allure.severity_level.CRITICAL)
    def test_ocr_find_text(self, splash, home):
        """验证OCR能准确定位目标文本"""
        splash.enter_app()
        time.sleep(2)

        # 查找输入框占位文本
        elem = home.find_safe(ocr_text="输入你想问的问题")
        assert elem is not None, "OCR未找到'输入你想问的问题'"
        print(f"  OCR定位结果: {elem}")
        home.screenshot("ocr_find_text")

    @allure.story("模糊匹配")
    @allure.severity(allure.severity_level.NORMAL)
    def test_ocr_fuzzy_match(self, splash, home):
        """验证OCR模糊匹配能力"""
        splash.enter_app()
        time.sleep(2)

        # 模糊查找
        elem = home.find_safe(ocr_text="想问")
        assert elem is not None, "OCR模糊匹配失败"
        home.screenshot("ocr_fuzzy_match")
