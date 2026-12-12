"""Configure the selected chat model through LiteLLM."""

from typing import Any

from langchain_litellm import ChatLiteLLM

from equipment_assistant.config import get_settings


def create_model():
    """Build a LiteLLM chat model using the selected provider settings.

    Reads the provider, model name, and credentials from application settings.
    Groq and Gemini model names receive their LiteLLM provider prefixes when
    missing; Ollama uses its configured API base URL.

    Returns:
        A ChatLiteLLM instance configured for the selected provider.

    Raises:
        RuntimeError: If the provider is unsupported or its API key is missing.
    """
    settings = get_settings()
    provider = settings.model_provider.lower()
    model_name = settings.model_name
    if provider == "groq" and not model_name.startswith("groq/"):
        model_name = f"groq/{model_name}"
    elif provider == "gemini" and not model_name.startswith("gemini/"):
        model_name = f"gemini/{model_name}"
    options: dict[str, Any] = {
        "model": model_name,
        "custom_llm_provider": provider,
    }
    if provider != "gemini":
        options["temperature"] = 0
    if provider == "anthropic":
        if not settings.anthropic_api_key:
            raise RuntimeError("ANTHROPIC_API_KEY is required when MODEL_PROVIDER=anthropic.")
        options["api_key"] = settings.anthropic_api_key
    elif provider == "openai":
        if not settings.openai_api_key:
            raise RuntimeError("OPENAI_API_KEY is required when MODEL_PROVIDER=openai.")
        options["api_key"] = settings.openai_api_key
    elif provider == "groq":
        if not settings.groq_api_key:
            raise RuntimeError("GROQ_API_KEY is required when MODEL_PROVIDER=groq.")
        options["api_key"] = settings.groq_api_key
    elif provider == "gemini":
        if not settings.gemini_api_key:
            raise RuntimeError("GEMINI_API_KEY is required when MODEL_PROVIDER=gemini.")
        options["api_key"] = settings.gemini_api_key
    elif provider == "ollama":
        options["api_base"] = settings.ollama_base_url
    else:
        raise RuntimeError("MODEL_PROVIDER must be anthropic, openai, groq, gemini, or ollama.")
    return ChatLiteLLM(**options)
