"""核心模块"""

from .config import config, Config
from .driver import driver_manager, DriverManager
from .ocr_engine import get_ocr, OCREngine, OCRResult
from .cv_engine import cv_engine, CVEngine, CVMatch, CVRegion
from .locator import SmartLocator, CVElement
from .page import BasePage
from .llm_client import get_llm, LLMClient, LLMMessage
from .ai_agent import AITestAgent, TestStep
