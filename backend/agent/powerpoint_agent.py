from langchain.agents import create_agent

from agent.llm_option import make_llm
from prompts.langfuse_client import get_prompt
from prompts.powerpoint_prompt import POWERPOINT_PROMPT


def make_powerpoint_agent():
    llm = make_llm("mistral:latest")
    return create_agent(model=llm,tools=[],system_prompt=get_prompt(name="powerpoint_prompt") or POWERPOINT_PROMPT)
