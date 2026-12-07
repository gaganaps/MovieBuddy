"""Phase 1: Load and clean all sheets from data/movie_buddy_starter_3000.xlsx."""

from __future__ import annotations

import json
import logging
from datetime import date, datetime
from pathlib import Path
from typing import Any

import openpyxl

logger = logging.getLogger(__name__)

INT_COLUMNS = {"release_year", "runtime_min", "seasons", "episodes", "vote_count"}
FLOAT_COLUMNS = {"binge_hours", "rating", "popularity"}
BOOL_COLUMNS = {"free_to_watch", "has_plot"}
COMMA_LIST_COLUMNS = {
    "genres",
    "keywords",
    "mood",
    "themes",
    "watch_with",
    "content_notes",
    "streaming_in",
    "top_cast",
    "director_or_creator",
}


def _to_clean_str(value: Any) -> str:
    """Convert cell value to a stripped string, handling dates and None."""
    if value is None:
        return ""
    if isinstance(value, (datetime, date)):
        return value.strftime("%Y-%m-%d")
    return str(value).strip()


def _to_int(value: Any) -> int | None:
    """Convert numeric cell value to int, returning None when empty."""
    if value is None or str(value).strip() == "":
        return None
    return int(round(float(value)))


def _to_float(value: Any) -> float | None:
    """Convert numeric cell value to float, returning None when empty."""
    if value is None or str(value).strip() == "":
        return None
    return float(value)


def _to_bool(value: Any) -> bool:
    """Convert Excel boolean or 0/1/TRUE/FALSE string to Python bool."""
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return bool(value)
    text = str(value).strip().lower()
    return text in {"true", "1", "yes"}


def _normalize_csv_text(value: Any) -> str:
    """Normalize comma-separated items by trimming whitespace around each item."""
    raw = _to_clean_str(value)
    if not raw:
        return ""
    parts = [part.strip() for part in raw.split(",") if part.strip()]
    return ", ".join(parts)


def _read_sheet_dicts(workbook: openpyxl.Workbook, sheet_name: str) -> list[dict[str, Any]]:
    """Read an Excel worksheet into a list of dicts, skipping blank rows."""
    ws = workbook[sheet_name]
    rows_iter = ws.iter_rows(values_only=True)
    header_row = next(rows_iter, None)
    if not header_row:
        return []
    headers = [_to_clean_str(h) for h in header_row]

    records: list[dict[str, Any]] = []
    for row in rows_iter:
        if not any(cell is not None and str(cell).strip() != "" for cell in row):
            continue
        record = {}
        for idx, col_name in enumerate(headers):
            if not col_name:
                continue
            record[col_name] = row[idx] if idx < len(row) else None
        records.append(record)
    return records


def clean_title_row(row: dict[str, Any]) -> dict[str, Any]:
    """Clean and type-normalize a single row from the Titles sheet."""
    cleaned: dict[str, Any] = {}
    for key, value in row.items():
        if key in INT_COLUMNS:
            cleaned[key] = _to_int(value)
        elif key in FLOAT_COLUMNS:
            cleaned[key] = _to_float(value)
        elif key in BOOL_COLUMNS:
            cleaned[key] = _to_bool(value)
        elif key in COMMA_LIST_COLUMNS:
            cleaned[key] = _normalize_csv_text(value)
        else:
            cleaned[key] = _to_clean_str(value)

    # Data dictionary rule: empty certificate means Unknown, never safe or unsafe.
    if not cleaned.get("certification_in"):
        cleaned["certification_in"] = "Unknown"

    # Fallback search_text if unexpectedly blank.
    if not cleaned.get("search_text"):
        parts = [
            cleaned.get("title", ""),
            f"({cleaned['release_year']})" if cleaned.get("release_year") else "",
            cleaned.get("language", ""),
            cleaned.get("genres", ""),
            cleaned.get("keywords", ""),
            cleaned.get("hook", ""),
            cleaned.get("overview", ""),
        ]
        cleaned["search_text"] = " ".join(p for p in parts if p).strip()

    return cleaned


