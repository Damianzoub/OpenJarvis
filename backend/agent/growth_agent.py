from langchain.agents import create_agent

from agent.llm_option import make_llm
from prompts.langfuse_client import get_prompt
from prompts.growth_prompt import GROWTH_PROMPT
from tools.growth import log_goal, log_progress, list_goals


def make_growth_agent():
    llm = make_llm()
    return create_agent(model=llm,tools=[log_goal, log_progress, list_goals],system_prompt=get_prompt(name="growth_prompt") or GROWTH_PROMPT)
