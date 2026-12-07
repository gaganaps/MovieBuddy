"""CLI entry point for Phase 2: generate chunks.json in data/processed/."""

from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from src.chunker import run_phase2  # noqa: E402


def main() -> None:
    lookup_path = ROOT / "data" / "processed" / "titles_lookup.json"
    output_path = ROOT / "data" / "processed" / "chunks.json"
    summary = run_phase2(lookup_path, output_path)
    print("Phase 2 complete:")
    for key, val in summary.items():
        print(f"  {key}: {val}")


if __name__ == "__main__":
    main()
