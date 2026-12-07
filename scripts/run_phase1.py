"""CLI entry point for Phase 1: load and clean all sheets into data/processed/."""

from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from src.data_loader import run_phase1  # noqa: E402


def main() -> None:
    xlsx_path = ROOT / "data" / "movie_buddy_starter_3000.xlsx"
    output_dir = ROOT / "data" / "processed"
    summary = run_phase1(xlsx_path, output_dir)
    print("Phase 1 complete:")
    for key, val in summary.items():
        print(f"  {key}: {val}")


if __name__ == "__main__":
    main()
