from abc import ABC, abstractmethod
from collections.abc import AsyncIterator
from dataclasses import dataclass


class ProviderError(Exception):
    """Raised when a configured provider fails or an unconfigured one is called."""


@dataclass
class ChatChunk:
    delta: str
    done: bool
    prompt_tokens: int | None = None
    completion_tokens: int | None = None


class EmbeddingProvider(ABC):
    name: str
    dimensions: int

    @abstractmethod
    async def embed(self, texts: list[str]) -> list[list[float]]: ...


class ChatProvider(ABC):
    name: str
    model: str

    @abstractmethod
    def stream_chat(self, system_prompt: str, user_prompt: str) -> AsyncIterator[ChatChunk]: ...
