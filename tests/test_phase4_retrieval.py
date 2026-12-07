from pathlib import Path

from src.retriever import retrieve

ROOT = Path(__file__).resolve().parent.parent
CHROMA_DIR = ROOT / "data" / "chroma"
LOOKUP_PATH = ROOT / "data" / "processed" / "titles_lookup.json"


def test_multifilter_query_respects_facts_free_and_runtime():
    res = retrieve(
        "Something light about friendship, Kannada or Hindi, under 2 hours, free to watch",
        CHROMA_DIR,
        LOOKUP_PATH,
        top_k=5,
    )
    assert len(res["picks"]) > 0
    assert len(res["picks"]) <= 5
    for pick in res["picks"]:
        e = pick["entry"]
        assert e["language"] in {"Kannada", "Hindi"}
        assert e["intensity"] == "Light"
        assert e["free_to_watch"] is True
        assert 0 < e["runtime_min"] <= 120


def test_family_friendly_thriller_excludes_adults_and_unknown():
    res = retrieve("Family friendly thriller movie", CHROMA_DIR, LOOKUP_PATH, top_k=5)
    assert len(res["picks"]) > 0
    for pick in res["picks"]:
        e = pick["entry"]
        assert e["type"] == "Movie"
        assert e["certification_in"] not in {"A", "Unknown"}
        assert "Family" in e["watch_with"]


def test_more_like_excludes_seed_title():
    res = retrieve("More like Iron Man", CHROMA_DIR, LOOKUP_PATH, top_k=5)
    assert len(res["picks"]) == 5
    returned_ids = {p["title_id"] for p in res["picks"]}
    assert "m_1726" not in returned_ids


def test_zero_match_returns_relaxation_suggestions():
    res = retrieve(
        "Kannada horror series from 1980s free to watch on Netflix",
        CHROMA_DIR,
        LOOKUP_PATH,
        top_k=5,
    )
    assert res["picks"] == []
    assert "Nothing in the 3,000-title dataset matches" in res["message"]
    assert len(res["relaxation_suggestions"]) > 0
