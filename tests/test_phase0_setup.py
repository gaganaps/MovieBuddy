import importlib
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def test_python_version():
    assert sys.version_info[:2] == (3, 11), f"Expected Python 3.11, got {sys.version}"


def test_required_directories_exist():
    for folder in ["src", "scripts", "tests", "static", "chroma_db", "data/processed"]:
        assert (ROOT / folder).is_dir(), f"Missing directory: {folder}"


def test_gitignore_hides_env():
    gitignore = (ROOT / ".gitignore").read_text(encoding="utf-8")
    lines = [line.strip() for line in gitignore.splitlines() if line.strip() and not line.strip().startswith("#")]
    assert ".env" in lines, ".env must be listed in .gitignore"


def test_required_packages_importable():
    for pkg in ["openpyxl", "fastembed", "chromadb", "groq", "dotenv", "fastapi", "uvicorn", "pytest"]:
        importlib.import_module(pkg)


def test_no_pytorch_or_sentence_transformers():
    for forbidden in ["torch", "sentence_transformers"]:
        try:
            importlib.import_module(forbidden)
            raise AssertionError(f"Forbidden heavy package installed: {forbidden}")
        except ImportError:
            pass
