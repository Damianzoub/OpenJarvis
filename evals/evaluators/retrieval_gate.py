"""
Retrieval gate: exits 1 if too many golden queries fail to retrieve their expected fact.

Needs Qdrant + Ollama running and the index built (python -m rag.offline).
Run from repo root: python evals/evaluators/retrieval_gate.py
"""
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[2] / "backend"
sys.path.insert(0, str(BACKEND))

from dotenv import load_dotenv

load_dotenv(BACKEND / ".env")

from rag.config import configure_llamaIndex
from rag.online import load_index
from rag.reranker import rerank_cross_embed
from rag.retriever import hybrid_retriever

from golden import load_golden

MIN_PASS_RATE = 0.9


def main() -> int:
    cases = load_golden()["cases"]
    configure_llamaIndex()
    index = load_index()
    retriever = hybrid_retriever(index, index.docstore.docs, docstore=index.docstore)
    reranker = rerank_cross_embed()

    passed = 0
    for case in cases:
        query, expected = case["query"], case["expected"].lower()
        nodes = reranker.postprocess_nodes(retriever.retrieve(query), query_str=query)
        ok = any(expected in " ".join(n.get_content().lower().split()) for n in nodes)
        passed += ok
        print(f"{'PASS' if ok else 'FAIL'}  {query}")

    rate = passed / len(cases)
    print(f"\n{passed}/{len(cases)} passed ({rate:.0%}, need {MIN_PASS_RATE:.0%})")
    return 0 if rate >= MIN_PASS_RATE else 1


if __name__ == "__main__":
    sys.exit(main())
