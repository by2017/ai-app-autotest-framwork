"""豆包App - 对话页"""

import time
import allure
from loguru import logger

from core.page import BasePage
from utils.report import step


class ChatPage(BasePage):
    """豆包对话页 - AI对话交互"""

    page_name = "chat"
    app_name = "doubao"

    @step("检查对话页加载")
    def is_loaded(self) -> bool:
        return self.exists(element_key="input_box") or self.exists(ocr_text="输入你想问的问题")

    @step("发送消息: {text}")
    def send_message(self, text: str):
        """发送消息"""
        input_box = self.find_safe(element_key="input_box")
        if input_box:
            input_box.click()
            time.sleep(0.3)
            input_box.clear()
            input_box.send_keys(text)
        else:
            self.input_text_by_ocr("输入你想问的问题", text)
        time.sleep(0.5)
        self.tap(element_key="send_btn") if self.exists(element_key="send_btn") else self.tap(ocr_text="发送")

    @step("等待AI回复完成")
    def wait_response(self, timeout: int = 60) -> bool:
        """等待AI回复完成"""
        time.sleep(3)  # 等待开始生成
        deadline = time.time() + timeout
        while time.time() < deadline:
            # 检查是否有"停止"按钮
            stop = self.find_safe(element_key="stop_btn") or self.find_safe(ocr_text="停止")
            if not stop:
                time.sleep(2)
                stop = self.find_safe(element_key="stop_btn") or self.find_safe(ocr_text="停止")
                if not stop:
                    return True
            time.sleep(1.5)
        return False

    @step("获取最新AI回复")
    def get_latest_response(self) -> str:
        """获取最新AI回复的完整文本"""
        # 尝试通过XML获取
        try:
            elements = self.driver.find_elements(
                "xpath",
                '//android.widget.TextView[@resource-id]'
            )
            texts = []
            for elem in elements:
                t = elem.text
                if t and len(t) > 3:
                    texts.append(t)
            # AI回复通常是最长的几个文本块
            if texts:
                # 过滤掉短文本（按钮等），取最长的
                long_texts = [t for t in texts if len(t) > 20]
                if long_texts:
                    return long_texts[-1]
        except Exception:
            pass

        # OCR兜底
        from PIL import Image
        import io
        from utils.image import crop_bottom_half
        from core.ocr_engine import get_ocr

        png = self.driver.get_screenshot_as_png()
        img = Image.open(io.BytesIO(png))
        bottom = crop_bottom_half(img)
        results = get_ocr().recognize(bottom)
        if results:
            return "\n".join([r.text for r in results if len(r.text) > 5])
        return ""

    @step("滚动查看完整回复")
    def scroll_to_see_full_response(self):
        """上滑查看更多回复内容"""
        self.swipe_up()
        time.sleep(0.5)

    @step("停止AI生成")
    def stop_generation(self):
        """停止AI正在生成的回答"""
        stop = self.find_safe(element_key="stop_btn") or self.find_safe(ocr_text="停止")
        if stop:
            stop.click()
            logger.info("已停止AI生成")

    @step("开始新对话")
    def new_conversation(self):
        """开始新的对话"""
        # 通常在输入框旁边有"新对话"按钮，或者通过+号
        new_btn = self.find_safe(ocr_text="新对话")
        if new_btn:
            new_btn.click()
        else:
            # 返回首页再进入
            self.press_back()
            time.sleep(0.5)
