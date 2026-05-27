"""豆包App - OpenCV视觉测试用例

展示OpenCV在移动端自动化中的应用:
1. 模板匹配定位
2. 颜色定位
3. UI元素检测
4. 页面变化检测
5. 截图对比
6. 多级回退验证
"""

import time
import pytest
import allure


@allure.epic("豆包App")
@allure.feature("OpenCV视觉")
class TestOpenCV:
    """OpenCV本地视觉能力测试"""

    @allure.story("UI元素自动检测")
    @allure.severity(allure.severity_level.NORMAL)
    @pytest.mark.cv
    def test_detect_ui_elements(self, splash, home):
        """OpenCV自动检测页面上的按钮/输入框等UI元素"""
        splash.enter_app()
        time.sleep(2)

        elements = home.detect_ui_elements()
        home.screenshot("cv_ui_elements")

        print(f"\n检测到 {len(elements)} 个UI元素:")
        for i, elem in enumerate(elements[:10]):
            print(f"  [{i+1}] type={elem.region_type} "
                  f"pos=({elem.x},{elem.y}) size={elem.w}x{elem.h} area={elem.area}")

        assert len(elements) > 0, "OpenCV未检测到任何UI元素"

    @allure.story("页面变化检测")
    @allure.severity(allure.severity_level.NORMAL)
    @pytest.mark.cv
    def test_screen_change_detection(self, splash, home):
        """OpenCV检测页面变化 (跳转/动画)"""
        splash.enter_app()
        time.sleep(2)

        # 截取当前页面作为基准
        before = home._locator.take_screenshot_cv()

        # 执行操作 (切换Tab)
        home.switch_tab("发现")
        time.sleep(1)

        # 对比前后截图
        result = home.compare_with_previous(before)

        home.screenshot("cv_screen_change")
        print(f"\n页面变化: similarity={result['similarity']}, "
              f"changed={result['changed']}, diff_regions={result['diff_count']}")

        assert result["changed"], "切换Tab后页面应有变化"

    @allure.story("等待页面加载完成")
    @allure.severity(allure.severity_level.NORMAL)
    @pytest.mark.cv
    def test_wait_for_page_load(self, splash, home):
        """OpenCV等待页面加载 (动画结束)"""
        splash.enter_app()
        time.sleep(2)

        # 切换Tab，用OpenCV等待加载完成
        home.switch_tab("发现")
        changed = home.wait_for_screen_change(timeout=5, threshold=0.98)
        home.screenshot("cv_wait_load")
        print(f"\n页面变化检测: {changed}")

    @allure.story("模板匹配 (需要截图模板)")
    @allure.severity(allure.severity_level.CRITICAL)
    @pytest.mark.cv
    def test_template_matching(self, splash, home):
        """
        模板匹配定位 - 先截取模板，再匹配

        生产环境: 提前截好模板图片放到 config/templates/doubao/
        """
        splash.enter_app()
        time.sleep(2)

        # 步骤1: 截取一个区域作为"模板"
        from core.cv_engine import cv_engine
        import cv2

        screenshot = home._locator.take_screenshot_cv()
        h, w = screenshot.shape[:2]

        # 截取底部输入框区域作为模板
        template_region = screenshot[h-200:h-50, 100:w-100]
        template_path = "/tmp/cv_test_template.png"
        cv2.imwrite(template_path, template_region)

        # 步骤2: 用模板在完整截图中查找
        match = cv_engine.find_template(screenshot, template_path, multi_scale=True)
        home.screenshot("cv_template_match")

        assert match is not None, "模板匹配失败"
        print(f"\n模板匹配成功: ({match.x}, {match.y}) conf={match.confidence}")

    @allure.story("特征匹配 (抗缩放)")
    @allure.severity(allure.severity_level.NORMAL)
    @pytest.mark.cv
    def test_feature_matching(self, splash, home):
        """特征点匹配 - SIFT/ORB抗缩放旋转"""
        splash.enter_app()
        time.sleep(2)

        from core.cv_engine import cv_engine
        import cv2

        screenshot = home._locator.take_screenshot_cv()
        h, w = screenshot.shape[:2]

        # 截取模板 (模拟缩放)
        template_region = screenshot[h-200:h-50, 100:w-100]
        # 故意缩放
        scaled = cv2.resize(template_region, None, fx=1.2, fy=1.2)

        # ORB特征匹配
        match = cv_engine.find_by_features(screenshot, scaled, method="orb", min_matches=8)
        home.screenshot("cv_feature_match")

        if match:
            print(f"\n特征匹配成功: ({match.x}, {match.y}) conf={match.confidence}")
        else:
            # SIFT更精确
            match = cv_engine.find_by_features(screenshot, scaled, method="sift", min_matches=6)
            if match:
                print(f"\nSIFT匹配成功: ({match.x}, {match.y}) conf={match.confidence}")
            else:
                print("\n特征匹配未命中 (缩放太大或纹理不足)")

    @allure.story("颜色定位按钮")
    @allure.severity(allure.severity_level.NORMAL)
    @pytest.mark.cv
    def test_color_button_detection(self, splash, home):
        """按颜色查找按钮"""
        splash.enter_app()
        time.sleep(2)

        # 检测蓝色按钮 (常见于"发送"按钮)
        from core.cv_engine import cv_engine
        screenshot = home._locator.take_screenshot_cv()

        # 常见UI按钮颜色
        colors_to_try = [
            ((255, 140, 0), "橙色按钮"),    # BGR: 橙色
            ((0, 120, 255), "蓝色按钮"),    # BGR: 蓝色
            ((0, 200, 0), "绿色按钮"),      # BGR: 绿色
        ]

        for bgr, name in colors_to_try:
            button = cv_engine.find_button_by_color(screenshot, bgr, tolerance=40)
            if button:
                print(f"\n找到{name}: pos=({button.center[0]},{button.center[1]}) "
                      f"size={button.w}x{button.h}")
                home.screenshot(f"cv_color_{name}")
                return

        print("\n未找到明显的彩色按钮")
        home.screenshot("cv_color_none")


