import time
from pathlib import Path

from src.vector_store import COLLECTION_NAME, get_chroma_collection, search_titles

ROOT = Path(__file__).resolve().parent.parent
CHROMA_DIR = ROOT / "data" / "chroma"


def test_chroma_persisted_count():
    assert CHROMA_DIR.is_dir(), f"Missing ChromaDB directory at {CHROMA_DIR}"
    collection = get_chroma_collection(CHROMA_DIR, create=False)
    assert collection.name == COLLECTION_NAME
    assert collection.count() == 3000


def test_family_thriller_search_returns_metadata_and_fast():
    # Warm up model first, then measure query latency
    _ = search_titles("family thriller", CHROMA_DIR, n_results=5)
    t0 = time.perf_counter()
    res = search_titles("family thriller", CHROMA_DIR, n_results=5)
    elapsed_ms = (time.perf_counter() - t0) * 1000

    assert len(res["ids"][0]) == 5
    assert len(res["metadatas"][0]) == 5
    for meta in res["metadatas"][0]:
        assert "title_id" in meta
        assert "title" in meta
        assert "type" in meta
        assert "certification_in" in meta
    assert elapsed_ms < 500, f"Expected fast warm query, got {elapsed_ms:.1f} ms"
