import json
import os
from pathlib import Path

import keyring
from dotenv import load_dotenv
from langchain.chat_models import init_chat_model

load_dotenv()

KEYCHAIN_SERVICE = "OpenJarvis"
CHOICE_FILE = Path.home() / "Library/Application Support/OpenJarvis/llm.json"

# id -> (LangChain provider, base URL). Those with a URL speak the OpenAI API format.
PROVIDERS: dict[str, tuple[str, str | None]] = {
    "ollama": ("ollama", None),
    "openai": ("openai", None),
    "anthropic": ("anthropic", None),
    "gemini": ("google_genai", None),
    "groq": ("groq", None),
    "mistral": ("mistralai", None),
    "kimi": ("openai", "https://api.moonshot.ai/v1"),
    "qwen": ("openai", "https://dashscope-intl.aliyuncs.com/compatible-mode/v1"),
    "openrouter": ("openai", "https://openrouter.ai/api/v1"),
    "custom": ("openai", None),
}


def make_llm_choice(provider: str, model: str, api_key: str | None = None, base_url: str | None = None):
    if provider not in PROVIDERS:
        raise ValueError(f"Unsupported provider: {provider}")
    langchain_provider, preset_url = PROVIDERS[provider]
    if provider == "ollama":
        return init_chat_model(model, model_provider="ollama", temperature=0.1)

    options = {}
    if provider == "custom":
        if not base_url:
            raise ValueError("A custom provider needs a URL")
        options["base_url"] = base_url
        # Without a key LangChain would fall back to OPENAI_API_KEY and send it to this server.
        options["api_key"] = api_key or "not-needed"
    else:
        if not api_key:
            raise ValueError("This provider needs an API key")
        options["api_key"] = api_key
        if preset_url:
            options["base_url"] = preset_url
    if model == "gpt-6-luna":
        options["reasoning_effort"] = "none"  # it rejects tool calls otherwise
    return init_chat_model(model, model_provider=langchain_provider, **options)


def _key_name(provider: str, base_url: str | None) -> str:
    # A custom key belongs to one server, so changing the URL never sends it elsewhere.
    return f"custom:{base_url}" if provider == "custom" else provider


def saved_key(provider: str, base_url: str | None = None) -> str | None:
    return keyring.get_password(KEYCHAIN_SERVICE, _key_name(provider, base_url))


def save_key(provider: str, api_key: str, base_url: str | None = None) -> None:
    keyring.set_password(KEYCHAIN_SERVICE, _key_name(provider, base_url), api_key)


def load_choice() -> dict | None:
    if not CHOICE_FILE.exists():
        return None
    return json.loads(CHOICE_FILE.read_text())


def save_choice(choice: dict | None) -> None:
    if choice is None:
        CHOICE_FILE.unlink(missing_ok=True)
        return
    CHOICE_FILE.parent.mkdir(parents=True, exist_ok=True)
    CHOICE_FILE.write_text(json.dumps(choice))


def make_llm(local_model: str = "qwen2.5:7b"):
    """The model picked in Settings; until one is picked, the ENV default."""
    choice = load_choice()
    if choice:
        provider, base_url = choice["provider"], choice.get("base_url")
        key = None if provider == "ollama" else saved_key(provider, base_url)
        return make_llm_choice(provider, choice["model"], key, base_url)
    if os.getenv("ENV") == "Prod":
        return make_llm_choice("openai", "gpt-6-luna", os.getenv("OPENAI_API_KEY"))
    return make_llm_choice("ollama", local_model)
