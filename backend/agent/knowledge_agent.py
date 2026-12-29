from langchain.agents import create_agent

from agent.llm_option import make_llm
from prompts.langfuse_client import get_prompt
from prompts.rag_prompt import RAG_PROMPT
from tools.knowledge import search_knowledge, ingest_document


def make_knowledge_agent():
    llm = make_llm("mistral:latest")
    return create_agent(model=llm,tools=[search_knowledge, ingest_document],system_prompt=get_prompt(name="rag_prompt") or RAG_PROMPT)
