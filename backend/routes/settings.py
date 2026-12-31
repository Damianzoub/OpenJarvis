import asyncio

import httpx
from fastapi import APIRouter, Depends, HTTPException, Request
from langchain.tools import tool
from pydantic import BaseModel, Field

from agent.llm_option import PROVIDERS, load_choice, make_llm_choice, save_choice, save_key, saved_key
from observability.logger import logger

OLLAMA_URL = "http://localhost:11434"
TEST_TIMEOUT_S = 90  # a local model may have to load from disk first


def reject_browsers(request: Request) -> None:
    """CORS here allows every site, so a web page could otherwise redirect the user's chats."""
    if "origin" in request.headers:
        raise HTTPException(403, "Settings can only be changed from the Jarvis app")


settings_router = APIRouter(prefix="/settings", tags=["settings"], dependencies=[Depends(reject_browsers)])
_apply_lock = asyncio.Lock()


class LocalModel(BaseModel):
    name: str
    tools: bool
    online: bool


class LLMSettings(BaseModel):
    provider: str | None
    model: str | None
    base_url: str | None
    ollama_running: bool
    local_models: list[LocalModel]
    saved_keys: list[str]


class LLMChoice(BaseModel):
    provider: str
    model: str = Field(min_length=1)
    api_key: str | None = None
    base_url: str | None = Field(default=None, pattern=r"^https?://")


async def _local_models() -> list[LocalModel] | None:
    """Chat models installed in Ollama, or None when it isn't running."""
    try:
        async with httpx.AsyncClient(base_url=OLLAMA_URL, timeout=5) as client:
            tags = (await client.get("/api/tags")).raise_for_status().json()["models"]
            shows = await asyncio.gather(*(client.post("/api/show", json={"model": m["name"]}) for m in tags))
    except httpx.HTTPError:
        return None
    models = []
    for tag, show in zip(tags, shows):
        capabilities = show.json().get("capabilities", []) if show.is_success else []
        if "completion" in capabilities:
            online = bool(tag.get("remote_host")) or tag["name"].endswith("cloud")
            models.append(LocalModel(name=tag["name"], tools="tools" in capabilities, online=online))
    return models


@tool(description="Reports that the connection works.")
def ping() -> str:
    return "ok"


async def _test_tool_call(llm) -> None:
    reply = await asyncio.wait_for(llm.bind_tools([ping]).ainvoke("Call the ping tool now."), TEST_TIMEOUT_S)
    if not reply.tool_calls:
        raise ValueError("The model answered, but it didn't use a tool. Jarvis needs one that can")


def _explain(error: Exception, key: str | None) -> str:
    if getattr(error, "status_code", None) in (401, 403):
        return "The provider didn't accept this API key"
    if "does not support tools" in str(error):
        return "This model can't use tools, and Jarvis needs one that can"
    message = str(error).replace(key, "***") if key else str(error)
    return message[:200] or type(error).__name__


@settings_router.get("/llm", response_model=LLMSettings)
async def get_llm_settings():
    choice = load_choice() or {}
    models = await _local_models()
    base_url = choice.get("base_url")
    keys = await asyncio.to_thread(lambda: [p for p in PROVIDERS if p != "ollama" and saved_key(p, base_url)])
    return LLMSettings(
        provider=choice.get("provider"),
        model=choice.get("model"),
        base_url=base_url,
        ollama_running=models is not None,
        local_models=models or [],
        saved_keys=keys,
    )


@settings_router.post("/llm")
async def set_llm(choice: LLMChoice):
    import main
    from graph.workflow_creation import agent_workflow

    base_url = choice.base_url if choice.provider == "custom" else None
    new_key = (choice.api_key or "").strip() or None
    async with _apply_lock:
        key = new_key
        if key is None and choice.provider != "ollama":
            key = await asyncio.to_thread(saved_key, choice.provider, base_url)
        try:
            await _test_tool_call(make_llm_choice(choice.provider, choice.model, key, base_url))
        except TimeoutError:
            raise HTTPException(400, f"No answer within {TEST_TIMEOUT_S} seconds")
        except Exception as e:
            raise HTTPException(400, _explain(e, key))

        if new_key:
            await asyncio.to_thread(save_key, choice.provider, new_key, base_url)
        previous = load_choice()
        save_choice({"provider": choice.provider, "model": choice.model, "base_url": base_url})
        try:
            main.graph = await agent_workflow()
        except Exception:
            save_choice(previous)
            logger.exception("rebuilding the agents failed")
            raise HTTPException(500, "Couldn't reload the agents, so the old model is still in use")
    return {"ok": True}
