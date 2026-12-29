from dotenv import load_dotenv
from langfuse import Langfuse

load_dotenv()
_langfuse = Langfuse()


def get_prompt(name: str, **variables: str) -> str | None:
    """Fetch a managed prompt from Langfuse. Returns None (not an exception)
    if the prompt doesn't exist there yet or Langfuse is unreachable, so call
    sites can do `get_prompt(name="x") or LOCAL_FALLBACK`. Any extra keyword
    arguments fill in that prompt's {{variables}}."""
    try:
        prompt = _langfuse.get_prompt(name, type="text")
        return prompt.compile(**variables)
    except Exception:
        return None