def clean_where_to_watch_rows(
    rows: list[dict[str, Any]],
    valid_title_ids: set[str],
    title_data_as_of: dict[str, str],
) -> list[dict[str, Any]]:
    """Clean Where to watch rows, enforce region IN, and drop orphan title_ids."""
    cleaned_rows: list[dict[str, Any]] = []
    for row in rows:
        title_id = _to_clean_str(row.get("title_id"))
        if not title_id or title_id not in valid_title_ids:
            logger.warning("Skipping orphan Where to watch row for title_id=%r", title_id)
            continue

        region = _to_clean_str(row.get("region")).upper() or "IN"
        if region != "IN":
            continue

        platform = _to_clean_str(row.get("platform"))
        platform_group = _to_clean_str(row.get("platform_group")) or platform
        as_of = _to_clean_str(row.get("as_of")) or title_data_as_of.get(title_id, "Unknown date")

        cleaned_rows.append(
            {
                "title_id": title_id,
                "title": _to_clean_str(row.get("title")),
                "platform": platform,
                "platform_group": platform_group,
                "access_type": _to_clean_str(row.get("access_type")),
                "region": region,
                "as_of": as_of,
            }
        )
    return cleaned_rows


def clean_generic_rows(rows: list[dict[str, Any]]) -> list[dict[str, str]]:
    """Clean string-only reference sheets (Data dictionary, Sources and credits)."""
    return [{k: _to_clean_str(v) for k, v in row.items()} for row in rows]


def build_titles_lookup(
    titles: list[dict[str, Any]],
    watch_rows: list[dict[str, Any]],
) -> dict[str, dict[str, Any]]:
    """Join cleaned Titles and Where to watch rows by title_id."""
    watch_by_id: dict[str, list[dict[str, str]]] = {}
    for w in watch_rows:
        watch_by_id.setdefault(w["title_id"], []).append(
            {
                "platform": w["platform"],
                "platform_group": w["platform_group"],
                "access_type": w["access_type"],
                "region": w["region"],
                "as_of": w["as_of"],
            }
        )

    lookup: dict[str, dict[str, Any]] = {}
    for title in titles:
        tid = title["title_id"]
        watch_options = watch_by_id.get(tid, [])
        platform_groups = sorted({w["platform_group"] for w in watch_options if w["platform_group"]})
        entry = dict(title)
        entry["where_to_watch"] = watch_options
        entry["platform_groups"] = platform_groups
        lookup[tid] = entry
    return lookup


def run_phase1(xlsx_path: Path, output_dir: Path) -> dict[str, Any]:
    """Load all 4 Excel sheets, clean them, and persist JSON artifacts to output_dir."""
    output_dir.mkdir(parents=True, exist_ok=True)
    wb = openpyxl.load_workbook(xlsx_path, read_only=True, data_only=True)
    try:
        raw_titles = _read_sheet_dicts(wb, "Titles")
        raw_watch = _read_sheet_dicts(wb, "Where to watch")
        raw_dict = _read_sheet_dicts(wb, "Data dictionary")
        raw_sources = _read_sheet_dicts(wb, "Sources and credits")
    finally:
        wb.close()

    titles_cleaned = [clean_title_row(r) for r in raw_titles]
    valid_ids = {t["title_id"] for t in titles_cleaned}
    title_dates = {t["title_id"]: t.get("data_as_of", "") for t in titles_cleaned}

    watch_cleaned = clean_where_to_watch_rows(raw_watch, valid_ids, title_dates)
    data_dictionary = clean_generic_rows(raw_dict)
    sources_and_credits = clean_generic_rows(raw_sources)
    titles_lookup = build_titles_lookup(titles_cleaned, watch_cleaned)

    artifacts = {
        "titles_cleaned.json": titles_cleaned,
        "where_to_watch_cleaned.json": watch_cleaned,
        "data_dictionary.json": data_dictionary,
        "sources_and_credits.json": sources_and_credits,
        "titles_lookup.json": titles_lookup,
    }
    for filename, payload in artifacts.items():
        (output_dir / filename).write_text(
            json.dumps(payload, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    return {
        "titles_count": len(titles_cleaned),
        "where_to_watch_count": len(watch_cleaned),
        "data_dictionary_count": len(data_dictionary),
        "sources_and_credits_count": len(sources_and_credits),
        "titles_lookup_count": len(titles_lookup),
        "output_dir": str(output_dir),
    }
