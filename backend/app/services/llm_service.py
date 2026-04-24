"""LLM服务模块(OpenAI兼容实现)"""

import os
from typing import Optional

import httpx

from ..config import get_settings


class OpenAICompatibleLLM:
    """简化的OpenAI兼容聊天模型客户端"""

    def __init__(
        self,
        api_key: str,
        base_url: str,
        model: str,
        timeout: int = 60,
    ):
        self.api_key = api_key
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.provider = "openai-compatible"
        self.timeout = timeout

    def generate(
        self,
        user_prompt: str,
        system_prompt: Optional[str] = None,
        temperature: float = 0.2,
    ) -> str:
        """调用聊天补全接口并返回文本结果"""
        messages = []
        if system_prompt:
            messages.append({"role": "system", "content": system_prompt})
        messages.append({"role": "user", "content": user_prompt})

        response = httpx.post(
            f"{self.base_url}/chat/completions",
            headers={
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json",
            },
            json={
                "model": self.model,
                "messages": messages,
                "temperature": temperature,
            },
            timeout=self.timeout,
        )
        response.raise_for_status()
        payload = response.json()
        choices = payload.get("choices", [])
        if not choices:
            raise ValueError("LLM未返回有效choices")
        return choices[0]["message"]["content"]


# 全局LLM实例
_llm_instance = None


def get_llm() -> OpenAICompatibleLLM:
    """获取LLM实例(单例模式)"""
    global _llm_instance

    if _llm_instance is None:
        settings = get_settings()
        api_key = os.getenv("LLM_API_KEY") or os.getenv("OPENAI_API_KEY") or settings.openai_api_key
        base_url = os.getenv("LLM_BASE_URL") or os.getenv("OPENAI_BASE_URL") or settings.openai_base_url
        model = os.getenv("LLM_MODEL_ID") or os.getenv("OPENAI_MODEL") or settings.openai_model

        if not api_key:
            raise ValueError("未配置LLM_API_KEY或OPENAI_API_KEY")

        _llm_instance = OpenAICompatibleLLM(
            api_key=api_key,
            base_url=base_url,
            model=model,
            timeout=settings.llm_timeout,
        )

        print("✅ LLM服务初始化成功")
        print(f"   提供商: {_llm_instance.provider}")
        print(f"   模型: {_llm_instance.model}")
        print(f"   超时时间: {settings.llm_timeout}秒")

    return _llm_instance


def reset_llm():
    """重置LLM实例(用于测试或重新配置)"""
    global _llm_instance
    _llm_instance = None

