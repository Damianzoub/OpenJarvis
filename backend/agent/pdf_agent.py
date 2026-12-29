from langchain.agents import create_agent

from agent.llm_option import make_llm
from prompts.langfuse_client import get_prompt
from prompts.pdf_prompt import PDF_PROMPT


def make_pdf_agent():
    llm = make_llm("mistral:latest")
    return create_agent(model=llm,tools=[],system_prompt=get_prompt(name="pdf_prompt") or PDF_PROMPT)
