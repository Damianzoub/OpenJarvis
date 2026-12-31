"""Loads the eval questions from evals/data/golden.json, which stays out of git
because it is written from your own documents. See golden.example.json."""
import json
import sys
from pathlib import Path

GOLDEN_PATH = Path(__file__).resolve().parents[1] / "data" / "golden.json"


def load_golden() -> dict:
    if not GOLDEN_PATH.exists():
        sys.exit(
            f"Missing {GOLDEN_PATH}.\n"
            "Copy golden.example.json to golden.json and fill it with facts from "
            "your own documents in backend/rag/personal_info/."
        )
    data = json.loads(GOLDEN_PATH.read_text())
    cases = data.get("cases") or []
    if not cases or not all(c.get("query") and c.get("expected") for c in cases):
        sys.exit(f"{GOLDEN_PATH}: 'cases' must be a non-empty list, each with 'query' and 'expected'.")
    data.setdefault("open_questions", [])
    return data
