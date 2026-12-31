import sys
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from agent import llm_option
from routes import settings


@pytest.fixture
def keychain(monkeypatch, tmp_path):
    store = {}
    monkeypatch.setattr(llm_option.keyring, "get_password", lambda _, name: store.get(name))
    monkeypatch.setattr(llm_option.keyring, "set_password", lambda _, name, key: store.update({name: key}))
    monkeypatch.setattr(llm_option, "CHOICE_FILE", tmp_path / "llm.json")
    return store


@pytest.fixture
def client(keychain, monkeypatch):
    async def rebuilt():
        return "new graph"

    monkeypatch.setitem(sys.modules, "main", SimpleNamespace(graph="old graph"))
    monkeypatch.setitem(sys.modules, "graph.workflow_creation", SimpleNamespace(agent_workflow=rebuilt))
    app = FastAPI()
    app.include_router(settings.settings_router)
    return TestClient(app)


def passing_test(monkeypatch):
    async def ok(llm):
        return None

    monkeypatch.setattr(settings, "_test_tool_call", ok)


def test_custom_server_never_gets_the_openai_key(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "sk-real")
    llm = llm_option.make_llm_choice("custom", "some-model", base_url="http://localhost:1234/v1")
    assert llm.openai_api_key.get_secret_value() == "not-needed"


def test_cloud_provider_without_a_key_is_refused(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "sk-real")
    with pytest.raises(ValueError, match="API key"):
        llm_option.make_llm_choice("kimi", "some-model")


def test_custom_keys_are_kept_per_server(keychain):
    llm_option.save_key("custom", "secret", "https://a.example/v1")
    assert llm_option.saved_key("custom", "https://a.example/v1") == "secret"
    assert llm_option.saved_key("custom", "https://b.example/v1") is None


def test_make_llm_uses_the_saved_choice_then_the_default(keychain, monkeypatch):
    monkeypatch.delenv("ENV", raising=False)
    assert llm_option.make_llm("mistral:latest").model == "mistral:latest"
    llm_option.save_choice({"provider": "ollama", "model": "qwen2.5:7b", "base_url": None})
    assert llm_option.make_llm("mistral:latest").model == "qwen2.5:7b"


def test_browser_requests_are_refused(client):
    evil = {"Origin": "https://evil.example"}
    assert client.get("/settings/llm", headers=evil).status_code == 403
    assert client.post("/settings/llm", headers=evil, json={"provider": "ollama", "model": "x"}).status_code == 403


def test_saving_stores_the_choice_and_reloads_the_agents(client, keychain, monkeypatch):
    passing_test(monkeypatch)
    r = client.post("/settings/llm", json={"provider": "openai", "model": "gpt-6-luna", "api_key": "sk-abc"})
    assert r.status_code == 200
    assert "sk-abc" not in r.text
    assert keychain == {"openai": "sk-abc"}
    assert "sk-abc" not in llm_option.CHOICE_FILE.read_text()
    assert sys.modules["main"].graph == "new graph"


def test_a_failed_test_changes_nothing_and_hides_the_key(client, keychain, monkeypatch):
    async def fail(llm):
        raise RuntimeError("bad key sk-abc")

    monkeypatch.setattr(settings, "_test_tool_call", fail)
    r = client.post("/settings/llm", json={"provider": "openai", "model": "gpt-6-luna", "api_key": "sk-abc"})
    assert r.status_code == 400
    assert "sk-abc" not in r.text
    assert keychain == {} and llm_option.load_choice() is None
    assert sys.modules["main"].graph == "old graph"
