"""OpenRouter fallback (brief B7, ADR-21): one combined verdict call per page; the data_collection policy comes from config/models.yaml.

Limits: 20 req/min and 50 req/day on :free without credit. Break-glass never fires on a fallback
verdict, nothing is cached, kind=chat is never sent (enforced by the caller)."""
from __future__ import annotations

import logging
import time
from datetime import UTC, datetime
from typing import Any

import httpx

from aegis.settings import get_settings

log = logging.getLogger("aegis.openrouter")
URL = "https://openrouter.ai/api/v1/chat/completions"


class FallbackUnavailable(Exception):
    pass


class OpenRouter:
    def __init__(self, model: str, data_collection: str = "deny") -> None:
        self.model = model
        self.data_collection = data_collection
        self._day = ""
        self._count = 0
        self._open_until = 0.0      # 429 pauses calls until this monotonic time (free tier: 20/min)

    def state(self) -> str:
        s = get_settings()
        if not (s.allow_third_party_fallback and s.openrouter_api_key):
            return "disabled"
        today = datetime.now(UTC).date().isoformat()
        if time.monotonic() < self._open_until or (self._day == today and self._count >= s.openrouter_daily_cap):
            return "quota_exhausted"
        return "enabled"

    async def generate_json(self, messages: list[dict], schema: dict, *, timeout_s: float,
                            max_tokens: int = 160) -> dict[str, Any]:
        if self.state() != "enabled":
            raise FallbackUnavailable(self.state())
        today = datetime.now(UTC).date().isoformat()
        if self._day != today:
            self._day, self._count = today, 0
        self._count += 1
        body = {
            "model": self.model, "messages": messages, "temperature": 0, "max_tokens": max_tokens,
            "reasoning": {"enabled": False},  # a thinking model spends max_tokens on reasoning and returns no answer
            "response_format": {"type": "json_schema", "json_schema": {"name": "verdict", "strict": True, "schema": schema}},
            # no require_parameters: free models differ in strict-schema support; the router validates every answer
            "provider": {"data_collection": self.data_collection},
        }
        headers = {"Authorization": f"Bearer {get_settings().openrouter_api_key}", "X-Title": "AEGIS-Browse"}
        try:
            async with httpx.AsyncClient(timeout=timeout_s) as client:
                r = await client.post(URL, json=body, headers=headers)
        except httpx.HTTPError as e:
            raise FallbackUnavailable(type(e).__name__) from e
        if r.status_code == 429:  # usually the per-minute limit: pause, don't lose the fallback for the day
            try:
                wait = min(float(r.headers.get("retry-after", 60)), 3600.0)
            except ValueError:
                wait = 60.0
            self._open_until = time.monotonic() + wait
            raise FallbackUnavailable("rate_limited")
        if r.status_code != 200:
            raise FallbackUnavailable(f"http {r.status_code}")
        try:
            import json
            return json.loads(r.json()["choices"][0]["message"]["content"])
        except Exception as e:  # noqa: BLE001
            raise FallbackUnavailable("bad output") from e
