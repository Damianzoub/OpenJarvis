"""
RAG evaluation: scores the Knowledge agent on the five metrics that matter for RAG.

Needs Qdrant + Ollama running and the index built (python -m rag.offline).
Run from repo root: python evals/evaluators/rag_evaluation.py
"""
import asyncio
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[2] / "backend"
sys.path.insert(0, str(BACKEND))

from dotenv import load_dotenv

load_dotenv(BACKEND / ".env")

from deepeval import evaluate
from deepeval.metrics import (
    AnswerRelevancyMetric,
    ContextualPrecisionMetric,
    ContextualRecallMetric,
    FaithfulnessMetric,
    GEval,
)
from deepeval.models.llms.ollama_model import OllamaModel
from deepeval.test_case import LLMTestCase, LLMTestCaseParams

from agent.knowledge_agent import make_knowledge_agent
from rag.config import configure_llamaIndex
from rag.online import load_index
from rag.reranker import rerank_cross_embed
from rag.retriever import hybrid_retriever

from golden import load_golden

THRESHOLD = 0.7


async def build_test_cases(golden, retriever, reranker, agent) -> list[LLMTestCase]:
    cases = []
    for query, reference in golden:
        nodes = reranker.postprocess_nodes(retriever.retrieve(query), query_str=query)
        context = [n.get_content() for n in nodes]
        result = await agent.ainvoke({"messages": [{"role": "user", "content": query}]})
        cases.append(
            LLMTestCase(
                input=query,
                actual_output=result["messages"][-1].content,
                retrieval_context=context,
                expected_output=reference,
            )
        )
    return cases


def main() -> int:
    golden = [(c["query"], c["reference"]) for c in load_golden()["cases"] if c.get("reference")]
    if not golden:
        sys.exit("No cases in golden.json have a 'reference' answer to grade against.")

    configure_llamaIndex()
    index = load_index()
    retriever = hybrid_retriever(index, index.docstore.docs, docstore=index.docstore)
    reranker = rerank_cross_embed()
    agent = make_knowledge_agent()

    test_cases = asyncio.run(build_test_cases(golden, retriever, reranker, agent))

    judge = OllamaModel(model="qwen2.5:7b", base_url="http://localhost:11434")
    metrics = [
        ContextualRecallMetric(threshold=THRESHOLD, model=judge),
        ContextualPrecisionMetric(threshold=THRESHOLD, model=judge),
        FaithfulnessMetric(threshold=THRESHOLD, model=judge),
        AnswerRelevancyMetric(threshold=THRESHOLD, model=judge),
        GEval(
            name="Answer Correctness",
            criteria="Determine whether the actual output is factually correct and complete compared to the expected output.",
            evaluation_params=[LLMTestCaseParams.ACTUAL_OUTPUT, LLMTestCaseParams.EXPECTED_OUTPUT],
            threshold=THRESHOLD,
            model=judge,
        ),
    ]

    result = evaluate(test_cases=test_cases, metrics=metrics)
    return 0 if all(r.success for r in result.test_results) else 1


if __name__ == "__main__":
    sys.exit(main())
