# AIIN ("ARTIFICAL INTELLIGENCEI In") — Architecture & Engineering Guide

AIIN is a local-first, zero-cloud corporate intelligence desktop web application engineered with Swiss-inspired white-and-red minimalism. It turns any office workstation into a sovereign, cited knowledge assistant, document drafting studio, policy version tracker, visual SOP training studio, and embeddable intranet/website portal—all backed by local SQLite, ChromaDB, and offline inference via the `google-antigravity` SDK (`LiteRTAgentConfig`) with automatic local Ollama and deterministic grounded fallbacks.

---

## 1. Brand Identity & Design System

| Token | Value | Usage |
| :--- | :--- | :--- |
| Primary Canvas | `#FFFFFF` | Main workspace background, input surfaces, modal bodies |
| Secondary Surface | `#F9FAFB` | Soft alabaster cards, sidebar panels, subtle metadata strips |
| Hairline Border | `#E5E7EB` | Crisp 1px structural borders and Swiss grid dividers |
| Brand Accent | `#DC2626` | Deep Crimson Red CTAs, progress bar, active tabs, focus rings, portal mark |
| Accent Hover | `#B91C1C` | Interactive button hover and high-emphasis crimson states |
| Primary Text | `#111827` | Obsidian Charcoal headings, wordmark, strong tabular figures |
| Body Text | `#4B5563` | Slate Gray body copy, metadata labels, subtitles |
| Typography | `Plus Jakarta Sans`, `Inter`, system-ui | High-contrast corporate Swiss typography with zero external font dependency |

Brand vector assets:
- `frontend/assets/logo.svg` — Interlocking crimson/obsidian architectural portal mark ("AI Inside") + **AIIN** wordmark + `LOCAL INTELLIGENCE` subtitle.
- `frontend/assets/logo-mark.svg` — Standalone square portal icon mark for favicons, floating widget bubble, and avatars.

---

## 2. Project Directory Layout

```text
AIIN/
├── AGENTS.md                 # This architecture & engineering guide
├── requirements.txt          # Python dependencies
├── start_aiin.ps1            # One-click PowerShell launcher
├── backend/
│   ├── __init__.py
│   ├── config.py             # Paths, ports, LAN IP detection, offline model env vars
│   ├── database.py           # SQLite (aiin_history.db) schema, versioning, diffs & audit log
│   ├── parsers.py            # Offline parsers for PDF, DOCX, TXT/MD, CSV with page tracking
│   ├── rag_engine.py         # 100% offline ChromaDB vector store + hybrid lexical reranker
│   ├── llm_engine.py         # LiteRTAgentConfig -> Local Ollama -> Grounded Engine + strict citations
│   ├── license.py            # Offline Ed25519 license key verifier (FREE / STANDARD / PREMIUM)
│   ├── brain_io.py           # Portable .brain zip export/import (ChromaDB + SQLite + SKILL.md)
│   └── main.py               # FastAPI server, API routes, tier guards, HTML/widget serving
├── frontend/
│   ├── index.html            # Main AIIN Desktop Web Application (Ingest -> 4-Card Workspace -> Share)
│   ├── onboard.html          # Local LAN Staff Onboarding Chat (/onboard)
│   ├── portal.html           # Standalone Intranet/Public Knowledge & Media Portal (/portal)
│   ├── embed.html            # Embeddable Iframe Chat & Media Widget (/embed)
│   ├── assets/
│   │   ├── logo.svg
│   │   └── logo-mark.svg
│   ├── css/
│   │   └── aiin.css          # Complete offline Swiss-minimalist stylesheet
│   └── js/
│       ├── app.js            # Main application controller
│       └── embed.js          # 1-line floating Crimson Chat & Media Bubble loader script
├── skills/
│   └── SKILL.md              # Auto-updated corporate knowledge skill manifest
├── exports/                  # Exported portable .brain archives
├── data/                     # Local runtime state (aiin_history.db, chroma_db/, uploads/, license.key)
└── sample_docs/              # Ready-to-ingest sample corporate PDF, DOCX, TXT, and CSV files
```

---

## 3. Core Local Engine & Offline Grounding

