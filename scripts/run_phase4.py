"""CLI entry point for Phase 4: run 3 retrieval test questions and print top 5 scores."""

from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from src.retriever import retrieve  # noqa: E402

TEST_QUESTIONS = [
    "Something light about friendship, Kannada or Hindi, under 2 hours, free to watch",
    "Family friendly thriller movie",
    "Kannada horror series from 1980s free to watch on Netflix",
]


def main() -> None:
    chroma_dir = ROOT / "data" / "chroma"
    lookup_path = ROOT / "data" / "processed" / "titles_lookup.json"

    for i, q in enumerate(TEST_QUESTIONS, 1):
        print(f"\n=== Question {i}: {q} ===")
        result = retrieve(q, chroma_dir, lookup_path, top_k=5)
        print(f"Message: {result['message']}")
        if not result["picks"]:
            print(f"Relaxation suggestions: {result['relaxation_suggestions']}")
            continue
        for rank, pick in enumerate(result["picks"], 1):
            e = pick["entry"]
            watch = [
                f"{w['platform_group']} ({w['access_type']}, as_of {w['as_of']})"
                for w in e["where_to_watch"][:3]
            ]
            dur = f"{e['runtime_min']} min" if e["type"] == "Movie" else f"{e['seasons']} season(s)"
            print(
                f"  {rank}. {e['title']} ({e['release_year']}) | {e['type']} | {e['language']} | "
                f"{dur} | Cert: {e['certification_in']} | Rating: {e['rating']} | "
                f"Score: {pick['score']:.4f} (sim={pick['similarity']:.4f})"
            )
            print(f"     Where to watch: {', '.join(watch) if watch else 'None listed'}")


if __name__ == "__main__":
    main()
