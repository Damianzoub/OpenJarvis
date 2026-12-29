from langchain.agents import create_agent

from agent.llm_option import make_llm
from prompts.langfuse_client import get_prompt
from prompts.email_prompt import EMAIL_PROMPT
from tools.email import read_emails, create_draft


def make_gmail_agent():
    llm = make_llm()
    return create_agent(model=llm,tools=[read_emails, create_draft],system_prompt=get_prompt(name="email_prompt") or EMAIL_PROMPT)