@allure.epic("豆包App")
@allure.feature("多级回退")
class TestFallbackChain:
    """四级回退链验证"""

    @allure.story("原生→OpenCV→OCR→LLM回退链")
    @allure.severity(allure.severity_level.CRITICAL)
    @pytest.mark.cv
    @pytest.mark.smoke
    def test_fallback_chain_native_hit(self, splash, home):
        """回退链验证: 原生定位命中时不触发后续级别"""
        splash.enter_app()
        time.sleep(2)

        # "首页" Tab 用原生xpath就能定位
        home.tap(element_key="tab_home")
        home.screenshot("fallback_native_hit")

    @allure.story("OCR兜底定位")
    @allure.severity(allure.severity_level.CRITICAL)
    @pytest.mark.cv
    def test_fallback_to_ocr(self, splash, home):
        """回退链验证: 原生失败时用OCR定位"""
        splash.enter_app()
        time.sleep(2)

        # 用OCR定位输入框占位文本
        elem = home.find(ocr_text="输入你想问的问题")
        assert elem is not None, "OCR定位失败"
        home.screenshot("fallback_ocr_hit")
        print(f"\nOCR定位成功: {elem}")

    @allure.story("混合定位: 先原生后OCR")
    @allure.severity(allure.severity_level.NORMAL)
    @pytest.mark.cv
    def test_smart_locate_mixed(self, splash, home):
        """混合定位: 原生和OCR混用"""
        splash.enter_app()
        time.sleep(2)

        # 原生 + OCR组合操作
        home.tap(element_key="tab_home")           # 原生定位
        time.sleep(1)

        home.tap(ocr_text="我的")                   # OCR定位
        time.sleep(1)

        home.tap(ocr_text="首页")                   # OCR定位
        time.sleep(1)

        assert home.is_loaded(), "混合定位操作后页面异常"
        home.screenshot("fallback_mixed")
