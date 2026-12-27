"""Zero-dependency HTTP API client for Gemini, OpenAI, Anthropic, and OpenAI-compatible endpoints."""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Any, Dict, Tuple


PROVIDER_DEFAULTS: Dict[str, Dict[str, str]] = {
    "gemini": {
        "label": "Google Gemini API",
        "default_model": "gemini-3.8-flash",
        "base_url": "https://generativelanguage.googleapis.com/v1beta",
    },
    "openai": {
        "label": "OpenAI API",
        "default_model": "gpt-6-luna",
        "base_url": "https://api.openai.com/v1/chat/completions",
    },
    "anthropic": {
        "label": "Anthropic Claude API",
        "default_model": "claude-sonnet-5-6",
        "base_url": "https://api.anthropic.com/v1/messages",
    },
    "openai_compatible": {
        "label": "OpenAI-Compatible (Ollama / LM Studio / Custom)",
        "default_model": "qwen2.5-coder:7b",
        "base_url": "http://localhost:11434/v1/chat/completions",
    },
}

# Defaults of earlier versions. The services have switched these models off, so a saved one is replaced.
RETIRED_MODELS = ("gemini-2.5-flash", "gpt-4o-mini", "claude-3-5-sonnet-latest")


def usable_model(provider: str, model: str) -> str:
    """The saved model, or today's default when the service no longer has it."""
    default = PROVIDER_DEFAULTS.get(provider, {}).get("default_model", "")
    return default if not model or (model in RETIRED_MODELS and provider != "openai_compatible") else model


@dataclass
class APIConfig:
    provider: str  # gemini | openai | anthropic | openai_compatible
    api_key: str
    model: str
    base_url: str = ""
    timeout_sec: int = 300


def build_http_request(
    config: APIConfig,
    system_prompt: str,
    user_prompt: str,
) -> Tuple[str, Dict[str, str], Dict[str, Any]]:
    """Build (url, headers, json_body) for the selected provider."""
    provider = config.provider.lower().strip()
    defaults = PROVIDER_DEFAULTS.get(provider)
    if not defaults:
        raise ValueError(f"Unsupported API provider: {config.provider!r}")

    model = config.model.strip() or defaults["default_model"]
    base_url = config.base_url.strip() or defaults["base_url"]
    api_key = config.api_key.strip()

    if provider != "openai_compatible" and not api_key:
        raise ValueError(f"An API key is required for {defaults['label']}.")

    if provider == "gemini":
        url = f"{base_url.rstrip('/')}/models/{model}:generateContent"
        headers = {"Content-Type": "application/json", "x-goog-api-key": api_key}
        body = {
            "systemInstruction": {"parts": [{"text": system_prompt}]},
            "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
        }
        return url, headers, body

    if provider == "anthropic":
        url = base_url
        headers = {
            "Content-Type": "application/json",
            "x-api-key": api_key,
            "anthropic-version": "2023-06-01",
        }
        body = {
            "model": model,
            "max_tokens": 16000,  # what the model thinks counts as well
            "system": system_prompt,
            "messages": [{"role": "user", "content": user_prompt}],
        }
        return url, headers, body

    # OpenAI or OpenAI-Compatible (Ollama / LM Studio / OpenRouter)
    url = base_url
    headers = {"Content-Type": "application/json"}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"
    body = {
        "model": model,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
    }
    if provider == "openai_compatible":
        body["temperature"] = 0.1  # steadier answers from small local models; the new cloud models refuse it
    return url, headers, body


def extract_text_from_api_response(provider: str, payload: Dict[str, Any]) -> str:
    """Extract the assistant message text from a provider's JSON response."""
    provider = provider.lower().strip()
    if provider == "gemini":
        candidates = payload.get("candidates") or []
        if not candidates:
            raise ValueError(f"Gemini returned no candidates: {payload}")
        parts = candidates[0].get("content", {}).get("parts", [])
        text = "\n".join(str(p.get("text", "")) for p in parts if p.get("text") and not p.get("thought"))
        if not text.strip():
            raise ValueError("Gemini returned an empty response.")
        return text

    if provider == "anthropic":
        blocks = payload.get("content") or []
        text = "\n".join(str(b.get("text", "")) for b in blocks if b.get("type") == "text")
        if not text.strip():
            raise ValueError("Anthropic returned an empty response.")
        return text

    # OpenAI / OpenAI-compatible
    choices = payload.get("choices") or []
    if not choices:
        raise ValueError(f"API returned no choices: {payload}")
    content = choices[0].get("message", {}).get("content", "")
    if not str(content).strip():
        raise ValueError("API returned empty content.")
    return str(content)


def call_llm_api(
    config: APIConfig,
    system_prompt: str,
    user_prompt: str,
) -> str:
    """Execute a synchronous HTTP request to the configured LLM provider."""
    url, headers, body = build_http_request(config, system_prompt, user_prompt)
    data = json.dumps(body).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers=headers, method="POST")

    try:
        with urllib.request.urlopen(req, timeout=config.timeout_sec) as resp:
            raw = resp.read().decode("utf-8")
    except urllib.error.HTTPError as exc:
        detail = ""
        try:
            detail = exc.read().decode("utf-8", errors="replace")[:500]
        except Exception:
            pass
        raise RuntimeError(f"API HTTP {exc.code} error: {detail or exc.reason}") from exc
    except urllib.error.URLError as exc:
        raise RuntimeError(f"Network error contacting API: {exc.reason}") from exc

    try:
        payload = json.loads(raw)
    except Exception as exc:
        raise RuntimeError(f"Invalid JSON returned by API: {raw[:300]}") from exc

    return extract_text_from_api_response(config.provider, payload)
