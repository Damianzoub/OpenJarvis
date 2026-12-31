"""Voice bot checks that need no microphone, API keys or network, and never run a real tool."""
import asyncio
import inspect
import sys
from pathlib import Path

import pytest
from langchain_core.tools import BaseTool
from pipecat.flows.types import FlowsDirectFunctionWrapper

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from voice import agents
from voice.tools import AGENT_TOOLS

VOICE_TOOLS = [tool for tools in AGENT_TOOLS.values() for tool in tools]
SAMPLES = {str: "sample", int: 1, float: 1.0, bool: True}


@pytest.fixture(autouse=True)
def local_prompts(monkeypatch):
    monkeypatch.setattr(agents, "get_prompt", lambda **_: None)


@pytest.mark.parametrize("name", agents.PROMPTS)
def test_every_agent_has_a_prompt_and_its_tools(name):
    node = agents.agent_node(name)
    assert node["role_message"].strip()
    assert node["functions"] == AGENT_TOOLS.get(name, [])


def test_tools_belong_to_agents_that_exist():
    assert set(AGENT_TOOLS) <= set(agents.PROMPTS)


def test_switch_agent_moves_the_call_to_the_right_agent():
    result, node = asyncio.run(agents.switch_agent(None, "Weather"))
    assert result == {"switched": True}
    assert node["name"] == "Weather"


def test_switch_agent_stays_put_for_an_unknown_agent():
    result, node = asyncio.run(agents.switch_agent(None, "Plumber"))
    assert result["switched"] is False
    assert node is None


def test_the_model_is_told_about_every_agent():
    missing = [name for name in agents.PROMPTS if name not in agents.switch_agent.__doc__]
    assert missing == []


@pytest.mark.parametrize("tool", VOICE_TOOLS + [agents.switch_agent], ids=lambda t: t.__name__)
def test_the_model_gets_a_full_description(tool):
    schema = FlowsDirectFunctionWrapper(tool)
    assert schema.description
    assert all(p.get("description") for p in schema.properties.values())


@pytest.mark.parametrize("tool", VOICE_TOOLS, ids=lambda t: t.__name__)
def test_voice_tool_sends_what_the_real_tool_accepts(tool, monkeypatch):
    calls = []

    async def fake_ainvoke(self, args, *_, **__):
        assert set(args) <= set(self.args), f"{self.name} has no such argument"
        self.args_schema.model_validate(args)
        calls.append(self.name)
        return "done"

    monkeypatch.setattr(BaseTool, "ainvoke", fake_ainvoke)
    monkeypatch.setattr("langchain_core.tools.structured.StructuredTool.ainvoke", fake_ainvoke)
    required = {
        name: SAMPLES[p.annotation]
        for name, p in inspect.signature(tool).parameters.items()
        if name != "flow_manager" and p.default is inspect.Parameter.empty
    }
    result, next_node = asyncio.run(tool(None, **required))
    assert (result, next_node) == ("done", None)
    assert calls == [tool.__name__]