### A. Inference Priority Chain (`backend/llm_engine.py`)
All inference executes strictly locally without outbound cloud API calls:
1. **`google-antigravity` SDK (`LiteRTAgentConfig`)**: When `google-antigravity` is installed and a local `.litertlm` checkpoint exists (`AIIN_LITERT_MODEL_PATH` or `~/.litert-lm/models/*.litertlm`), AIIN spawns `Agent(LiteRTAgentConfig(model_path=...))` locally.
2. **Local Ollama (`http://127.0.0.1:11434`)**: If no `.litertlm` checkpoint is present, AIIN checks `127.0.0.1:11434/api/tags` on loopback only and executes inference through the local Ollama daemon.
3. **Deterministic Grounded Local Engine**: If neither runtime is active yet, AIIN performs deterministic extractive & structured synthesis strictly over retrieved ChromaDB chunks so every module (Chat, Document Drafting, Starter Chips, Visual SOP Studio) remains 100% functional out-of-the-box offline.

### B. Offline Retrieval & Citation Enforcement (`backend/rag_engine.py`)
- Uses a persistent local **ChromaDB** collection (`data/chroma_db`) powered by a custom **100% offline deterministic embedding function** (`OfflineHybridEmbeddingFunction`) — preventing ChromaDB from attempting any external model download from HuggingFace or AWS S3.
- Combines vector similarity with lexical BM25-style phrase/keyword reranking to maximize precision on exact policy IDs, figures, and SOP steps.
- Every generated response is post-checked to enforce explicit inline `[Source: filename, Page X]` citation tags matching retrieved source chunks.

---

## 4. Offline Ed25519 Tiered Licensing (`backend/license.py`)

Licensing is cryptographically verified completely offline using **Ed25519** (`cryptography`):

| Tier | Unlocked Modules |
| :--- | :--- |
| `FREE` | Data Ingestion, Onboarding & Basic Chat (`/onboard`), Portable `.brain` Export/Import, Web & Media Share (`/portal`, `/embed`) |
| `STANDARD` | All `FREE` features + Writing & Documentation Assistant + History & Document Tracker (SQLite audit + diffs) |
| `PREMIUM` | All `STANDARD` features + Visual & Video Bot Studio (Step-by-step slides, voiceover scripts, local avatar trainer preview) |

Administrators can upload a signed `.key` file via the top-right **License Activation** modal, generate signed verification keys for testing, or enable the **Demo Unlock All Tiers** switch.

---

## 5. Portable `.brain` Archive Specification (`backend/brain_io.py`)

Exporting a trained AIIN instance produces `exports/aiin_brain_<timestamp>.brain` (standard ZIP container):
- `brain_manifest.json` — Export timestamp, AIIN schema version, document count, SHA-256 checksums.
- `aiin_history.db` — Consistent SQLite backup snapshot (documents, diffs, generated docs, chat logs, starter prompts, studio decks, audit events).
- `chroma_db/**` — Complete persistent ChromaDB vector index.
- `skills/SKILL.md` — Agent skill manifest and knowledge inventory.
- `uploads/**` — Approved original office documents for portal downloads.

Importing a `.brain` file safely validates all archive paths against traversal, swaps in the restored databases, rebinds ChromaDB & SQLite handles, and transitions directly to the workspace.

---

## 6. HTTP & API Endpoints

