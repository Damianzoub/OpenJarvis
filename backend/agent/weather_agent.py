from langchain.agents import create_agent

from agent.llm_option import make_llm
from prompts.langfuse_client import get_prompt
from prompts.weather_prompt import WEATHER_PROMPT
from tools.weather import get_weather


def make_weather_agent():
    llm = make_llm()
    return create_agent(model=llm,tools=[get_weather],system_prompt=get_prompt(name="weather_prompt") or WEATHER_PROMPT)
