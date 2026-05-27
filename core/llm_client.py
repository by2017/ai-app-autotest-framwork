"""LLM客户端 - 多模型统一接口

支持 OpenAI 兼容 API: MIMO / GPT / DeepSeek / 豆包 / SiliconFlow / Ollama
"""

import os
import json
import time
from typing import Generator, Optional
from dataclasses import dataclass, field
from pathlib import Path

import yaml
from loguru import logger


@dataclass
class LLMMessage:
    """消息结构"""
    role: str       # system / user / assistant
    content: str


@dataclass
class LLMResponse:
    """LLM响应"""
    content: str
    model: str = ""
    usage: dict = field(default_factory=dict)
    latency: float = 0.0

    @property
    def prompt_tokens(self) -> int:
        return self.usage.get("prompt_tokens", 0)

    @property
    def completion_tokens(self) -> int:
        return self.usage.get("completion_tokens", 0)

    @property
    def total_tokens(self) -> int:
        return self.usage.get("total_tokens", 0)


class LLMClient:
    """LLM统一客户端 - 支持多Provider切换"""

    def __init__(self, provider_name: str = None):
        self._providers = {}
        self._active_provider = None
        self._client = None
        self._debug = False
        self._log_prompts = True
        self._log_responses = True
        self._load_config()

        if provider_name:
            self.use(provider_name)
        elif self._providers:
            # 使用配置中的默认provider
            self.use(list(self._providers.keys())[0])

    def _load_config(self):
        """加载LLM配置"""
        config_dir = Path(__file__).parent.parent / "config"
        config_file = config_dir / "llm_providers.yaml"

        if not config_file.exists():
            logger.warning(f"LLM配置不存在: {config_file}")
            return

        with open(config_file, "r", encoding="utf-8") as f:
            data = yaml.safe_load(f) or {}

        llm_cfg = data.get("llm", {})
        self._debug = llm_cfg.get("debug", False)
        self._log_prompts = llm_cfg.get("log_prompts", True)
        self._log_responses = llm_cfg.get("log_responses", True)

        providers = llm_cfg.get("providers", {})
        for name, cfg in providers.items():
            # 支持环境变量替换: ${VAR_NAME}
            api_key = cfg.get("api_key", "")
            if api_key.startswith("${") and api_key.endswith("}"):
                env_var = api_key[2:-1]
                api_key = os.environ.get(env_var, "")

            self._providers[name] = {
                "base_url": cfg.get("base_url"),
                "api_key": api_key,
                "model": cfg.get("model"),
                "max_tokens": cfg.get("max_tokens", 4096),
                "temperature": cfg.get("temperature", 0.1),
            }

    def use(self, provider_name: str) -> "LLMClient":
        """切换到指定的Provider"""
        if provider_name not in self._providers:
            available = ", ".join(self._providers.keys())
            raise ValueError(f"Provider '{provider_name}' 不在配置中。可用: {available}")

        cfg = self._providers[provider_name]
        self._active_provider = provider_name

        # 延迟导入openai
        from openai import OpenAI
        self._client = OpenAI(
            api_key=cfg["api_key"] or "sk-placeholder",
            base_url=cfg["base_url"],
        )
        logger.info(f"LLM切换到: {provider_name} ({cfg['model']})")
        return self

    @property
    def current_provider(self) -> str:
        return self._active_provider

    @property
    def current_model(self) -> str:
        if self._active_provider:
            return self._providers[self._active_provider].get("model", "")
        return ""

    def chat(
        self,
        messages: list[LLMMessage],
        temperature: float = None,
        max_tokens: int = None,
        json_mode: bool = False,
    ) -> LLMResponse:
        """
        发送对话请求

        Args:
            messages: 消息列表
            temperature: 温度 (覆盖默认)
            max_tokens: 最大token (覆盖默认)
            json_mode: 返回JSON格式
        """
        if not self._client:
            raise RuntimeError("LLM未初始化，请先调用 use('provider_name')")

        cfg = self._providers[self._active_provider]
        model = cfg["model"]

        msg_dicts = [{"role": m.role, "content": m.content} for m in messages]

        if self._log_prompts:
            for m in messages:
                content_preview = m.content[:200] + "..." if len(m.content) > 200 else m.content
                logger.debug(f"[LLM {m.role}] {content_preview}")

        kwargs = {
            "model": model,
            "messages": msg_dicts,
            "max_tokens": max_tokens or cfg["max_tokens"],
            "temperature": temperature if temperature is not None else cfg["temperature"],
        }
        if json_mode:
            kwargs["response_format"] = {"type": "json_object"}

        start = time.time()
        try:
            response = self._client.chat.completions.create(**kwargs)
        except Exception as e:
            logger.error(f"LLM请求失败 [{self._active_provider}]: {e}")
            raise

        latency = time.time() - start
        content = response.choices[0].message.content or ""
        usage = {}
        if response.usage:
            usage = {
                "prompt_tokens": response.usage.prompt_tokens,
                "completion_tokens": response.usage.completion_tokens,
                "total_tokens": response.usage.total_tokens,
            }

        if self._log_responses:
            preview = content[:300] + "..." if len(content) > 300 else content
            logger.info(
                f"[LLM {model}] {usage.get('total_tokens', '?')} tokens, "
                f"{latency:.1f}s\n{preview}"
            )

        return LLMResponse(
            content=content,
            model=model,
            usage=usage,
            latency=latency,
        )

    def ask(
        self,
        prompt: str,
        system: str = None,
        **kwargs,
    ) -> str:
        """
        简单问答接口

        Args:
            prompt: 用户问题
            system: 系统提示词
        """
        messages = []
        if system:
            messages.append(LLMMessage(role="system", content=system))
        messages.append(LLMMessage(role="user", content=prompt))

        response = self.chat(messages, **kwargs)
        return response.content

    def ask_json(self, prompt: str, system: str = None, **kwargs) -> dict:
        """问答并返回JSON"""
        content = self.ask(prompt, system=system, json_mode=True, **kwargs)
        # 尝试提取JSON
        content = content.strip()
        if content.startswith("```"):
            # 去掉markdown代码块
            lines = content.splitlines()
            content = "\n".join(lines[1:-1] if lines[-1].strip() == "```" else lines[1:])
        try:
            return json.loads(content)
        except json.JSONDecodeError:
            logger.warning(f"LLM返回非JSON内容: {content[:200]}")
            return {"raw": content}


# 全局单例
_llm_client: Optional[LLMClient] = None


def get_llm(provider: str = None) -> LLMClient:
    """获取全局LLM客户端"""
    global _llm_client
    if _llm_client is None:
        _llm_client = LLMClient(provider_name=provider)
    elif provider and _llm_client.current_provider != provider:
        _llm_client.use(provider)
    return _llm_client
