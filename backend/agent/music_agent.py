from langchain.agents import create_agent

from agent.llm_option import make_llm
from prompts.langfuse_client import get_prompt
from prompts.music_prompt import MUSIC_PROMPT
from tools.music import play_music, pause_music, previous_track, next_track, set_volume, current_track_info


def make_music_agent():
    llm = make_llm()
    return create_agent(model=llm,tools=[play_music, pause_music, previous_track, next_track, set_volume, current_track_info],system_prompt=get_prompt(name="music_prompt") or MUSIC_PROMPT)
