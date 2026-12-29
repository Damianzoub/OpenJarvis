from langchain.agents import create_agent

from agent.llm_option import make_llm
from prompts.langfuse_client import get_prompt
from prompts.finance_prompt import FINANCE_PROMPT
from tools.finance import log_expense, get_budget_summary, get_quote, summarize_market_news


def make_finance_agent():
    llm = make_llm()
    return create_agent(model=llm,tools=[log_expense, get_budget_summary, get_quote, summarize_market_news],system_prompt=get_prompt(name="finance_prompt") or FINANCE_PROMPT)
