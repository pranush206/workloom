import json
from collections.abc import AsyncIterator

import httpx
from tenacity import retry, retry_if_exception_type, stop_after_attempt, wait_exponential

from app.services.ai.base import ChatChunk, ChatProvider, EmbeddingProvider, ProviderError

# Container-to-container DNS/connection hiccups are transient — retry the (idempotent) embedding
# call a few times before surfacing a "provider unavailable" error to the user.
_retry_transient = retry(
    retry=retry_if_exception_type(httpx.TransportError),
    stop=stop_after_attempt(4),
    wait=wait_exponential(multiplier=0.5, min=0.5, max=4),
    reraise=True,
)


class OllamaEmbeddingProvider(EmbeddingProvider):
    name = "ollama"

    def __init__(self, base_url: str, model: str, dimensions: int) -> None:
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.dimensions = dimensions

    @_retry_transient
    async def _embed_one(self, client: httpx.AsyncClient, text: str) -> list[float]:
        response = await client.post(f"{self.base_url}/api/embeddings", json={"model": self.model, "prompt": text})
        response.raise_for_status()
        data = response.json()
        embedding = data.get("embedding")
        if not embedding:
            raise ProviderError(f"Ollama returned no embedding for model '{self.model}'.")
        return embedding

    async def embed(self, texts: list[str]) -> list[list[float]]:
        async with httpx.AsyncClient(timeout=60.0) as client:
            results = []
            for text in texts:
                try:
                    results.append(await self._embed_one(client, text))
                except httpx.HTTPError as exc:
                    raise ProviderError(
                        f"Ollama embedding request failed ({exc}). Is Ollama running at {self.base_url} "
                        f"with the '{self.model}' model pulled?"
                    ) from exc
            return results


class OllamaChatProvider(ChatProvider):
    name = "ollama"

    def __init__(self, base_url: str, model: str) -> None:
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
        }
        try:
            async with httpx.AsyncClient(timeout=120.0) as client:
                async with client.stream("POST", f"{self.base_url}/api/chat", json=payload) as response:
                    response.raise_for_status()
                    async for line in response.aiter_lines():
                        if not line.strip():
                            continue
                        event = json.loads(line)
                        if event.get("error"):
                            raise ProviderError(f"Ollama error: {event['error']}")
                        message = event.get("message", {})
                        done = bool(event.get("done"))
                        yield ChatChunk(
                            delta=message.get("content", ""),
                            done=done,
                            prompt_tokens=event.get("prompt_eval_count") if done else None,
                            completion_tokens=event.get("eval_count") if done else None,
                        )
        except httpx.HTTPError as exc:
            raise ProviderError(
                f"Ollama chat request failed ({exc}). Is Ollama running at {self.base_url} "
                f"with the '{self.model}' model pulled?"
            ) from exc