| Route | Method | Description |
| :--- | :--- | :--- |
| `/` | `GET` | Main AIIN Desktop Web Application |
| `/onboard` | `GET` | Shareable Local LAN Onboarding Chat (`http://<local-ip>:8080/onboard`) |
| `/portal` | `GET` | Standalone Public/Intranet Knowledge & Media Portal |
| `/embed` | `GET` | Embeddable Iframe Chat & Media Widget |
| `/embed.js` | `GET` | 1-line floating bottom-right Crimson Chat & Media Bubble loader |
| `/api/status` | `GET` | System status, local LAN IP, active offline engine, document counts, license tier |
| `/api/ingest` | `POST` | Multipart file upload -> SQLite versioning/diff -> ChromaDB indexing -> 6 starter chips |
| `/api/ingest-samples` | `POST` | Ingest built-in corporate sample archive (PDF, DOCX, TXT, CSV) for instant testing |
| `/api/chat` | `POST` | Cited grounded chat (workspace / onboard / portal / embed) |
| `/api/write` | `POST` | `[STANDARD]` Generate Official Letter, Internal Memo, Policy Summary, or SOP |
| `/api/history` | `GET` | `[STANDARD]` Searchable SQLite chronological audit timeline, documents, diffs, drafts |
| `/api/studio/generate` | `POST` | `[PREMIUM]` Convert uploaded SOP/doc into visual slides, voiceover script & avatar cues |
| `/api/studio/projects` | `GET` | List generated Visual & Video Bot Studio decks |
| `/api/studio/projects/{id}/publish` | `POST` | Toggle publishing a studio visual guide to `/portal` and `/embed` |
| `/api/documents/{id}/publish` | `POST` | Toggle publishing a document for download on `/portal` |
| `/api/documents/{id}/download` | `GET` | Download an approved uploaded office document |
| `/api/license` | `GET` | Inspect current Ed25519 license state and unlocked capabilities |
| `/api/license/upload` | `POST` | Upload and verify an offline Ed25519 `.key` file |
| `/api/license/demo-toggle` | `POST` | Toggle "Demo Unlock All Tiers" for admin evaluation |
| `/api/license/generate-sample` | `POST` | Download a cryptographically signed Ed25519 sample `.key` file for testing |
| `/api/export-brain` | `GET/POST` | Bundle ChromaDB + SQLite + `SKILL.md` into downloadable `.brain` zip archive |
| `/api/import-brain` | `POST` | Restore a portable `.brain` zip archive across workstations |

---

## 7. AIIN Clinical (Isolated MedGemma Open-Source Edition)

AIIN ships a completely isolated clinical product at `/clinical` (`backend/clinical_engine.py`, `frontend/clinical.html`):
- **Dedicated Isolated Storage:** `data/aiin_clinical.db`, `data/chroma_clinical/`, `data/clinical_uploads/`, and `skills/SKILL_CLINICAL.md` (zero crossover with corporate AIIN documents).
- **MedGemma Open-Source Runtime Priority:**
  1. Self-hosted OpenAI-compatible vLLM / llama.cpp / TGI endpoint (`AIIN_MEDGEMMA_API_URL`, supporting `google/medgemma-4b-it` and `google/medgemma-27b-text-it`)
  2. `google-antigravity` SDK `LiteRTAgentConfig` with local MedGemma `.litertlm` checkpoint (`AIIN_MEDGEMMA_LITERT_PATH`)
  3. Local Ollama MedGemma (`ollama run alibayram/medgemma:4b`)
  4. Deterministic Clinical Grounded Synthesis fallback with strict `[Clinical Source: filename, Page X]` inline citations.
- **Clinical Workflows:** Clinical Guideline Q&A, Triage & Red-Flag Review, Lab & Renal Dosing Check, SOAP Note Drafting, and Plain-Language Patient Discharge Instructions.

---

## 8. Public Sharing Assets & Social Media Toolkit (`/social-toolkit`)

Built into `backend/social_toolkit.py` and `frontend/social.html`:
- **Instagram Creatives:** 1:1 Launch Square (`1080×1080`), 4-Slide Portrait Carousel (`1080×1350`), and Vertical Story/Reel Cover (`1080×1920`).
- **LinkedIn & OpenGraph Creatives:** AIIN & AIIN Clinical Link Share / `og:image` Cards (`1200×627`), Company Page Banner (`1584×396`), and Square Architecture Infographic (`1200×1200`).
- **Export:** 1-click full-resolution PNG export in browser, raw SVG downloads, ready-to-publish LinkedIn/Instagram copywriting decks, and complete ZIP bundle (`/api/social-kit/download`).

---

## 9. Going Live & Quick Start

See `DEPLOY_LIVE.md` for Docker (`Dockerfile`, `docker-compose.yml`), Render (`render.yaml`), Fly.io (`fly.toml`), and instant HTTPS tunnel instructions.

```powershell
# From C:\Users\symab mehmood\OneDrive\Attachments\AIIN
.\.venv\Scripts\python.exe -m uvicorn backend.main:app --host 0.0.0.0 --port 8080
```
Then open `http://127.0.0.1:8080/` (AIIN Corporate), `http://127.0.0.1:8080/clinical` (AIIN Clinical · MedGemma), `http://127.0.0.1:8080/portal`, and `http://127.0.0.1:8080/social-toolkit`.
