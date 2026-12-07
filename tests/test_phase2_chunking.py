import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CHUNKS_PATH = ROOT / "data" / "processed" / "chunks.json"


def test_chunks_count_and_uniqueness():
    chunks = json.loads(CHUNKS_PATH.read_text(encoding="utf-8"))
    assert len(chunks) == 3000
    assert len({c["id"] for c in chunks}) == 3000
    assert all(isinstance(c["text"], str) and c["text"].strip() != "" for c in chunks)


def test_chunks_metadata_primitive_types_only():
    chunks = json.loads(CHUNKS_PATH.read_text(encoding="utf-8"))
    allowed_types = (str, int, float, bool)
    for chunk in chunks:
        meta = chunk["metadata"]
        assert isinstance(meta, dict)
        for key, val in meta.items():
            assert isinstance(val, allowed_types), (
                f"Chunk {chunk['id']} metadata[{key!r}] has invalid type {type(val)}"
            )
        assert meta["certification_in"] != ""
