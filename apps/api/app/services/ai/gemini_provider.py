import json
from collections.abc import AsyncIterator

import httpx

from app.services.ai.base import ChatChunk, ChatProvider, EmbeddingProvider, ProviderError


class GeminiEmbeddingProvider(EmbeddingProvider):
    name = "gemini"

    def __init__(self, api_key: str, base_url: str, model: str, dimensions: int) -> None:
        self.api_key = api_key
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.dimensions = dimensions

    async def embed(self, texts: list[str]) -> list[list[float]]:
        async with httpx.AsyncClient(timeout=60.0) as client:
            results = []
            for text in texts:
                try:
                    response = await client.post(
                        f"{self.base_url}/models/{self.model}:embedContent?key={self.api_key}",
                        json={
                            "model": f"models/{self.model}",
                            "content": {"parts": [{"text": text}]},
                            "outputDimensionality": self.dimensions,
                        },
                    )
                    response.raise_for_status()
                except httpx.HTTPError as exc:
                    raise ProviderError(f"Gemini embedding request failed: {exc}") from exc
                data = response.json()
                results.append(data["embedding"]["values"])
            return results


class GeminiChatProvider(ChatProvider):
    name = "gemini"

    def __init__(self, api_key: str, base_url: str, model: str) -> None:
        self.api_key = api_key
        self.base_url = base_url.rstrip("/")
        self.model = model

    async def stream_chat(self, system_prompt: str, user_prompt: str) -> AsyncIterator[ChatChunk]:
        payload = {
            "systemInstruction": {"parts": [{"text": system_prompt}]},
            "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
        }
        url = f"{self.base_url}/models/{self.model}:streamGenerateContent?alt=sse&key={self.api_key}"
        try:
            async with httpx.AsyncClient(timeout=120.0) as client:
                async with client.stream("POST", url, json=payload) as response:
                    response.raise_for_status()
                    async for line in response.aiter_lines():
                        if not line.startswith("data: "):
                            continue
                        event = json.loads(line[len("data: ") :])
                        candidates = event.get("candidates") or []
                        text = ""
                        if candidates:
                            parts = candidates[0].get("content", {}).get("parts", [])
                            text = "".join(p.get("text", "") for p in parts)
                        usage = event.get("usageMetadata")
                        yield ChatChunk(
                            delta=text,
                            done=False,
                            prompt_tokens=usage.get("promptTokenCount") if usage else None,
                            completion_tokens=usage.get("candidatesTokenCount") if usage else None,
                        )
                    yield ChatChunk(delta="", done=True)
        except httpx.HTTPError as exc:
            raise ProviderError(f"Gemini chat request failed: {exc}") from exc
