import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PROCESSED = ROOT / "data" / "processed"


def test_processed_files_exist_and_counts():
    titles = json.loads((PROCESSED / "titles_cleaned.json").read_text(encoding="utf-8"))
    watch = json.loads((PROCESSED / "where_to_watch_cleaned.json").read_text(encoding="utf-8"))
    data_dict = json.loads((PROCESSED / "data_dictionary.json").read_text(encoding="utf-8"))
    sources = json.loads((PROCESSED / "sources_and_credits.json").read_text(encoding="utf-8"))
    lookup = json.loads((PROCESSED / "titles_lookup.json").read_text(encoding="utf-8"))

    assert len(titles) == 3000
    assert len({t["title_id"] for t in titles}) == 3000
    assert len(watch) == 8886
    assert len(data_dict) == 46
    assert len(sources) == 5
    assert len(lookup) == 3000


def test_empty_certification_normalized_to_unknown():
    titles = json.loads((PROCESSED / "titles_cleaned.json").read_text(encoding="utf-8"))
    assert all(t["certification_in"] != "" and t["certification_in"] is not None for t in titles)
    unknown_count = sum(1 for t in titles if t["certification_in"] == "Unknown")
    assert unknown_count == 1226


def test_where_to_watch_region_and_platform_group():
    watch = json.loads((PROCESSED / "where_to_watch_cleaned.json").read_text(encoding="utf-8"))
    assert all(w["region"] == "IN" for w in watch)
    assert all(w["platform_group"] != "" for w in watch)
    assert all(w["as_of"] != "" for w in watch)


def test_lookup_join_integrity():
    lookup = json.loads((PROCESSED / "titles_lookup.json").read_text(encoding="utf-8"))
    total_joined_watch = sum(len(entry["where_to_watch"]) for entry in lookup.values())
    assert total_joined_watch == 8886
    assert all(isinstance(entry["free_to_watch"], bool) for entry in lookup.values())
    assert all(entry["search_text"] != "" for entry in lookup.values())
