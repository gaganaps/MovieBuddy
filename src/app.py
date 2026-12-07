"""Phase 7: Lightweight FastAPI server connecting ui/index.html to Phase 6."""

from __future__ import annotations

import os
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from dotenv import load_dotenv
from fastapi import FastAPI
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from src.guardrails import answer_query
from src.retriever import load_lookup
from src.vector_store import get_chroma_collection, get_embedding_model

load_dotenv()

ROOT = Path(__file__).resolve().parent.parent
CHROMA_DIR = ROOT / os.getenv("CHROMA_DIR", "data/chroma")
LOOKUP_PATH = ROOT / os.getenv("LOOKUP_PATH", "data/processed/titles_lookup.json")
UI_INDEX_PATH = ROOT / "ui" / "index.html"


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Warm up singletons once at startup to fit Render's 512 MB RAM ceiling."""
    load_lookup(LOOKUP_PATH)
    get_embedding_model()
    get_chroma_collection(CHROMA_DIR, create=False)
    yield


app = FastAPI(
    title="Movie Buddy",
    description="Vibe-based movie and series finder for India",
    lifespan=lifespan,
)


class RecommendRequest(BaseModel):
    query: str = Field(..., min_length=0, max_length=2000)


def _format_pick_card(pick: dict[str, Any]) -> dict[str, Any]:
    """Serialize a Phase 4/6 pick into the card structure expected by ui/index.html."""
    e = pick["entry"]
    duration = (
        f"{e['runtime_min']} min"
        if e.get("type") == "Movie"
        else f"{e.get('seasons') or 1} season(s)"
    )

    watch_rows = e.get("where_to_watch", [])
    platforms: list[dict[str, Any]] = []
    seen: set[tuple[str, str]] = set()
    for w in watch_rows:
        key = (w["platform_group"], w["access_type"])
        if key in seen:
            continue
        seen.add(key)
        is_primary = w["access_type"] in {"Free", "Free with ads", "Subscription"}
        platforms.append(
            {
                "name": f"{w['platform_group']} · {w['access_type']}",
                "primary": is_primary,
            }
        )
        if len(platforms) >= 4:
            break

    if not platforms:
        platforms = [{"name": "No India availability listed", "primary": False}]

    as_of = watch_rows[0]["as_of"] if watch_rows else (e.get("data_as_of") or "Unknown")

    mood_genres = ", ".join(p for p in [e.get("mood"), e.get("genres")] if p)
    overview = (e.get("overview") or "").strip()
    why_parts = [p for p in [mood_genres, overview] if p]
    why = " — ".join(why_parts)
    if len(why) > 220:
        why = why[:217].rsplit(" ", 1)[0] + "..."

    rating_val = e.get("rating")
    rating_str = f"★ {rating_val}/10" if rating_val is not None else "★ N/A"

    return {
        "title_id": e["title_id"],
        "title": e["title"],
        "type": e["type"],
        "year": str(e.get("release_year") or ""),
        "language": e.get("language") or "",
        "duration": duration,
        "rating": rating_str,
        "cert": e.get("certification_in") or "Unknown",
        "hook": f"“{e.get('hook', '')}”" if e.get("hook") else "",
        "why": why,
        "poster": e.get("poster_url") or "",
        "platforms": platforms,
        "as_of": as_of,
        "tmdb_url": e.get("tmdb_url") or "",
    }


@app.get("/")
def serve_ui():
    """Serve the single-page Google Stitch UI."""
    return FileResponse(UI_INDEX_PATH)


@app.get("/health")
def health_check() -> dict[str, Any]:
    """Health check endpoint for Render."""
    collection = get_chroma_collection(CHROMA_DIR, create=False)
    return {"status": "ok", "collection_count": collection.count()}


@app.post("/api/recommend")
def recommend(req: RecommendRequest) -> dict[str, Any]:
    """Run Phase 6 end-to-end pipeline and return grounded answer + card payloads."""
    result = answer_query(req.query, CHROMA_DIR, LOOKUP_PATH)
    cards = [_format_pick_card(p) for p in result.get("picks", [])]
    return {
        "query": req.query,
        "answer": result.get("text", ""),
        "picks": cards,
        "zero_match": len(cards) == 0,
        "guardrail_triggered": result.get("guardrail_triggered"),
        "source": result.get("source"),
    }
