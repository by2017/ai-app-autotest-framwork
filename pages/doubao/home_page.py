"""豆包App - 首页"""

import time
import allure
from loguru import logger

from core.page import BasePage
from utils.report import step, attach_screenshot


class HomePage(BasePage):
    """豆包首页 - 核心交互页"""

    page_name = "home"
    app_name = "doubao"

    @step("检查首页加载完成")
    def is_loaded(self) -> bool:
        """检查首页是否已加载"""
        # 优先用原生元素检测
        result = self.find_safe(element_key="chat_input")
        if result:
            return True
        # 回退OCR：检测输入框占位文本
        return self.exists(ocr_text="输入你想问的问题", timeout=5)

    @step("输入问题: {text}")
    def type_question(self, text: str):
        """在输入框中输入问题"""
        # 策略1: 原生定位输入框
        input_elem = self.find_safe(element_key="chat_input")
        if input_elem:
            input_elem.click()
            time.sleep(0.3)
            input_elem.clear()
            input_elem.send_keys(text)
            logger.info(f"原生输入: '{text}'")
            return

        # 策略2: OCR定位输入框
        self.input_text_by_ocr("输入你想问的问题", text)

    @step("发送消息")
    def send_message(self):
        """点击发送按钮"""
        # 策略1: 原生定位
        send_btn = self.find_safe(element_key="send_btn")
        if send_btn:
            send_btn.click()
            logger.info("原生点击发送")
            return

        # 策略2: OCR
        self.tap(ocr_text="发送")

    @step("提问: {question}")
    def ask_question(self, question: str):
        """完整提问流程: 输入 + 发送"""
        self.type_question(question)
        time.sleep(0.5)
        self.send_message()
        logger.info(f"已发送问题: '{question}'")

    @step("等待回答完成")
    def wait_for_answer(self, timeout: int = 30) -> bool:
        """等待豆包回答完成 (检测'停止'按钮消失)"""
        deadline = time.time() + timeout
        # 先等"停止"按钮出现 (说明开始回答)
        time.sleep(2)
        while time.time() < deadline:
            # 如果停止按钮还在，说明还在生成
            stop = self.find_safe(element_key="stop_btn")
            if not stop:
                # 再等2秒确认
                time.sleep(2)
                stop = self.find_safe(element_key="stop_btn")
                if not stop:
                    logger.info("回答生成完成")
                    return True
            time.sleep(1)
        logger.warning("等待回答超时")
        return False

    @step("获取最后一条回答")
    def get_last_answer(self) -> str:
        """获取最新的AI回答文本"""
        # 策略1: 原生定位消息列表
        try:
            from core.locator import SmartLocator
            locator = self._locator
            page_locators = locator.load_page(self.page_name)
            # 获取所有消息文本元素
            msgs = self.driver.find_elements(
                by="xpath",
                value='(//android.widget.TextView[contains(@resource-id,"text")])'
            )
            if msgs:
                # 取最后一个非空文本
                for elem in reversed(msgs):
                    text = elem.text
                    if text and len(text) > 5:
                        return text
        except Exception as e:
            logger.debug(f"原生获取回答失败: {e}")

        # 策略2: OCR - 截图识别下半屏
        screenshot = self.driver.get_screenshot_as_png()
        from PIL import Image
        import io
        img = Image.open(io.BytesIO(screenshot))
        # 取下半屏
        from utils.image import crop_bottom_half
        bottom = crop_bottom_half(img)

        from core.ocr_engine import get_ocr
        results = get_ocr().recognize(bottom)
        if results:
            # 拼接所有识别到的文本
            texts = [r.text for r in results if len(r.text) > 2]
            return "\n".join(texts[-5:])  # 取最后几条

        return ""

    @step("切换Tab: {tab_name}")
    def switch_tab(self, tab_name: str):
        """切换底部Tab"""
        tab_map = {
            "首页": "tab_home",
            "发现": "tab_discover",
            "我的": "tab_me",
        }
        key = tab_map.get(tab_name)
        if key:
            self.tap(element_key=key)
        else:
            self.tap(ocr_text=tab_name)
        time.sleep(1)
        logger.info(f"切换Tab: {tab_name}")
