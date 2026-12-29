from langchain.agents import create_agent

from agent.llm_option import make_llm
from prompts.langfuse_client import get_prompt
from prompts.reminders_prompt import REMINDERS_PROMPT
from tools.reminders import add_reminder, list_reminders, complete_reminder


def make_reminders_agent():
    llm = make_llm()
    return create_agent(model=llm,tools=[add_reminder, list_reminders, complete_reminder],system_prompt=get_prompt(name="reminders_prompt") or REMINDERS_PROMPT)
