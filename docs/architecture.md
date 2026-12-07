# Movie Buddy — System Architecture

This document describes the architecture for **Movie Buddy**, derived from [problemStatement.md](file:///Users/gaga/movie-buddy/docs/problemStatement.md). The system is split into two distinct pipelines:

1. **Offline Ingestion Pipeline** — Reads the fixed 3,000-title Excel workbook, cleans and joins metadata, generates ONNX embeddings, and persists the vector index locally.
2. **Online Retrieval & Generation Pipeline** — Handles user queries at runtime with guardrails, hybrid metadata + semantic retrieval, filter relaxation, and grounded Groq LLM generation within Render's 512 MB RAM and < 5s warm latency limits.

---

## High-Level System Overview

```mermaid
flowchart LR
    subgraph Offline["Offline Ingestion (Build / Local)"]
        XLSX["Excel Workbook<br/>data/movie_buddy_starter_3000.xlsx"] --> Clean["Clean & Join<br/>Titles + Where to watch"]
        Clean --> EmbedOff["FastEmbed ONNX<br/>BAAI/bge-small-en-v1.5"]
        EmbedOff --> ChromaPersist["Persistent ChromaDB<br/>+ Title Lookup Store"]
    end

    subgraph Online["Online Retrieval (Render Free Tier)"]
        User["User Chat UI<br/>Welcome, 4 Prompts, Cards"] --> GuardIn["Input Guardrails<br/>Anti-Piracy, Domain, Injection"]
        GuardIn --> QueryParse["Query & Filter Parser<br/>Vibe + Structured Filters"]
        QueryParse --> EmbedOn["FastEmbed ONNX<br/>Query Embedding"]
        EmbedOn --> ChromaRead["ChromaDB Query<br/>Metadata Filter + Vector Search"]
        ChromaPersist -.->|"Mounted / Bundled<br/>Read-Only Index"| ChromaRead
        ChromaRead -->|"0 Matches"| Relax["Filter Relaxation<br/>Suggest Relaxed Filters"]
        ChromaRead -->|"Up to 5 Picks"| Groq["Groq Free Tier LLM<br/>Grounded Response"]
        Groq --> GuardOut["Output Guardrails<br/>Dataset Check, No Spoilers"]
        GuardOut --> User
        Relax --> User
    end
```

---

## 1. Offline Ingestion Pipeline

The offline pipeline runs before deployment (or during build) so the web service starts with a pre-built, persistent vector database and does not waste runtime RAM or startup time re-embedding 3,000 titles.

```mermaid
flowchart TD
    A["Load Workbook<br/>data/movie_buddy_starter_3000.xlsx"] --> B["Read Titles Sheet<br/>3,000 rows, join key: title_id"]
    A --> C["Read Where to watch Sheet<br/>8,886 rows, region: IN"]

    B --> D["Clean Titles Data<br/>Empty certification_in -> Unknown<br/>Normalize types, years, booleans"]
    C --> E["Aggregate Watch Options by title_id<br/>Use platform_group, access_type, as_of"]

    D --> F["Join on title_id<br/>Attach IN streaming & free_to_watch flags"]
    E --> F

    F --> G["Build 1 Document per Title<br/>Document text: search_text<br/>Flat metadata for ChromaDB filters"]
    F --> H["Build Title & Watch Lookup<br/>hook, overview, tmdb_url, poster_url,<br/>and full Where to watch list"]

    G --> I["Generate Embeddings<br/>FastEmbed BAAI/bge-small-en-v1.5<br/>ONNX Runtime, no PyTorch"]
    I --> J["Persist to Local ChromaDB<br/>3,000 vectors + metadata"]
    H --> K["Persist Lightweight Lookup<br/>JSON / SQLite keyed by title_id"]
```

### Offline Steps & Design Decisions

1. **Single-Document-Per-Title Chunking:**
   - Each row in `Titles` already contains `search_text`, which combines the title, release year, language, genres, keywords, `hook`, and `overview`.
   - Because `search_text` is concise and self-contained, each title maps to **1 vector document** (3,000 documents total), avoiding cross-chunk fragmentation.
2. **Data Cleaning Rules:**
   - **`certification_in`:** Empty values are explicitly normalized to `"Unknown"` (never inferred as safe or unsafe).
   - **`platform_group`:** `Where to watch` rows are grouped by `title_id` using `platform_group` (e.g., `Netflix`, `Amazon Prime Video`, `JioHotstar`, `Prime Video add on`) alongside `access_type` (`Subscription`, `Free`, `Free with ads`, `Rent`, `Buy`) and `as_of`.
   - **`has_plot`:** Flagged for quality checks when TMDB lacks an English plot.
3. **Lightweight Storage Split:**
   - **ChromaDB** stores the `BAAI/bge-small-en-v1.5` embedding, `title_id`, and flat filterable metadata (`type`, `language`, `industry`, `release_year`, `era`, `runtime_min`, `length_bucket`, `seasons`, `certification_in`, `intensity`, `watch_with`, `free_to_watch`, `rating`, `popularity`, etc.).
   - **Title & Watch Lookup** (e.g., an indexed JSON or SQLite store) holds display fields (`hook`, `overview`, `poster_url`, `tmdb_url`, `watch_page_url`) and the full array of `Where to watch` entries (`platform_group`, `access_type`, `as_of`) for each `title_id`.

---

## 2. Online Retrieval & Generation Pipeline

The online pipeline processes each user chat message in **under 5 seconds (warm)** while keeping memory under **512 MB** on Render's free web service.

```mermaid
flowchart TD
    U["User Prompt from Chat UI"] --> G1{"Input Guardrails<br/>Prompt Injection?<br/>Off-Topic?<br/>Piracy Request?"}

    G1 -->|"Piracy"| R_Piracy["Refuse Piracy<br/>Suggest Legal India Platforms<br/>if Title is in Dataset"]
    G1 -->|"Off-Topic"| R_Off["Polite Domain Refusal<br/>Movies & Series Only"]
    G1 -->|"Injection"| R_Inj["Ignore Override Attempt<br/>Proceed Safely or Decline"]

    G1 -->|"Valid Query"| QP["Query & Filter Extraction<br/>Groq LLM / Structured Parser"]

    QP --> M{"More Like Title<br/>Request?"}
    M -->|"Yes"| LookupRef["Find Reference title_id<br/>Fetch its search_text / vector<br/>Exclude reference title_id"]
    M -->|"No"| EmbedQ["Embed Vibe Query<br/>FastEmbed BAAI/bge-small-en-v1.5"]

    LookupRef --> Search["ChromaDB Hybrid Search<br/>Cosine Similarity + Metadata Filters<br/>language, type, era, length, platform_group,<br/>free_to_watch, cert, intensity, watch_with, avoid"]
    EmbedQ --> Search

    Search --> Count{"Matches > 0?"}
    Count -->|"No"| Relax["Filter Relaxation<br/>Identify Blocking Filter<br/>Suggest What to Relax"]
    Count -->|"Yes"| Rank["Rank & Enrich Top 5<br/>Join Where to watch + as_of<br/>Check content_notes exclusions"]

    Rank --> Gen["Groq Free Tier Generation<br/>Generate 'why it matches' + Format Picks<br/>Strictly Grounded in Context"]
    Gen --> G2["Output Guardrails<br/>Verify all title_ids in Dataset<br/>No Spoilers: hook + overview only<br/>Verify tmdb_url & as_of present"]
    G2 --> UI["Render Result Cards +<br/>TMDB / JustWatch Footer"]
```

### Online Steps & Design Decisions

1. **Input Guardrails (Pre-Retrieval):**
   - **Prompt-injection defense:** User instructions attempting to override system rules or leak prompts are ignored.
   - **Domain boundary:** Non-movie/series queries are politely declined.
   - **Anti-piracy:** Requests for torrents, downloads, or free links to paid titles are refused; if the title exists in the dataset, legal platforms from `Where to watch` are suggested instead.
2. **Query & Filter Understanding:**
   - Extracts structured filters matching the `Data dictionary`: `type`, `language`/`industry`, `era`/`release_year`, `runtime_min`/`length_bucket`/`seasons`, `platform_group`, `free_to_watch`, `certification_in`, `intensity`, `watch_with`, and `content_notes` exclusions.
   - Handles `"more like <title>"` by locating the reference title in the dataset and querying ChromaDB with its embedding/vibe while excluding the reference `title_id` from results.
3. **Hybrid Retrieval & Filter Relaxation:**
   - Combines ChromaDB metadata filtering with `BAAI/bge-small-en-v1.5` semantic similarity.
   - Because ChromaDB metadata filters are flat, multi-value fields (like `platform_group` or `content_notes` exclusions) are either stored as searchable metadata tags or verified in a fast post-filter pass over top-K vector candidates.
   - If **0 titles** match all constraints, the retriever progressively tests which filter caused the empty set and suggests specific relaxations (e.g., relaxing `free_to_watch`, `platform_group`, or `era`) without ever recommending titles outside the 3,000-title dataset.
4. **Grounded Generation & Output Guardrails:**
   - **Groq free tier** receives only the retrieved dataset records (up to 5 picks) and generates the conversational response and *"why it matches"* explanation.
   - Every pick includes: `title`, `type`, `release_year`, `language`, `runtime_min` (or `seasons`), `rating`, `hook`, *"why it matches"*, India `Where to watch` (`platform_group`, `access_type`, `as_of`), and `tmdb_url`.
   - Post-generation checks ensure no external titles, invented ratings/platforms, or plot spoilers appear.

---

## 3. UI & Attribution Architecture

- **Frontend Components:**
  - Welcome message introducing Movie Buddy's vibe-based India search
  - **4 clickable example prompts**
  - Chat input box
  - **Result cards** displaying each pick's metadata, legal India watch badges (`platform_group` + `access_type` + `as_of`), and `tmdb_url`
  - **Required Footer:**
    > `This product uses the TMDB API but is not endorsed or certified by TMDB. Streaming availability by JustWatch.`

---

## 4. Free-Tier Deployment & Resource Budget

| Component | Technology | Constraint / Rationale |
| :--- | :--- | :--- |
| **Runtime** | Python 3.11 | Required by project constraints |
| **Embeddings** | FastEmbed (`BAAI/bge-small-en-v1.5`, ONNX) | Lightweight ONNX inference; no PyTorch or `sentence-transformers` |
| **Vector DB** | ChromaDB (local persistent) | Zero external DB hosting cost; fast local reads |
| **LLM** | Groq Free Tier | Offloads LLM compute from Render's 512 MB RAM; fast token generation (< 5s warm) |
| **Hosting** | Render Free Web Service | 512 MB RAM ceiling; offline ingestion avoids build/runtime OOM |
| **Secrets & Privacy** | `.env` (gitignored) | `GROQ_API_KEY` never committed; no user accounts, logins, or watch history |
