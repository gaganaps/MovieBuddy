"""Phase 2: Build 1-chunk-per-title documents with ChromaDB-compatible metadata."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any


def _safe_str(value: Any, default: str = "") -> str:
    if value is None:
        return default
    return str(value).strip()


def _safe_int(value: Any, default: int = 0) -> int:
    if value is None or value == "":
        return default
    return int(value)


def _safe_float(value: Any, default: float = 0.0) -> float:
    if value is None or value == "":
        return default
    return float(value)


def _safe_bool(value: Any) -> bool:
    return bool(value)


def build_chunk(entry: dict[str, Any]) -> dict[str, Any]:
    """Convert a joined titles_lookup entry into a single {id, text, metadata} chunk."""
    title_id = _safe_str(entry.get("title_id"))
    text = _safe_str(entry.get("search_text"))
    if not text:
        parts = [
            _safe_str(entry.get("title")),
            _safe_str(entry.get("genres")),
            _safe_str(entry.get("keywords")),
            _safe_str(entry.get("hook")),
            _safe_str(entry.get("overview")),
        ]
        text = " ".join(p for p in parts if p).strip()

    platform_groups_list = entry.get("platform_groups") or []
    platform_groups_str = ", ".join(str(p).strip() for p in platform_groups_list if str(p).strip())

    metadata: dict[str, str | int | float | bool] = {
        "title_id": title_id,
        "title": _safe_str(entry.get("title")),
        "type": _safe_str(entry.get("type")),
        "language": _safe_str(entry.get("language")),
        "industry": _safe_str(entry.get("industry")),
        "release_year": _safe_int(entry.get("release_year"), 0),
        "era": _safe_str(entry.get("era")),
        "runtime_min": _safe_int(entry.get("runtime_min"), 0),
        "length_bucket": _safe_str(entry.get("length_bucket")),
        "seasons": _safe_int(entry.get("seasons"), 0),
        "certification_in": _safe_str(entry.get("certification_in"), "Unknown") or "Unknown",
        "intensity": _safe_str(entry.get("intensity")),
        "watch_with": _safe_str(entry.get("watch_with")),
        "free_to_watch": _safe_bool(entry.get("free_to_watch")),
        "rating": _safe_float(entry.get("rating"), 0.0),
        "vote_count": _safe_int(entry.get("vote_count"), 0),
        "popularity": _safe_float(entry.get("popularity"), 0.0),
        "has_plot": _safe_bool(entry.get("has_plot")),
        "platform_groups": platform_groups_str,
        "genres": _safe_str(entry.get("genres")),
        "mood": _safe_str(entry.get("mood")),
        "themes": _safe_str(entry.get("themes")),
        "content_notes": _safe_str(entry.get("content_notes")),
    }

    return {
        "id": title_id,
        "text": text,
        "metadata": metadata,
    }


def run_phase2(lookup_path: Path, output_path: Path) -> dict[str, Any]:
    """Build 3,000 chunks from titles_lookup.json and save to data/processed/chunks.json."""
    lookup: dict[str, dict[str, Any]] = json.loads(lookup_path.read_text(encoding="utf-8"))
    chunks = [build_chunk(entry) for entry in lookup.values()]

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(chunks, ensure_ascii=False, indent=2), encoding="utf-8")

    return {
        "chunks_count": len(chunks),
        "empty_texts": sum(1 for c in chunks if not c["text"]),
        "output_path": str(output_path),
    }
