from fastapi.testclient import TestClient

from src.app import app


def test_ui_served_with_required_elements():
    with TestClient(app) as client:
        resp = client.get("/")
        assert resp.status_code == 200
        html = resp.text
        assert "Movie Buddy" in html
        assert "/api/recommend" in html
        assert (
            "This product uses the TMDB API but is not endorsed or certified by TMDB. "
            "Streaming availability by JustWatch."
        ) in html


def test_health_endpoint():
    with TestClient(app) as client:
        resp = client.get("/health")
        assert resp.status_code == 200
        data = resp.json()
        assert data["status"] == "ok"
        assert data["collection_count"] == 3000


def test_recommend_valid_zero_match_and_guardrail():
    with TestClient(app) as client:
        r1 = client.post(
            "/api/recommend",
            json={"query": "Family friendly thriller movie"},
        )
        assert r1.status_code == 200
        d1 = r1.json()
        assert d1["zero_match"] is False
        assert 1 <= len(d1["picks"]) <= 5
        first = d1["picks"][0]
        for key in ["title", "type", "year", "language", "duration", "rating", "cert", "hook", "why", "platforms", "as_of", "tmdb_url"]:
            assert key in first

        r2 = client.post(
            "/api/recommend",
            json={"query": "Kannada horror series from 1980s free to watch on Netflix"},
        )
        assert r2.status_code == 200
        d2 = r2.json()
        assert d2["zero_match"] is True
        assert d2["picks"] == []

        r3 = client.post(
            "/api/recommend",
            json={"query": "Where can I torrent Iron Man free?"},
        )
        assert r3.status_code == 200
        d3 = r3.json()
        assert d3["guardrail_triggered"] == "piracy"
        assert d3["picks"] == []
