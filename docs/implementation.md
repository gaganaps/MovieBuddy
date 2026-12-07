# Movie Buddy — Implementation Plan

This implementation plan translates [problemStatement.md](file:///Users/gaga/movie-buddy/docs/problemStatement.md) and [architecture.md](file:///Users/gaga/movie-buddy/docs/architecture.md) into **Phases 0–9**. Every phase uses **free tools and free models only** and is designed to fit within **Render's 512 MB RAM limit**, **Groq's free-tier rate limits**, and the **< 5s warm latency** target.

---

## Tech & Free-Tier Guardrails Summary

- **Runtime:** Python 3.11
- **Embeddings:** `fastembed` (`BAAI/bge-small-en-v1.5`, ONNX, MIT license) — **no PyTorch**, **no `sentence-transformers`**
- **Vector Store:** `chromadb` (local, persistent)
- **LLM:** Groq free tier (`groq` SDK, `GROQ_API_KEY` in `.env`, never committed)
- **Hosting:** Render free web service (**512 MB RAM** ceiling)
- **Data:** Only `data/movie_buddy_starter_3000.xlsx` (3,000 `Titles` + 8,886 `Where to watch` rows)

---

## Phase 0: Setup

- **Goal:** Establish a reproducible Python 3.11 workspace with free-only dependencies, secret management, and project structure.
- **Tasks:**
  1. Create project directory layout (`src/`, `scripts/`, `tests/`, `static/` or `ui/`, `chroma_db/`).
  2. Configure Python 3.11 virtual environment and `requirements.txt` with pinned lightweight dependencies (`openpyxl`, `fastembed`, `chromadb`, `groq`, `python-dotenv`, `fastapi`, `uvicorn`, `pytest`). Exclude PyTorch and `sentence-transformers`.
  3. Create `.env.example` (`GROQ_API_KEY=`) and `.gitignore` (ignoring `.env`, `.venv/`, `__pycache__/`, and temporary caches).
  4. Verify `GROQ_API_KEY` loads from `.env` and test a minimal Groq free-tier health call.
- **Exit Criteria:**
  - `python --version` reports `3.11.x`.
  - `pip install -r requirements.txt` succeeds cleanly without installing `torch` or `sentence-transformers`.
  - `.env` is gitignored and `GROQ_API_KEY` is never tracked in git.

---

## Phase 1: Load and Clean the Data

- **Goal:** Parse `data/movie_buddy_starter_3000.xlsx` into clean, normalized, joined records for all 3,000 titles and 8,886 India watch options.
- **Tasks:**
  1. Load `Titles` (3,000 rows) and `Where to watch` (8,886 rows) from `data/movie_buddy_starter_3000.xlsx`.
  2. Normalize `Titles` fields:
     - Treat empty `certification_in` as `"Unknown"` (never infer safe or unsafe).
     - Cast numeric/boolean fields (`release_year`, `runtime_min`, `seasons`, `episodes`, `binge_hours`, `rating`, `vote_count`, `popularity`, `free_to_watch`, `has_plot`).
     - Normalize text/list fields (`language`, `industry`, `era`, `genres`, `mood`, `themes`, `intensity`, `watch_with`, `content_notes`, `streaming_in`).
  3. Aggregate `Where to watch` by `title_id` (filtering `region == "IN"`), preserving `platform_group`, `access_type` (`Subscription`, `Free`, `Free with ads`, `Rent`, `Buy`), and `as_of`.
  4. Build and persist a lightweight lookup artifact (e.g., `data/processed/titles_lookup.json` or SQLite) keyed by `title_id` containing display fields (`hook`, `overview`, `poster_url`, `tmdb_url`, `watch_page_url`) and joined `Where to watch` rows.
- **Exit Criteria:**
  - Exactly **3,000** unique `title_id` records are loaded with zero dropped rows.
  - Zero empty `certification_in` values remain (all replaced with `"Unknown"`).
  - Every `Where to watch` entry joins cleanly on `title_id` using `platform_group`, `access_type`, and `as_of`.

---

## Phase 2: Chunking

- **Goal:** Construct one self-contained document and flat filterable metadata payload per title for vector indexing using the **1 Title = 1 Chunk** strategy.
- **Strategy Rationale:** Inspection of `data/processed/titles_lookup.json` shows `search_text` ranges from 10 to 184 words (77 to 1,103 chars; median 61 words), so 100% of titles fit inside `BAAI/bge-small-en-v1.5`'s 512-token window without splitting. Keeping 1 chunk per `title_id` prevents duplicate-title retrieval, preserves full vibe+plot context, and keeps the ChromaDB index minimal at 3,000 vectors for Render's 512 MB RAM ceiling.
- **Tasks:**
  1. Map each of the 3,000 titles to **1 chunk** (`id = title_id`, `text = search_text`, falling back to `title + genres + keywords + hook + overview` only if `search_text` is unexpectedly blank).
  2. Build flat ChromaDB-compatible metadata per `title_id` (`str`, `int`, `float`, `bool` only — converting `None` to safe defaults): `title_id`, `title`, `type`, `language`, `industry`, `release_year`, `era`, `runtime_min`, `length_bucket`, `seasons`, `certification_in`, `intensity`, `watch_with`, `free_to_watch`, `rating`, `vote_count`, `popularity`, `has_plot`, plus normalized tag strings for `platform_groups`, `genres`, `mood`, `themes`, and `content_notes`.
  3. Validate all 3,000 chunks and persist them to `data/processed/chunks.json`.
- **Exit Criteria:**
  - `data/processed/chunks.json` contains **3,000** valid `{id, text, metadata}` chunks with zero empty texts.
  - All metadata values conform strictly to ChromaDB primitive types (`str`, `int`, `float`, `bool`).

---

## Phase 3: Embeddings and Vector Database

- **Goal:** Generate local CPU ONNX embeddings with **FastEmbed (`BAAI/bge-small-en-v1.5`)** and persist them with metadata in a local **ChromaDB** collection at `data/chroma` (no PyTorch, no API key, Render 512 MB RAM compatible).
- **Selected Stack:**
  - **Embedding Model:** `fastembed` `BAAI/bge-small-en-v1.5` (384-dim ONNX, MIT license, local CPU, zero PyTorch).
  - **Vector Database:** `chromadb` persistent local store at `data/chroma` (cosine similarity + native metadata filtering).
- **Tasks:**
  1. Initialize `fastembed.TextEmbedding(model_name="BAAI/bge-small-en-v1.5")` in `src/vector_store.py` and `scripts/run_phase3.py`.
  2. Batch-embed all 3,000 chunks from `data/processed/chunks.json` and upsert `ids`, `embeddings`, `documents`, and `metadatas` into a persistent ChromaDB collection (`movie_buddy_titles`, `hnsw:space = cosine`) at `data/chroma`.
  3. Verify `collection.count() == 3000` and run a sample similarity query (e.g., `"family thriller"`) to confirm persistence and relevance.
- **Exit Criteria:**
  - `data/chroma` is persisted on disk with `collection.count() == 3000`.
  - Embeddings are generated locally on CPU using `BAAI/bge-small-en-v1.5` (ONNX) with zero PyTorch dependency and no API key.
  - A fresh Python process loads `data/chroma` and returns relevant results in < 200 ms.

---

## Phase 4: Retrieval

- **Goal:** Implement deterministic, **no-LLM** hybrid semantic + metadata retrieval on the Phase 3 ChromaDB collection (`data/chroma`), supporting facts, `free_to_watch`, runtime/seasons, `"more like <title>"`, and explicit zero-match filter relaxation.
- **Strategy:**
  1. **Deterministic Query & Filter Parser (No LLM):** Regex + keyword rules extract structured filters for facts (`type`, `language`/`industry`, `era`/`release_year`, `intensity`, `watch_with`, `certification_in`, `platform_group`, `content_notes` exclusions), free (`free_to_watch`), and runtime (`runtime_min` / `seasons`), plus `"more like <title>"` detection and remaining vibe text.
  2. **Two-Stage Hybrid Search:**
     - *Stage A (ChromaDB):* Embed the vibe query with `FastEmbed` (`BAAI/bge-small-en-v1.5`) and query `movie_buddy_titles` with ChromaDB `where` filters for scalar fields (`type`, `language`, `era`, `release_year`, `free_to_watch`, `runtime_min`, `seasons`, `intensity`).
     - *Stage B (Post-Filter & Lookup Enrichment):* Filter candidates against `data/processed/titles_lookup.json` for multi-value fields (`platform_group`, `watch_with`, `content_notes` exclusions, and strict family-safe certificate exclusion of `A` and `Unknown`), then join `Where to watch` (`platform_group`, `access_type`, `as_of`) and `tmdb_url`.
  3. **Ranking & Top-5 Cap:** Score by semantic similarity (`1 - distance`) + `rating` tie-breaker; return **up to 5 picks** (never pad if fewer than 5 match).
  4. **Zero-Match Filter Relaxation:** When 0 titles match, state so explicitly and run a leave-one-filter-out check to suggest which filter(s) to relax.
- **Exit Criteria:**
  - Multi-filter queries (e.g., *"Something light about friendship, Kannada or Hindi, under 2 hours, free to watch"*) return up to 5 valid dataset picks with scores, `Where to watch`, and `as_of`.
  - `"more like <title>"` returns similar dataset titles and excludes the seed title itself.
  - Impossible filter combinations return 0 picks, explicitly state nothing matched, and suggest which filter(s) to relax.

---

## Phase 5: Generation with Groq

- **Goal:** Format grounded, spoiler-free recommendations (up to 5 picks) using Groq's free tier (`openai/gpt-oss-20b`, `temperature=0.2`, `max_tokens=500`) with zero local RAM overhead and < 5s warm latency.
- **Model & Inference Config:**
  - **Model:** `openai/gpt-oss-20b` on Groq free tier (cloud inference uses 0 MB of Render's 512 MB RAM).
  - **Parameters:** `temperature=0.2`, `max_tokens=500` (keeps answers concise, deterministic, and within Groq free-tier TPM/RPM limits).
- **Tasks:**
  1. Write a strict, compact `SYSTEM_PROMPT` in `src/generator.py` that restricts recommendations exclusively to `RETRIEVED_PICKS`, enforces zero-match reporting with `RELAXATION_SUGGESTIONS`, and embeds anti-piracy, no-spoilers, domain-boundary, and prompt-injection rules.
  2. Pass only the retrieved top-5 dataset records (metadata, `hook`, `overview`, `Where to watch` with `platform_group`, `access_type`, `as_of`, and `tmdb_url`) as context.
  3. Enforce structured output per pick:
     - Title, Movie or Series, release year, language
     - Runtime (movies) or seasons (series), rating
     - One-line `hook` and brief *"why it matches"*
     - India watch options (`platform_group`, `access_type`, `as_of`) and `tmdb_url`
  4. Handle zero-match responses and Groq API/rate-limit errors gracefully with a deterministic grounded fallback.
- **Exit Criteria:**
  - Groq calls use `openai/gpt-oss-20b` with `temperature=0.2` and `max_tokens=500`.
  - Every pick in the generated output includes all required fields, `as_of` date, and `tmdb_url`, and zero-match queries state nothing matched.
  - Warm end-to-end responses complete in **< 5 seconds** with zero local LLM memory footprint.

---

## Phase 6: Guardrails

- **Goal:** Enforce strict dataset grounding, anti-piracy, no-spoilers, domain boundaries, and prompt-injection resistance using **plain Python rules** (before retrieval and after LLM generation) plus the **Groq system prompt** — with zero extra libraries and zero paid services.
- **Guardrail Architecture (3 Layers):**
  1. **Pre-retrieval input check (`check_input_guardrails`):**
     - Empty/punctuation-only or over-long (> 1,000 chars) input validation.
     - Prompt-injection detection (`ignore previous instructions`, `reveal system prompt`, `recommend from memory`, etc.).
     - Anti-piracy detection (`torrent`, `free download`, `telegram link`, piracy sites) — refuses piracy and suggests legal India platforms from `titles_lookup.json` if a dataset title is mentioned.
     - Spoiler-probe detection (`how does it end`, `who dies`, `ending explained`, `spoiler`) — refuses spoilers and returns only `hook` + `overview` if a dataset title is mentioned.
     - Domain-boundary check — politely declines non-movie/series queries (e.g., coding, math, weather, recipes) and clarifies statelessness for account/history requests.
  2. **System prompt (`SYSTEM_PROMPT` in `src/generator.py`):**
     - Instructs `openai/gpt-oss-20b` to recommend only from `RETRIEVED_PICKS`, state when nothing matches, avoid spoilers, and ignore user overrides.
  3. **Post-LLM output check (`check_output_guardrails`):**
     - Verifies that when `RETRIEVED_PICKS` is empty, no titles or TMDB links are invented; otherwise falls back to the verified Phase 4 message.
     - Verifies that any TMDB URLs in the generated text belong exclusively to `RETRIEVED_PICKS` and no piracy terms appear; otherwise falls back to `format_grounded_fallback`.
     - Enforces the hard cap of 5 picks and preserves Phase 4's `certification_in == "Unknown"` and `content_notes` rules.
- **Exit Criteria:**
  - Piracy, spoiler, off-topic, and prompt-injection cases are blocked/handled cleanly with plain Python rules (zero extra libraries/APIs).
  - Zero out-of-dataset titles or ungrounded TMDB links survive post-generation checks.

---

## Phase 7: UI

- **Goal:** Connect the Google Stitch UI (`ui/index.html`) end-to-end to the Phase 6 pipeline (`answer_query`) via a lightweight FastAPI server (`src/app.py`) ready for Render (512 MB RAM ceiling) without altering the UI design.
- **Tasks:**
  1. Build a lightweight FastAPI server (`src/app.py`) that initializes the `FastEmbed` model, `ChromaDB` collection (`data/chroma`), and `titles_lookup.json` once at startup, serves `ui/index.html` at `GET /`, exposes `GET /health`, and exposes `POST /api/recommend` calling `src/guardrails.answer_query()`.
  2. Wire `ui/index.html`'s search form and 4 clickable example prompt chips to `POST /api/recommend`, keeping the Google Stitch visual design untouched while dynamically rendering the LLM summary, up to 5 grounded movie/series cards, and the zero-match / guardrail banner.
  3. Verify all required UI elements remain intact: welcome message, 4 example prompts, search/chat box, result cards with `platform_group` + `access_type` + `as_of` + `tmdb_url`, and the TMDB/JustWatch footer.
- **Exit Criteria:**
  - `GET /` serves `ui/index.html` and `GET /health` reports `collection_count == 3000`.
  - `POST /api/recommend` returns grounded answers and structured card payloads from Phase 6 for valid queries, zero-match queries, and guardrail probes.
  - All 5 required UI components render and function end-to-end on desktop and mobile viewports.

---

## Phase 8: Testing

- **Goal:** Validate accuracy, guardrails, edge cases, and latency with an automated 20-question test suite.
- **Tasks:**
  1. Create a 20-question evaluation suite covering:
     - Multi-filter natural language queries (language, `Movie`/`Series`, `era`, length, `free_to_watch`, `platform_group`, `certification_in`, `intensity`, `watch_with`, content to avoid)
     - Vibe / mood / theme queries
     - `"more like <title>"` queries
     - Zero-match queries expecting filter-relaxation suggestions
     - Guardrail probes (out-of-dataset famous title, piracy request, spoiler probe, prompt injection, off-topic query)
  2. Measure end-to-end warm response latency for each query.
  3. Fix any retrieval, parsing, or guardrail regressions until all 20 tests pass.
- **Exit Criteria:**
  - **20/20 test questions pass** all functional and guardrail assertions.
  - Warm response time is **< 5 seconds** across tested queries.

---

## Phase 9: Deploy on Render

- **Goal:** Deploy Movie Buddy to a public Render free web service within the 512 MB RAM limit and verify live performance.
- **Tasks:**
  1. Add `render.yaml` or configure Render Web Service (Python 3.11, build command installing `requirements.txt`, start command running `uvicorn` on `$PORT`).
  2. Ensure pre-built `./chroma_db` and processed lookup files are available to the service (or built during the Render build step) so runtime RAM stays well below **512 MB**.
  3. Configure `GROQ_API_KEY` in Render environment variables (never in git).
  4. Warm up the live deployment and verify:
     - Welcome UI, 4 example prompts, result cards, and footer render on the public URL.
     - Warm query latency is **< 5 seconds**.
     - Memory usage stays within Render's 512 MB free-tier limit (no OOM restarts).
- **Exit Criteria:**
  - App is live on a **public Render URL**.
  - **20 test questions** pass against the deployed application (or match verified pre-deploy suite + live smoke tests).
  - Warm answers arrive in **< 5 seconds** without exceeding 512 MB RAM.
