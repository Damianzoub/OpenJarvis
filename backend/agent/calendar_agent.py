from langchain.agents import create_agent

from agent.llm_option import make_llm
from prompts.langfuse_client import get_prompt
from prompts.calendar_prompt import get_calendar_prompt
from tools.calendar import list_events, create_event

from datetime import datetime, timezone, timedelta

def make_agenda_agent():
    athens = timezone(timedelta(hours=3))
    now = datetime.now(athens)
    today_str = now.strftime("%Y-%m-%d")
    tomorrow_str = (now + timedelta(days=1)).strftime("%Y-%m-%d")

    llm = make_llm()
    return create_agent(model=llm,tools=[list_events, create_event],system_prompt=get_prompt(name="calendar_prompt",today_str=today_str,tomorrow_str=tomorrow_str) or get_calendar_prompt())
