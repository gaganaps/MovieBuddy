"""CLI entry point for Phase 5: test 2 scenarios (matched query + zero-match query)."""

from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from src.generator import generate_response  # noqa: E402
from src.retriever import retrieve  # noqa: E402

SCENARIOS = [
    "Something light about friendship, Kannada or Hindi, under 2 hours, free to watch",
    "Kannada horror series from 1980s free to watch on Netflix",
]


def main() -> None:
    chroma_dir = ROOT / "data" / "chroma"
    lookup_path = ROOT / "data" / "processed" / "titles_lookup.json"

    for idx, query in enumerate(SCENARIOS, 1):
        print(f"\n=== Scenario {idx}: {query} ===")
        retrieval = retrieve(query, chroma_dir, lookup_path, top_k=5)
        result = generate_response(query, retrieval)
        print(
            f"Model: {result['model']} | Temp: {result['temperature']} | "
            f"MaxTokens: {result['max_tokens']} | Source: {result['source']}"
        )
        print(result["text"])


if __name__ == "__main__":
    main()
