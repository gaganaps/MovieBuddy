"""Phase 4: Deterministic (no-LLM) hybrid retrieval and filter relaxation."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from src.vector_store import search_titles

_LOOKUP_CACHE: dict[str, dict[str, dict[str, Any]]] = {}

LANGUAGE_KEYWORDS = [
    "Kannada",
    "Hindi",
    "Tamil",
    "Telugu",
    "Malayalam",
    "English",
    "Korean",
    "Japanese",
    "Spanish",
    "French",
]

INDUSTRY_TO_LANGUAGE = {
    "sandalwood": "Kannada",
    "bollywood": "Hindi",
    "kollywood": "Tamil",
    "tollywood": "Telugu",
    "mollywood": "Malayalam",
}

PLATFORM_ALIASES = {
    "netflix": "Netflix",
    "amazon prime video": "Amazon Prime Video",
    "amazon prime": "Amazon Prime Video",
    "prime video": "Amazon Prime Video",
    "prime": "Amazon Prime Video",
    "jiohotstar": "JioHotstar",
    "hotstar": "JioHotstar",
    "disney+ hotstar": "JioHotstar",
    "zee5": "ZEE5",
    "sonyliv": "SonyLIV",
    "sony liv": "SonyLIV",
    "aha": "aha",
    "sun nxt": "Sun NXT",
    "youtube": "YouTube",
    "apple tv": "Apple TV",
    "jiocinema": "JioCinema",
}

AVOID_NOTE_PATTERNS = {
    "Violence": [r"\bno violence\b", r"\bwithout violence\b", r"\bavoid violence\b"],
    "Gore": [r"\bno gore\b", r"\bwithout gore\b", r"\bavoid gore\b"],
    "Sexual content": [r"\bno sexual\b", r"\bno nudity\b", r"\bavoid sexual\b"],
    "Drugs": [r"\bno drugs\b", r"\bavoid drugs\b"],
    "Suicide or self harm": [r"\bno suicide\b", r"\bno self[- ]harm\b", r"\bavoid suicide\b"],
    "Strong language": [r"\bno strong language\b", r"\bno swearing\b", r"\bno profanity\b"],
}


@dataclass
class ParsedQuery:
    raw_query: str
    vibe_query: str
    languages: list[str] = field(default_factory=list)
    title_type: str | None = None
    era: str | None = None
    min_year: int | None = None
    max_year: int | None = None
    max_runtime_min: int | None = None
    min_runtime_min: int | None = None
    max_seasons: int | None = None
    free_to_watch: bool = False
    platform_group: str | None = None
    intensity: str | None = None
    watch_with: str | None = None
    family_safe: bool = False
    avoid_notes: list[str] = field(default_factory=list)
    seed_title_id: str | None = None
    seed_title: str | None = None
    missing_seed_title: str | None = None
    hidden_gems: bool = False

    def active_filter_names(self) -> list[str]:
        names: list[str] = []
        if self.languages:
            names.append("language")
        if self.title_type:
            names.append("type")
        if self.era:
            names.append("era")
        if self.min_year is not None or self.max_year is not None:
            names.append("release_year")
        if self.max_runtime_min is not None or self.min_runtime_min is not None:
            names.append("runtime")
        if self.max_seasons is not None:
            names.append("seasons")
        if self.free_to_watch:
            names.append("free_to_watch")
        if self.platform_group:
            names.append("platform_group")
        if self.intensity:
            names.append("intensity")
        if self.watch_with:
            names.append("watch_with")
        if self.family_safe:
            names.append("family_safe")
        if self.avoid_notes:
            names.append("content_to_avoid")
        return names


def load_lookup(lookup_path: Path) -> dict[str, dict[str, Any]]:
    """Load and cache titles_lookup.json."""
    key = str(lookup_path.resolve())
    if key not in _LOOKUP_CACHE:
        _LOOKUP_CACHE[key] = json.loads(lookup_path.read_text(encoding="utf-8"))
    return _LOOKUP_CACHE[key]


def _find_seed_title(title_query: str, lookup: dict[str, dict[str, Any]]) -> dict[str, Any] | None:
    target = title_query.strip().lower()
    if not target:
        return None
    exact_matches = [
        entry
        for entry in lookup.values()
        if entry["title"].strip().lower() == target
        or entry.get("original_title", "").strip().lower() == target
    ]
    if exact_matches:
        return max(exact_matches, key=lambda e: e.get("popularity") or 0.0)

    partial_matches = [
        entry for entry in lookup.values() if target in entry["title"].strip().lower()
    ]
    if partial_matches:
        return max(partial_matches, key=lambda e: e.get("popularity") or 0.0)
    return None


def parse_query(raw_query: str, lookup: dict[str, dict[str, Any]]) -> ParsedQuery:
    """Deterministically extract structured filters and vibe text from a user query."""
    q = raw_query.strip()
    lower = q.lower()
    parsed = ParsedQuery(raw_query=q, vibe_query=q)

    # 1. Languages & industries
    langs: list[str] = []
    for lang in LANGUAGE_KEYWORDS:
        if re.search(rf"\b{re.escape(lang.lower())}\b", lower):
            langs.append(lang)
    for ind, lang in INDUSTRY_TO_LANGUAGE.items():
        if re.search(rf"\b{ind}\b", lower) and lang not in langs:
            langs.append(lang)
    parsed.languages = langs

    # 2. Movie vs Series
    if re.search(r"\b(series|tv show|tv series|web series|shows)\b", lower):
        parsed.title_type = "Series"
    elif re.search(r"\b(movie|movies|film|films)\b", lower):
        parsed.title_type = "Movie"

    # 3. Era & release year
    era_match = re.search(r"\b(19\d0|20\d0)s\b", lower)
    if era_match:
        parsed.era = f"{era_match.group(1)}s"
    else:
        short_era = re.search(r"\b(80|90)s\b", lower)
        if short_era:
            parsed.era = f"19{short_era.group(1)}s"

    after_match = re.search(r"\b(?:after|since|from)\s+(19\d{2}|20\d{2})\b", lower)
    if after_match:
        parsed.min_year = int(after_match.group(1))
    before_match = re.search(r"\b(?:before|until|pre[- ]?)(19\d{2}|20\d{2})\b", lower)
    if before_match:
        parsed.max_year = int(before_match.group(1))

    # 4. Runtime & seasons
    hr_under = re.search(r"\b(?:under|less than|below|max)\s+(\d+(?:\.\d+)?)\s*(?:hours?|hrs?)\b", lower)
    if hr_under:
        parsed.max_runtime_min = int(round(float(hr_under.group(1)) * 60))
    min_under = re.search(r"\b(?:under|less than|below|max)\s+(\d+)\s*(?:minutes?|mins?)\b", lower)
    if min_under:
        parsed.max_runtime_min = int(min_under.group(1))
    hr_over = re.search(r"\b(?:over|more than|above)\s+(\d+(?:\.\d+)?)\s*(?:hours?|hrs?)\b", lower)
    if hr_over:
        parsed.min_runtime_min = int(round(float(hr_over.group(1)) * 60))

    season_match = re.search(r"\b(?:under|max|only)?\s*(\d+)\s*seasons?\b", lower)
    if season_match:
        parsed.max_seasons = int(season_match.group(1))
    elif re.search(r"\b(single season|miniseries|mini-series)\b", lower):
        parsed.max_seasons = 1

    # 5. Free to watch
    if re.search(r"\bfree(?:\s+to\s+watch)?\b", lower) and not re.search(
        r"\b(spoiler[- ]free|ad[- ]free|violence[- ]free)\b", lower
    ):
        parsed.free_to_watch = True

    # 6. Platform group (check longest aliases first)
    for alias in sorted(PLATFORM_ALIASES, key=len, reverse=True):
        if re.search(rf"\b{re.escape(alias)}\b", lower):
            parsed.platform_group = PLATFORM_ALIASES[alias]
            break

    # 7. Intensity
    if re.search(r"\b(light|lighthearted|light-hearted)\b", lower):
        parsed.intensity = "Light"
    elif re.search(r"\b(heavy|intense|grim)\b", lower):
        parsed.intensity = "Heavy"

    # 8. Watch with & family safety
    if re.search(r"\b(family[- ]?friendly|with family|for family|kids|children)\b", lower):
        parsed.watch_with = "Family"
        parsed.family_safe = True
    elif re.search(r"\bwith friends\b", lower):
        parsed.watch_with = "Friends"
    elif re.search(r"\b(date night|with partner|romantic date)\b", lower):
        parsed.watch_with = "Date"
    elif re.search(r"\b(watch alone|solo)\b", lower):
        parsed.watch_with = "Alone"

    # 9. Content to avoid
    for note_tag, patterns in AVOID_NOTE_PATTERNS.items():
        if any(re.search(pat, lower) for pat in patterns):
            parsed.avoid_notes.append(note_tag)

    # 10. Hidden gems
    if re.search(r"\bhidden gems?\b", lower):
        parsed.hidden_gems = True

    # 11. "More like <title>"
    more_like_match = re.search(r"(?:more like|similar to)\s+([^\n,?!]+)", lower)
    if more_like_match:
        candidate = more_like_match.group(1).strip()
        # Strip trailing filter phrases like "on netflix" or "in hindi"
        candidate = re.split(r"\b(?:on|in|under|free|with)\b", candidate)[0].strip()
        seed = _find_seed_title(candidate, lookup)
        if seed:
            parsed.seed_title_id = seed["title_id"]
            parsed.seed_title = seed["title"]
            parsed.vibe_query = seed["search_text"]
        else:
            parsed.missing_seed_title = candidate

    return parsed


def _build_chroma_where(parsed: ParsedQuery) -> dict[str, Any] | None:
    clauses: list[dict[str, Any]] = []
    if parsed.title_type:
        clauses.append({"type": {"$eq": parsed.title_type}})
    if len(parsed.languages) == 1:
        clauses.append({"language": {"$eq": parsed.languages[0]}})
    elif len(parsed.languages) > 1:
        clauses.append({"language": {"$in": parsed.languages}})
    if parsed.era:
        clauses.append({"era": {"$eq": parsed.era}})
    if parsed.min_year is not None:
        clauses.append({"release_year": {"$gte": parsed.min_year}})
    if parsed.max_year is not None:
        clauses.append({"release_year": {"$lte": parsed.max_year}})
    if parsed.free_to_watch:
        clauses.append({"free_to_watch": {"$eq": True}})
    if parsed.max_runtime_min is not None:
        clauses.append({"runtime_min": {"$gt": 0}})
        clauses.append({"runtime_min": {"$lte": parsed.max_runtime_min}})
    if parsed.min_runtime_min is not None:
        clauses.append({"runtime_min": {"$gte": parsed.min_runtime_min}})
    if parsed.max_seasons is not None:
        clauses.append({"seasons": {"$gt": 0}})
        clauses.append({"seasons": {"$lte": parsed.max_seasons}})
    if parsed.intensity:
        clauses.append({"intensity": {"$eq": parsed.intensity}})

    if not clauses:
        return None
    if len(clauses) == 1:
        return clauses[0]
    return {"$and": clauses}


def _passes_post_filters(entry: dict[str, Any], parsed: ParsedQuery) -> bool:
    if parsed.seed_title_id and entry["title_id"] == parsed.seed_title_id:
        return False

    if parsed.platform_group:
        if parsed.platform_group not in entry.get("platform_groups", []):
            return False
        if parsed.free_to_watch:
            has_free_on_platform = any(
                w["platform_group"] == parsed.platform_group
                and w["access_type"] in {"Free", "Free with ads"}
                for w in entry.get("where_to_watch", [])
            )
            if not has_free_on_platform:
                return False

    if parsed.watch_with:
        watch_tokens = [w.strip() for w in entry.get("watch_with", "").split(",") if w.strip()]
        if parsed.watch_with not in watch_tokens:
            return False

    if parsed.family_safe:
        cert = entry.get("certification_in", "Unknown")
        if cert in {"A", "Unknown"} or "adults only" in entry.get("content_notes", "").lower():
            return False

    if parsed.avoid_notes:
        notes_lower = entry.get("content_notes", "").lower()
        for avoided in parsed.avoid_notes:
            if avoided.lower() in notes_lower:
                return False

    return True


def _run_hybrid_candidates(
    parsed: ParsedQuery,
    chroma_dir: Path,
    lookup: dict[str, dict[str, Any]],
    n_candidates: int = 150,
) -> list[dict[str, Any]]:
    where = _build_chroma_where(parsed)
    try:
        res = search_titles(
            parsed.vibe_query,
            chroma_dir,
            n_results=n_candidates,
            where=where,
        )
    except Exception:
        return []

    ids = res.get("ids", [[]])[0]
    distances = res.get("distances", [[]])[0]
    candidates: list[dict[str, Any]] = []
    for tid, dist in zip(ids, distances):
        entry = lookup.get(tid)
        if not entry or not _passes_post_filters(entry, parsed):
            continue
        similarity = max(0.0, 1.0 - float(dist))
        rating_norm = float(entry.get("rating") or 0.0) / 10.0
        if parsed.hidden_gems:
            pop = float(entry.get("popularity") or 100.0)
            gem_bonus = 0.1 if pop < 30.0 else 0.0
            score = 0.75 * similarity + 0.20 * rating_norm + gem_bonus
        else:
            score = 0.85 * similarity + 0.15 * rating_norm

        candidates.append(
            {
                "title_id": tid,
                "score": round(score, 4),
                "similarity": round(similarity, 4),
                "distance": round(float(dist), 4),
                "entry": entry,
            }
        )

    candidates.sort(key=lambda c: c["score"], reverse=True)
    return candidates


def _clone_without_filter(parsed: ParsedQuery, filter_name: str) -> ParsedQuery:
    cloned = ParsedQuery(
        raw_query=parsed.raw_query,
        vibe_query=parsed.vibe_query,
        languages=list(parsed.languages),
        title_type=parsed.title_type,
        era=parsed.era,
        min_year=parsed.min_year,
        max_year=parsed.max_year,
        max_runtime_min=parsed.max_runtime_min,
        min_runtime_min=parsed.min_runtime_min,
        max_seasons=parsed.max_seasons,
        free_to_watch=parsed.free_to_watch,
        platform_group=parsed.platform_group,
        intensity=parsed.intensity,
        watch_with=parsed.watch_with,
        family_safe=parsed.family_safe,
        avoid_notes=list(parsed.avoid_notes),
        seed_title_id=parsed.seed_title_id,
        seed_title=parsed.seed_title,
        missing_seed_title=parsed.missing_seed_title,
        hidden_gems=parsed.hidden_gems,
    )
    if filter_name == "language":
        cloned.languages = []
    elif filter_name == "type":
        cloned.title_type = None
    elif filter_name == "era":
        cloned.era = None
    elif filter_name == "release_year":
        cloned.min_year = None
        cloned.max_year = None
    elif filter_name == "runtime":
        cloned.max_runtime_min = None
        cloned.min_runtime_min = None
    elif filter_name == "seasons":
        cloned.max_seasons = None
    elif filter_name == "free_to_watch":
        cloned.free_to_watch = False
    elif filter_name == "platform_group":
        cloned.platform_group = None
    elif filter_name == "intensity":
        cloned.intensity = None
    elif filter_name == "watch_with":
        cloned.watch_with = None
    elif filter_name == "family_safe":
        cloned.family_safe = False
    elif filter_name == "content_to_avoid":
        cloned.avoid_notes = []
    return cloned


def retrieve(
    user_query: str,
    chroma_dir: Path,
    lookup_path: Path,
    top_k: int = 5,
) -> dict[str, Any]:
    """Run Phase 4 no-LLM hybrid retrieval and return up to top_k picks or relaxation hints."""
    lookup = load_lookup(lookup_path)
    parsed = parse_query(user_query, lookup)

    if parsed.missing_seed_title:
        return {
            "query": user_query,
            "parsed": parsed,
            "picks": [],
            "message": (
                f"'{parsed.missing_seed_title}' is not in the 3,000-title dataset, "
                "so I cannot look up similar titles from it."
            ),
            "relaxation_suggestions": [],
        }

    candidates = _run_hybrid_candidates(parsed, chroma_dir, lookup)
    if candidates:
        return {
            "query": user_query,
            "parsed": parsed,
            "picks": candidates[:top_k],
            "message": f"Found {min(len(candidates), top_k)} match(es) from the dataset.",
            "relaxation_suggestions": [],
        }

    # Zero-match: leave-one-filter-out diagnostic
    suggestions: list[dict[str, Any]] = []
    for fname in parsed.active_filter_names():
        relaxed_query = _clone_without_filter(parsed, fname)
        relaxed_hits = _run_hybrid_candidates(relaxed_query, chroma_dir, lookup)
        if relaxed_hits:
            suggestions.append({"filter": fname, "matches_if_relaxed": len(relaxed_hits)})

    if suggestions:
        best = sorted(suggestions, key=lambda s: s["matches_if_relaxed"], reverse=True)
        filter_list = ", ".join(f"{s['filter']} ({s['matches_if_relaxed']} matches)" for s in best)
        msg = (
            "Nothing in the 3,000-title dataset matches all of your filters. "
            f"Try relaxing: {filter_list}."
        )
    else:
        # Multi-filter conflict: check keeping only one core filter at a time
        core_hits: list[dict[str, Any]] = []
        for fname in parsed.active_filter_names():
            only_one = ParsedQuery(raw_query=parsed.raw_query, vibe_query=parsed.vibe_query)
            if fname == "language":
                only_one.languages = list(parsed.languages)
            elif fname == "type":
                only_one.title_type = parsed.title_type
            elif fname == "platform_group":
                only_one.platform_group = parsed.platform_group
            else:
                continue
            hits = _run_hybrid_candidates(only_one, chroma_dir, lookup)
            if hits:
                core_hits.append({"filter": f"keep_only_{fname}", "matches_if_relaxed": len(hits)})
        best = sorted(core_hits, key=lambda s: s["matches_if_relaxed"], reverse=True)
        msg = (
            "Nothing in the 3,000-title dataset matches all of your filters. "
            "Try relaxing multiple filters (for example, era, platform, or free-to-watch)."
        )

    return {
        "query": user_query,
        "parsed": parsed,
        "picks": [],
        "message": msg,
        "relaxation_suggestions": best,
    }
