"""Phase 3: Local CPU ONNX embeddings (FastEmbed) and persistent ChromaDB store."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

import chromadb
from dotenv import load_dotenv
from fastembed import TextEmbedding

load_dotenv()

EMBEDDING_MODEL_NAME = os.getenv("EMBEDDING_MODEL", "BAAI/bge-small-en-v1.5")
COLLECTION_NAME = os.getenv("CHROMA_COLLECTION", "movie_buddy_titles")

_embedding_model: TextEmbedding | None = None


def get_embedding_model() -> TextEmbedding:
    """Return a singleton FastEmbed ONNX model instance."""
    global _embedding_model
    if _embedding_model is None:
        _embedding_model = TextEmbedding(model_name=EMBEDDING_MODEL_NAME)
    return _embedding_model


def get_chroma_collection(chroma_dir: Path, create: bool = False):
    """Open (or create) the persistent ChromaDB collection at chroma_dir."""
    if not create and not chroma_dir.exists():
        raise FileNotFoundError(
            f"ChromaDB directory not found at {chroma_dir}. Run Phase 3 ingestion first."
        )
    chroma_dir.mkdir(parents=True, exist_ok=True)
    client = chromadb.PersistentClient(path=str(chroma_dir))
    if create:
        return client.get_or_create_collection(
            name=COLLECTION_NAME,
            metadata={"hnsw:space": "cosine"},
        )
    return client.get_collection(name=COLLECTION_NAME)


def ingest_chunks(
    chunks_path: Path,
    chroma_dir: Path,
    batch_size: int = 128,
) -> dict[str, Any]:
    """Embed all chunks from chunks.json and upsert into persistent ChromaDB."""
    chunks: list[dict[str, Any]] = json.loads(chunks_path.read_text(encoding="utf-8"))
    model = get_embedding_model()
    collection = get_chroma_collection(chroma_dir, create=True)

    total = len(chunks)
    for start in range(0, total, batch_size):
        batch = chunks[start : start + batch_size]
        ids = [c["id"] for c in batch]
        texts = [c["text"] for c in batch]
        metadatas = [c["metadata"] for c in batch]
        embeddings = [vec.tolist() for vec in model.embed(texts)]
        collection.upsert(
            ids=ids,
            embeddings=embeddings,
            documents=texts,
            metadatas=metadatas,
        )

    return {
        "model_name": EMBEDDING_MODEL_NAME,
        "collection_name": COLLECTION_NAME,
        "collection_count": collection.count(),
        "chroma_dir": str(chroma_dir),
    }


def search_titles(
    query_text: str,
    chroma_dir: Path,
    n_results: int = 5,
    where: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Embed query_text with FastEmbed and query persistent ChromaDB."""
    model = get_embedding_model()
    collection = get_chroma_collection(chroma_dir, create=False)
    query_vec = next(model.embed([query_text])).tolist()

    query_kwargs: dict[str, Any] = {
        "query_embeddings": [query_vec],
        "n_results": n_results,
        "include": ["metadatas", "documents", "distances"],
    }
    if where:
        query_kwargs["where"] = where

    return collection.query(**query_kwargs)
