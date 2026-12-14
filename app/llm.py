"""One place to pick the chat model. Everything else just calls get_chat_model()."""

from langchain_core.language_models.chat_models import BaseChatModel

from app.config import get_settings


def get_chat_model(temperature: float = 0.0) -> BaseChatModel | None:
    s = get_settings()
    match s.llm_provider:
        case "openai":
            from langchain_openai import ChatOpenAI

            return ChatOpenAI(model=s.llm_model, temperature=temperature)
        case "anthropic":
            from langchain_anthropic import ChatAnthropic

            return ChatAnthropic(model=s.llm_model, temperature=temperature)
        case "google":
            from langchain_google_genai import ChatGoogleGenerativeAI

            return ChatGoogleGenerativeAI(model=s.llm_model, temperature=temperature)
        case "ollama":
            from langchain_ollama import ChatOllama

            return ChatOllama(model=s.llm_model, base_url=s.ollama_base_url, temperature=temperature)
        case "fake":
            return None  # callers fall back to deterministic code paths
        case other:
            raise ValueError(f"unknown LLM_PROVIDER={other!r}")
