"""
LLM Client abstraction.

Add a new provider by subclassing BaseLLMClient and
registering it in get_client(). Nothing else changes.
"""

from __future__ import annotations
from abc import ABC, abstractmethod
from typing import Optional
import os

from config import DEFAULT_PROVIDER, PROVIDER_CONFIGS


# ── Base ──────────────────────────────────────────────────────────────────────

class BaseLLMClient(ABC):

    @abstractmethod
    def complete(
        self,
        system: str,
        messages: list[dict],  # [{"role": "user"|"assistant", "content": str}]
        max_tokens: Optional[int] = None,
        temperature: float = 0.7,
    ) -> str:
        """Return the assistant's reply as a plain string."""
        ...


# ── Anthropic ─────────────────────────────────────────────────────────────────

class AnthropicClient(BaseLLMClient):

    def __init__(self, model: Optional[str] = None, max_tokens: Optional[int] = None):
        try:
            import anthropic
        except ImportError:
            raise ImportError("Run: pip install anthropic")

        cfg = PROVIDER_CONFIGS["anthropic"]
        self.model = model or cfg["model"]
        self.default_max_tokens = max_tokens or cfg["max_tokens"]
        self._client = anthropic.Anthropic(api_key=os.environ.get("ANTHROPIC_API_KEY"))

    def complete(
        self,
        system: str,
        messages: list[dict],
        max_tokens: Optional[int] = None,
        temperature: float = 0.7,
    ) -> str:
        response = self._client.messages.create(
            model=self.model,
            system=system,
            messages=messages,
            max_tokens=max_tokens or self.default_max_tokens,
            temperature=temperature,
        )
        return response.content[0].text


# ── OpenAI ────────────────────────────────────────────────────────────────────

class OpenAIClient(BaseLLMClient):

    def __init__(self, model: Optional[str] = None, max_tokens: Optional[int] = None):
        try:
            from openai import OpenAI
        except ImportError:
            raise ImportError("Run: pip install openai")

        cfg = PROVIDER_CONFIGS["openai"]
        self.model = model or cfg["model"]
        self.default_max_tokens = max_tokens or cfg["max_tokens"]
        self._client = OpenAI(api_key=os.environ.get("OPENAI_API_KEY"))

    def complete(
        self,
        system: str,
        messages: list[dict],
        max_tokens: Optional[int] = None,
        temperature: float = 0.7,
    ) -> str:
        full_messages = [{"role": "system", "content": system}] + messages
        response = self._client.chat.completions.create(
            model=self.model,
            messages=full_messages,
            max_tokens=max_tokens or self.default_max_tokens,
            temperature=temperature,
        )
        return response.choices[0].message.content


# ── Ollama (local) ────────────────────────────────────────────────────────────

class OllamaClient(BaseLLMClient):

    def __init__(self, model: Optional[str] = None, max_tokens: Optional[int] = None):
        try:
            import requests
        except ImportError:
            raise ImportError("Run: pip install requests")

        cfg = PROVIDER_CONFIGS["ollama"]
        self.model = model or cfg["model"]
        self.base_url = cfg["base_url"]
        self.default_max_tokens = max_tokens or cfg["max_tokens"]
        import requests as _req
        self._requests = _req

    def complete(
        self,
        system: str,
        messages: list[dict],
        max_tokens: Optional[int] = None,
        temperature: float = 0.7,
    ) -> str:
        full_messages = [{"role": "system", "content": system}] + messages
        payload = {
            "model": self.model,
            "messages": full_messages,
            "stream": False,
            "options": {
                "num_predict": max_tokens or self.default_max_tokens,
                "temperature": temperature,
            },
        }
        resp = self._requests.post(
            f"{self.base_url}/api/chat",
            json=payload,
            timeout=120,
        )
        resp.raise_for_status()
        return resp.json()["message"]["content"]


# ── Gemini (Google) ───────────────────────────────────────────────────────────

class GeminiClient(BaseLLMClient):

    def __init__(self, model: Optional[str] = None, max_tokens: Optional[int] = None):
        try:
            from google import genai
        except ImportError:
            raise ImportError("Run: pip install google-genai")

        cfg = PROVIDER_CONFIGS["gemini"]
        self.model = model or cfg["model"]
        self.default_max_tokens = max_tokens or cfg["max_tokens"]
        
        self._client = genai.Client(api_key=os.environ.get("GEMINI_API_KEY"))

    def complete(
        self,
        system: str,
        messages: list[dict],
        max_tokens: Optional[int] = None,
        temperature: float = 0.7,
    ) -> str:
        from google.genai import types

        # Convert standard schema to Gemini schema
        gemini_messages = []
        for msg in messages:
            role = "model" if msg["role"] == "assistant" else "user"
            gemini_messages.append(types.Content(role=role, parts=[types.Part(text=msg["content"])]))
            
        config = types.GenerateContentConfig(
            max_output_tokens=max_tokens or self.default_max_tokens,
            temperature=temperature,
            system_instruction=system
        )
        
        response = self._client.models.generate_content(
            model=self.model,
            contents=gemini_messages,
            config=config
        )
        return response.text


# ── Factory ───────────────────────────────────────────────────────────────────

_REGISTRY: dict[str, type[BaseLLMClient]] = {
    "anthropic": AnthropicClient,
    "openai": OpenAIClient,
    "ollama": OllamaClient,
    "gemini": GeminiClient,
}


def get_client(provider: Optional[str] = None, **kwargs) -> BaseLLMClient:
    """
    Returns an LLM client for the given provider.
    Falls back to DEFAULT_PROVIDER if not specified.

    Usage:
        client = get_client()                        # default
        client = get_client("openai")                # explicit
        client = get_client("anthropic", model="claude-haiku-4-5-20251001")  # override model
    """
    provider = provider or DEFAULT_PROVIDER
    if provider not in _REGISTRY:
        raise ValueError(
            f"Unknown provider '{provider}'. "
            f"Available: {list(_REGISTRY.keys())}"
        )
    return _REGISTRY[provider](**kwargs)


def register_provider(name: str, client_class: type[BaseLLMClient]) -> None:
    """Extend the registry with a custom provider at runtime."""
    _REGISTRY[name] = client_class
