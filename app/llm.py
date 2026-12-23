from __future__ import annotations

import json
import os
import re
from typing import Any

import httpx

from app.config import settings

OLLAMA_HOST = settings.ollama_host
PREFERRED_LOCAL_MODELS = [
    "llama3.2:1b",
    "qwen2.5:1.5b",
    "gemma2:2b",
    "tinyllama:latest",
    "smollm2:1.7b",
    "qwen2.5:0.5b",
    "llama3.2:3b",
    "deepseek-r1:1.5b",
    "stablelm2:1.6b",
    "granite3.2:2b",
]


class LocalLLM:
    def __init__(self, host: str = OLLAMA_HOST, timeout: float = 90.0):
        self.host = host
        self.timeout = timeout

    def available(self) -> bool:
        try:
            response = httpx.get(f"{self.host}/api/tags", timeout=2.5)
            return response.status_code == 200
        except httpx.HTTPError:
            return False

    def list_models(self) -> list[str]:
        try:
            response = httpx.get(f"{self.host}/api/tags", timeout=5.0)
            response.raise_for_status()
        except httpx.HTTPError:
            return []
        names = []
        for item in response.json().get("models", []):
            name = item.get("name") or item.get("model")
            if name:
                names.append(name)
        return names

    def resolve_model(self, preferred: str | None = None) -> str | None:
        installed = self.list_models()
        if not installed:
            return None
        if not preferred:
            return None
        preferred_stem, _, preferred_tag = preferred.partition(":")
        for name in installed:
            if name == preferred:
                return name
        for name in installed:
            stem, _, tag = name.partition(":")
            if stem != preferred_stem:
                continue
            if not preferred_tag or tag == preferred_tag or name.startswith(preferred):
                return name
        return None

    def pull(self, model: str) -> bool:
        try:
            with httpx.stream(
                "POST",
                f"{self.host}/api/pull",
                json={"name": model, "stream": True},
                timeout=None,
            ) as response:
                response.raise_for_status()
                for _line in response.iter_lines():
                    pass
            return True
        except httpx.HTTPError:
            return False

    def chat(
        self,
        model: str,
        system: str,
        user: str,
        temperature: float = 0.8,
        format_json: bool = True,
    ) -> str:
        payload = {
            "model": model,
            "stream": False,
            "options": {"temperature": temperature, "num_predict": 420},
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
        }
        if format_json:
            payload["format"] = "json"
        response = httpx.post(f"{self.host}/api/chat", json=payload, timeout=self.timeout)
        response.raise_for_status()
        data = response.json()
        message = data.get("message") or {}
        return (message.get("content") or data.get("response") or "").strip()

    def chat_openai(
        self,
        base_url: str,
        model: str,
        system: str,
        user: str,
        api_key: str = "",
        temperature: float = 0.8,
    ) -> str:
        headers = {"Content-Type": "application/json"}
        if api_key:
            headers["Authorization"] = f"Bearer {api_key}"
        payload = {
            "model": model,
            "temperature": temperature,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
        }
        response = httpx.post(
            f"{base_url.rstrip('/')}/chat/completions",
            json=payload,
            headers=headers,
            timeout=self.timeout,
        )
        response.raise_for_status()
        data = response.json()
        choices = data.get("choices") or []
        if not choices:
            return ""
        message = choices[0].get("message") or {}
        return (message.get("content") or "").strip()


def extract_json(text: str) -> dict[str, Any] | None:
    if not text:
        return None
    text = re.sub(r"^```(?:json)?\s*", "", text.strip(), flags=re.IGNORECASE)
    text = re.sub(r"\s*```$", "", text).strip()
    try:
        parsed = json.loads(text)
        if isinstance(parsed, dict):
            return parsed
    except json.JSONDecodeError:
        pass
    match = re.search(r"\{.*\}", text, flags=re.DOTALL)
    if not match:
        return None
    try:
        parsed = json.loads(match.group(0))
    except json.JSONDecodeError:
        return None
    return parsed if isinstance(parsed, dict) else None
