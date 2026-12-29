from langchain.agents import create_agent

from agent.llm_option import make_llm
from prompts.langfuse_client import get_prompt
from prompts.news_prompt import NEWS_PROMPT
from tools.news import get_news


def make_news_agent():
    llm = make_llm()
    return create_agent(model=llm,tools=[get_news],system_prompt=get_prompt(name="news_prompt") or NEWS_PROMPT)
