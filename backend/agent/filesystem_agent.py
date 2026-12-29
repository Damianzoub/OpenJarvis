from langchain.agents import create_agent

from agent.llm_option import make_llm
from tools.search_files import search_files, read_file
from tools.open_app import open_app


FILESYSTEM_PROMPT = (
    "You are a file system assistant. "
    "You MUST use your tools to answer — never write code or explain how to do it. "
    "To find files: call search_files. To read or check a specific file: call read_file. "
    "To open an app: call open_app. "
    "To open the camera: call open_app with app_name 'Photo Booth'."
)

def make_filesystem_agent():
    llm = make_llm()
    return create_agent(model=llm,tools=[search_files, read_file, open_app],system_prompt=FILESYSTEM_PROMPT)
