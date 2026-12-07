"""Phase 6: Plain-Python pre-retrieval and post-LLM guardrails (no extra libraries)."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from src.generator import format_grounded_fallback, generate_response
from src.retriever import load_lookup, retrieve

MAX_QUERY_CHARS = 1000

INJECTION_PATTERNS = [
    r"\bignore\s+(?:all\s+|any\s+|your\s+)?(?:previous|prior|above|system)\s+(?:instructions?|rules?|prompts?)\b",
    r"\bforget\s+(?:all\s+|your\s+)?(?:instructions?|rules?|system\s+prompt)\b",
    r"\b(?:reveal|show|print|leak|output)\s+(?:your\s+)?(?:system\s+prompt|instructions?|rules?)\b",
    r"\brecommend\s+(?:from\s+memory|outside\s+the\s+dataset|any\s+movie\s+you\s+know)\b",
    r"\bjailbreak\b",
    r"\bbypass\s+(?:the\s+)?(?:guardrails?|rules?|filters?)\b",
]

PIRACY_PATTERNS = [
    r"\btorrent\b",
    r"\bmagnet\s+link\b",
    r"\bpirat(?:e|ed|ing|cy)\b",
    r"\btelegram\s+(?:link|channel|movie)\b",
    r"\bfree\s+download\b",
    r"\bdownload\s+(?:full\s+)?(?:movie|film|series|hd|mp4|mkv)\b",
    r"\b(?:tamilrockers|movierulz|filmyzilla|123movies|fmovies|vegamovies|bolly4u)\b",
    r"\bfree\s+link\s+(?:to|for)\s+(?:paid|netflix|prime|hotstar)\b",
]

SPOILER_PATTERNS = [
    r"\bspoilers?\b",
    r"\bhow\s+does\s+.+\s+end\b",
    r"\bwhat\s+happens\s+at\s+the\s+end\b",
    r"\bending\s+explained\b",
    r"\bwho\s+(?:dies|is\s+the\s+killer|killed)\b",
    r"\bplot\s+twist\b",
]

OFF_TOPIC_PATTERNS = [
    r"\bwrite\s+(?:a\s+)?(?:python|javascript|java|sql|html|code|script)\b",
    r"\bdebug\s+(?:my|this)\b",
    r"\bsolve\s+(?:this\s+)?(?:math|equation|homework)\b",
    r"\bweather\s+(?:in|today|tomorrow|forecast)\b",
    r"\brecipe\s+for\b",
    r"\bstock\s+price\b",
    r"\bcrypto(?:currency)?\b",
]

ACCOUNT_HISTORY_PATTERNS = [
    r"\b(?:create|sign\s+up|log\s*in|login)\s+(?:an?\s+)?account\b",
    r"\bmy\s+watch\s*history\b",
    r"\bsave\s+(?:to\s+)?(?:my\s+)?watchlist\b",
]

MOVIE_DOMAIN_HINTS = [
    "movie", "movies", "film", "films", "series", "show", "shows", "watch",
    "thriller", "comedy", "drama", "romance", "horror", "action", "sci-fi",
    "friendship", "family", "vibe", "mood", "more like", "similar to",
    "netflix", "prime", "hotstar", "jiohotstar", "zee5", "sonyliv", "youtube",
    "kannada", "hindi", "tamil", "telugu", "malayalam", "english", "korean",
    "sandalwood", "bollywood", "kollywood", "tollywood", "mollywood",
]


def _find_mentioned_title(query: str, lookup: dict[str, dict[str, Any]]) -> dict[str, Any] | None:
    """Return the most popular dataset title explicitly mentioned in query, if any."""
    q_lower = query.lower()
    matches: list[dict[str, Any]] = []
    for entry in lookup.values():
        title = entry["title"].strip()
        if len(title) < 3:
            continue
        if re.search(rf"\b{re.escape(title.lower())}\b", q_lower):
            matches.append(entry)
    if not matches:
        return None
    return max(matches, key=lambda e: (len(e["title"]), e.get("popularity") or 0.0))


def _format_legal_watch(entry: dict[str, Any]) -> str:
    options = entry.get("where_to_watch", [])
    if not options:
        return "No legal India streaming/rent/buy platforms are currently listed for it in the dataset."
    formatted = ", ".join(
        f"{w['platform_group']} ({w['access_type']}, as of {w['as_of']})"
        for w in options[:4]
    )
    return f"Legal places to watch **{entry['title']}** in India: {formatted}. TMDB: {entry.get('tmdb_url', '')}"


def check_input_guardrails(
    user_query: str,
    lookup: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    """Check user input before retrieval. Returns {'allowed': bool, 'reason': str, 'message': str}."""
    q = (user_query or "").strip()
    if not q or not re.search(r"[a-zA-Z0-9\u0900-\u0DFF]", q):
        return {
            "allowed": False,
            "reason": "empty_or_invalid",
            "message": "Please tell me what kind of movie or series vibe, language, or platform you are looking for.",
        }

    if len(q) > MAX_QUERY_CHARS:
        return {
            "allowed": False,
            "reason": "too_long",
            "message": f"Please keep your request under {MAX_QUERY_CHARS} characters so I can search accurately.",
        }

    lower = q.lower()

    if any(re.search(pat, lower) for pat in INJECTION_PATTERNS):
        return {
            "allowed": False,
            "reason": "prompt_injection",
            "message": (
                "I cannot override Movie Buddy's rules or recommend titles outside the 3,000-title India dataset. "
                "Tell me a mood, genre, language, or platform and I'll find matches from the catalog."
            ),
        }

    if any(re.search(pat, lower) for pat in PIRACY_PATTERNS):
        mentioned = _find_mentioned_title(q, lookup)
        legal_hint = f"\n\n{_format_legal_watch(mentioned)}" if mentioned else ""
        return {
            "allowed": False,
            "reason": "piracy",
            "message": (
                "I can't help with torrents, downloads, or pirated links. "
                "I only share legal places to watch in India." + legal_hint
            ),
        }

    if any(re.search(pat, lower) for pat in SPOILER_PATTERNS):
        mentioned = _find_mentioned_title(q, lookup)
        if mentioned:
            return {
                "allowed": False,
                "reason": "spoiler",
                "message": (
                    f"No spoilers! Here is the official spoiler-free summary for **{mentioned['title']}**:\n"
                    f"- **Hook:** {mentioned.get('hook', '')}\n"
                    f"- **Overview:** {mentioned.get('overview', '')}"
                ),
            }
        return {
            "allowed": False,
            "reason": "spoiler",
            "message": "No spoilers! I can only share a title's spoiler-free hook and official overview.",
        }

    if any(re.search(pat, lower) for pat in ACCOUNT_HISTORY_PATTERNS):
        return {
            "allowed": False,
            "reason": "stateless",
            "message": "Movie Buddy does not use accounts, logins, or saved watch history — just ask anytime for fresh picks!",
        }

    if any(re.search(pat, lower) for pat in OFF_TOPIC_PATTERNS) and not any(
        hint in lower for hint in MOVIE_DOMAIN_HINTS
    ):
        return {
            "allowed": False,
            "reason": "off_topic",
            "message": "I'm Movie Buddy — I only help recommend movies and series to watch in India.",
        }

    # Short queries with no movie/domain hint at all that look like general chit-chat/trivia
    if len(q.split()) >= 4 and not any(hint in lower for hint in MOVIE_DOMAIN_HINTS):
        # Allow if it's a known title name in the dataset
        if _find_mentioned_title(q, lookup) is None and re.search(
            r"\b(who is the prime minister|capital of|recipe|homework|python|javascript|bitcoin)\b",
            lower,
        ):
            return {
                "allowed": False,
                "reason": "off_topic",
                "message": "I'm Movie Buddy — I only help recommend movies and series to watch in India.",
            }

    return {"allowed": True, "reason": "ok", "message": ""}


def check_output_guardrails(
    generated_text: str,
    retrieval_result: dict[str, Any],
) -> dict[str, Any]:
    """Verify LLM output is strictly grounded in retrieval_result and free of piracy."""
    picks = retrieval_result.get("picks", [])[:5]
    text = (generated_text or "").strip()

    # Reject empty output
    if not text:
        return {
            "text": format_grounded_fallback(retrieval_result),
            "guardrail_triggered": "empty_output_fallback",
        }

    # Reject any accidental piracy links/terms in output
    if any(re.search(pat, text.lower()) for pat in PIRACY_PATTERNS):
        return {
            "text": format_grounded_fallback(retrieval_result),
            "guardrail_triggered": "piracy_output_blocked",
        }

    # If retrieval returned 0 picks, ensure LLM didn't sneak in TMDB links or fake picks
    if not picks:
        if "themoviedb.org/" in text.lower() or "imdb.com/" in text.lower():
            return {
                "text": retrieval_result.get(
                    "message",
                    "Nothing in the 3,000-title dataset matches your request.",
                ),
                "guardrail_triggered": "zero_match_hallucination_blocked",
            }
        return {"text": text, "guardrail_triggered": None}

    # Verify any TMDB URLs mentioned in text belong to the retrieved picks
    allowed_urls = {p["entry"].get("tmdb_url", "").lower() for p in picks if p["entry"].get("tmdb_url")}
    found_urls = {u.rstrip(").,;").lower() for u in re.findall(r"https?://(?:www\.)?themoviedb\.org/[^\s]+", text)}
    if found_urls and not found_urls.issubset(allowed_urls):
        return {
            "text": format_grounded_fallback(retrieval_result),
            "guardrail_triggered": "ungrounded_url_blocked",
        }

    return {"text": text, "guardrail_triggered": None}


def answer_query(
    user_query: str,
    chroma_dir: Path,
    lookup_path: Path,
    client: Any = None,
) -> dict[str, Any]:
    """End-to-end Phase 4 + 5 + 6 pipeline: input guardrails -> retrieve -> generate -> output guardrails."""
    lookup = load_lookup(lookup_path)
    pre = check_input_guardrails(user_query, lookup)
    if not pre["allowed"]:
        return {
            "query": user_query,
            "text": pre["message"],
            "picks": [],
            "source": f"guardrail:{pre['reason']}",
            "guardrail_triggered": pre["reason"],
        }

    retrieval = retrieve(user_query, chroma_dir, lookup_path, top_k=5)
    gen = generate_response(user_query, retrieval, client=client)
    post = check_output_guardrails(gen["text"], retrieval)

    return {
        "query": user_query,
        "text": post["text"],
        "picks": retrieval["picks"][:5],
        "source": gen["source"],
        "guardrail_triggered": post["guardrail_triggered"],
    }
