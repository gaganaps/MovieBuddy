"""CLI entry point for Phase 3: embed all chunks and persist to data/chroma."""

from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from src.vector_store import ingest_chunks  # noqa: E402


def main() -> None:
    chunks_path = ROOT / "data" / "processed" / "chunks.json"
    chroma_dir = ROOT / "data" / "chroma"
    summary = ingest_chunks(chunks_path, chroma_dir)
    print("Phase 3 complete:")
    for key, val in summary.items():
        print(f"  {key}: {val}")


if __name__ == "__main__":
    main()
