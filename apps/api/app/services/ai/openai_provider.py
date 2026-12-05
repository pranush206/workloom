import json
from collections.abc import AsyncIterator

import httpx

from app.services.ai.base import ChatChunk, ChatProvider, EmbeddingProvider, ProviderError


class OpenAIEmbeddingProvider(EmbeddingProvider):
    name = "openai"

    def __init__(self, api_key: str, base_url: str, model: str, dimensions: int) -> None:
        self.api_key = api_key
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.dimensions = dimensions

    async def embed(self, texts: list[str]) -> list[list[float]]:
        async with httpx.AsyncClient(timeout=60.0) as client:
            try:
                response = await client.post(
                    f"{self.base_url}/embeddings",
                    headers={"Authorization": f"Bearer {self.api_key}"},
                    json={"model": self.model, "input": texts, "dimensions": self.dimensions},
                )
                response.raise_for_status()
            except httpx.HTTPError as exc:
                raise ProviderError(f"OpenAI embedding request failed: {exc}") from exc
            data = response.json()
            return [item["embedding"] for item in sorted(data["data"], key=lambda d: d["index"])]


class OpenAIChatProvider(ChatProvider):
    name = "openai"

    def __init__(self, api_key: str, base_url: str, model: str) -> None:
        self.api_key = api_key
        self.base_url = base_url.rstrip("/")
        self.model = model

    async def stream_chat(self, system_prompt: str, user_prompt: str) -> AsyncIterator[ChatChunk]:
        payload = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "stream": True,
            "stream_options": {"include_usage": True},
        }
        try:
            async with httpx.AsyncClient(timeout=120.0) as client:
                async with client.stream(
                    "POST",
                    f"{self.base_url}/chat/completions",
                    headers={"Authorization": f"Bearer {self.api_key}"},
                    json=payload,
                ) as response:
                    response.raise_for_status()
                    async for line in response.aiter_lines():
                        if not line.startswith("data: "):
                            continue
                        raw = line[len("data: ") :]
                        if raw.strip() == "[DONE]":
                            yield ChatChunk(delta="", done=True)
                            return
                        event = json.loads(raw)
                        usage = event.get("usage")
                        choices = event.get("choices") or [{}]
                        delta = choices[0].get("delta", {}).get("content", "") if choices else ""
                        yield ChatChunk(
                            delta=delta or "",
                            done=False,
                            prompt_tokens=usage.get("prompt_tokens") if usage else None,
                            completion_tokens=usage.get("completion_tokens") if usage else None,
                        )
        except httpx.HTTPError as exc:
            raise ProviderError(f"OpenAI chat request failed: {exc}") from exc
