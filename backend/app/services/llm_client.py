"""大模型客户端：OpenAI 兼容的 chat/completions 接口。

通过环境变量配置，未配置 API key 时所有调用返回 None，
调用方应回退到本地规则逻辑，保证系统离线可用：

- HISTORIA_LLM_BASE_URL  接口地址，默认 https://api.deepseek.com
                         （任何 OpenAI 兼容服务均可，如 DeepSeek、通义、本地 vLLM）
- HISTORIA_LLM_API_KEY   访问密钥；不设置表示未接入大模型
- HISTORIA_LLM_MODEL     模型名，默认 deepseek-chat

只用标准库实现，不引入额外依赖；网络错误、超时、非 JSON 响应一律返回 None。
"""

import json
import os
import urllib.error
import urllib.request

_TIMEOUT_SECONDS = 20


def configured() -> bool:
    """是否已配置大模型（有 API key 即视为已接入）。"""
    return bool(os.environ.get("HISTORIA_LLM_API_KEY"))


def chat(messages: list[dict], temperature: float = 0.0,
         json_object: bool = False) -> str | None:
    """调用 chat/completions，返回回复文本；任何失败都返回 None。"""
    api_key = os.environ.get("HISTORIA_LLM_API_KEY")
    if not api_key:
        return None
    base_url = os.environ.get(
        "HISTORIA_LLM_BASE_URL", "https://api.deepseek.com").rstrip("/")
    model = os.environ.get("HISTORIA_LLM_MODEL", "deepseek-chat")

    payload = {
        "model": model,
        "messages": messages,
        "temperature": temperature,
        "stream": False,
    }
    if json_object:
        payload["response_format"] = {"type": "json_object"}

    req = urllib.request.Request(
        f"{base_url}/v1/chat/completions",
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {api_key}",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=_TIMEOUT_SECONDS) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        return data["choices"][0]["message"]["content"]
    except (urllib.error.URLError, KeyError, IndexError, ValueError, OSError):
        return None
