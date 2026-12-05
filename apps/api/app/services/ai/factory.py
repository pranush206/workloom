from app.config import Settings, get_settings
from app.services.ai.base import ChatProvider, EmbeddingProvider, ProviderError


def get_embedding_provider(settings: Settings | None = None) -> EmbeddingProvider:
    settings = settings or get_settings()
    provider = settings.default_ai_provider

    if provider == "openai":
        if not settings.openai_configured:
            raise ProviderError("OpenAI is not configured. Set OPENAI_API_KEY in your environment.")
        from app.services.ai.openai_provider import OpenAIEmbeddingProvider

        return OpenAIEmbeddingProvider(
            settings.openai_api_key, settings.openai_base_url, settings.openai_embedding_model, settings.embedding_dimensions
        )

    if provider == "gemini":
        if not settings.gemini_configured:
            raise ProviderError("Gemini is not configured. Set GEMINI_API_KEY in your environment.")
        from app.services.ai.gemini_provider import GeminiEmbeddingProvider

        return GeminiEmbeddingProvider(
            settings.gemini_api_key, settings.gemini_base_url, settings.gemini_embedding_model, settings.embedding_dimensions
        )

    from app.services.ai.ollama import OllamaEmbeddingProvider

    return OllamaEmbeddingProvider(settings.ollama_base_url, settings.ollama_embedding_model, settings.embedding_dimensions)


def get_chat_provider(settings: Settings | None = None) -> ChatProvider:
    settings = settings or get_settings()
    provider = settings.default_ai_provider

    if provider == "openai":
        if not settings.openai_configured:
            raise ProviderError("OpenAI is not configured. Set OPENAI_API_KEY in your environment.")
        from app.services.ai.openai_provider import OpenAIChatProvider

        return OpenAIChatProvider(settings.openai_api_key, settings.openai_base_url, settings.openai_chat_model)

    if provider == "gemini":
        if not settings.gemini_configured:
            raise ProviderError("Gemini is not configured. Set GEMINI_API_KEY in your environment.")
        from app.services.ai.gemini_provider import GeminiChatProvider

        return GeminiChatProvider(settings.gemini_api_key, settings.gemini_base_url, settings.gemini_chat_model)

    from app.services.ai.ollama import OllamaChatProvider

    return OllamaChatProvider(settings.ollama_base_url, settings.ollama_chat_model)
