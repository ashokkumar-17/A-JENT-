"""OpenAI-compatible client for hosted Llama 3.3 inference.

The client accepts an OpenAI-compatible Chat Completions endpoint and never
logs credentials or provider response bodies.
"""
from __future__ import annotations

import os
import math
from urllib.parse import urlsplit

import requests


class LLMError(RuntimeError):
    """Safe, user-displayable inference failure."""


class LlamaClient:
    def __init__(self):
        self.base_url = os.getenv("LLAMA_API_BASE_URL", "").strip().rstrip("/")
        self.api_key = os.getenv("LLAMA_API_KEY", "").strip()
        self.model = os.getenv("LLAMA_MODEL", "llama-3.3-70b-versatile").strip()
        try:
            self.timeout = float(os.getenv("LLAMA_TIMEOUT_SECONDS", "45"))
        except (TypeError, ValueError):
            self.timeout = 45.0
        if not math.isfinite(self.timeout):
            self.timeout = 45.0

    @property
    def configured(self):
        return bool(self.base_url and self.api_key and self.model)

    def _endpoint(self) -> str:
        if not self.configured:
            raise LLMError(
                "Llama provider is not configured. Set LLAMA_API_BASE_URL, "
                "LLAMA_API_KEY, and LLAMA_MODEL."
            )
        parsed = urlsplit(self.base_url)
        if (
            parsed.scheme not in {"https", "http"}
            or not parsed.hostname
            or parsed.username is not None
            or parsed.password is not None
            or parsed.query
            or parsed.fragment
        ):
            raise LLMError("LLAMA_API_BASE_URL must be a valid HTTP(S) base URL without embedded credentials.")
        if parsed.scheme != "https" and parsed.hostname not in {"localhost", "127.0.0.1", "::1"}:
            raise LLMError("The hosted Llama endpoint must use HTTPS.")
        if self.base_url.endswith("/chat/completions"):
            return self.base_url
        return self.base_url + "/chat/completions"

    def chat(self, messages, *, temperature=0.2, max_tokens=900):
        endpoint = self._endpoint()
        if not isinstance(messages, list) or not messages:
            raise LLMError("At least one chat message is required.")
        if not all(
            isinstance(item, dict)
            and item.get("role") in {"system", "user", "assistant"}
            and isinstance(item.get("content"), str)
            for item in messages
        ):
            raise LLMError("Chat messages must contain valid roles and text content.")
        if not 0 <= float(temperature) <= 2:
            raise LLMError("temperature must be between 0 and 2.")
        if not 1 <= int(max_tokens) <= 8192:
            raise LLMError("max_tokens must be between 1 and 8192.")
        timeout = min(max(self.timeout, 1.0), 120.0)

        try:
            response = requests.post(
                endpoint,
                headers={
                    "Authorization": "Bearer " + self.api_key,
                    "Content-Type": "application/json",
                },
                json={
                    "model": self.model,
                    "messages": messages,
                    "temperature": float(temperature),
                    "max_tokens": int(max_tokens),
                },
                timeout=timeout,
            )
            response.raise_for_status()
            payload = response.json()
        except requests.Timeout as exc:
            raise LLMError("Llama provider timed out. Retry the request.") from exc
        except requests.HTTPError as exc:
            status = exc.response.status_code if exc.response is not None else "unknown"
            raise LLMError(f"Llama provider rejected the request (HTTP {status}).") from exc
        except requests.RequestException as exc:
            raise LLMError("Could not connect to the Llama provider.") from exc
        except ValueError as exc:
            raise LLMError("Llama provider returned invalid JSON.") from exc

        try:
            content = payload["choices"][0]["message"]["content"]
        except (TypeError, KeyError, IndexError):
            raise LLMError("Llama provider response did not contain a chat completion.")
        if not isinstance(content, str) or not content.strip():
            raise LLMError("Llama provider returned an empty response.")
        return content.strip()
