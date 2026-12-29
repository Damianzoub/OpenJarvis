from langchain.agents import create_agent

from agent.llm_option import make_llm
from prompts.langfuse_client import get_prompt
from prompts.excel_prompt import EXCEL_PROMPT


def make_excel_agent():
    llm = make_llm("mistral:latest")
    return create_agent(model=llm,tools=[],system_prompt=get_prompt(name="excel_prompt") or EXCEL_PROMPT)
