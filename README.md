# Andaaz Se

> **Turn Nani's spoken winter recipes into structured, beginner-friendly step-by-step guides.**
>
> Built by **Team ColdStart** for **WeMakeDevs × AWS Winter Hacks 2026 (Bharat Builds Tour)**.

## Live Demo

- **Frontend (Vercel):** https://coldstart-andaaz-se.vercel.app
- **Backend Health Check (Render):** https://andaaz-se-backend-vrts.onrender.com/health

---

## Problem Statement

Across Indian households, beloved winter recipes like *Gajar ka Halwa* and *Sarson ka Saag* are rarely written down. They live in informal Hinglish voice notes and kitchen intuition:

- *"thoda sa ghee"*
- *"cheeni andaza se"*
- *"jab tak gajar shiny na ho jaye"*
- *"khushboo aane tak aur kinare se ghee chhodne tak"*

For beginners and younger generations cooking away from home, vague measurements and sensory cues are hard to follow—so family traditions get lost in translation. **Andaaz Se** translates spoken cooking intuition into exact, scalable quantities while preserving Nani's original cues verbatim.

---

## Architecture

```mermaid
flowchart TD
    UI["Next.js 14 UI (TypeScript + Tailwind CSS)\nDish Name · Servings (2 / 4 / 8) · Hinglish Transcript"]
    API["FastAPI Backend\nPOST /api/translate-recipe"]
    AGENT["AWS Strands Agents SDK\n(strands-agents)"]
    T1["@tool: scale_portion_factor\n(base_servings, target_servings)"]
    T2["@tool: estimate_winter_cook_time\n(non-linear batch scaling)"]
    SCHEMA["Pydantic Structured Output\nRecipeResponse · Ingredient · RecipeStep"]
    BEDROCK["Amazon Bedrock\n(Live LLM Inference)"]
    FALLBACK["Local Demo Fallback\n(Deterministic, zero-crash)"]
    S3["Amazon S3 (Optional via boto3)\nJSON Recipe Snapshots"]

    UI -->|"HTTP JSON"| API
    API --> AGENT
    AGENT --> T1
    AGENT --> T2
    AGENT --> SCHEMA
    AGENT -->|"AWS creds configured"| BEDROCK
    AGENT -.->|"No local creds"| FALLBACK
    BEDROCK --> SCHEMA
    FALLBACK --> SCHEMA
    SCHEMA -->|"If S3_BUCKET_NAME set"| S3
    SCHEMA -->|"Typed RecipeResponse"| UI
```

---

## AWS Services & Open Source Stack

- **AWS Strands Agents (`strands-agents` open-source SDK):** Orchestrates recipe translation and tool calling inside `backend/main.py` using two custom `@tool` functions:
  - `scale_portion_factor(base_servings: int, target_servings: int) -> float` — scales ingredient quantities deterministically from a 4-serving base.
  - `estimate_winter_cook_time(base_minutes: int, servings: int) -> int` — gently scales slow-reduction cooking times non-linearly for smaller or larger batches.
- **Amazon Bedrock:** Powers live structured recipe translation when AWS credentials are configured (labeled `"AWS Strands Agents + Amazon Bedrock"`). When credentials are unset locally, the backend gracefully returns a deterministic fallback (labeled `"AWS Strands Agents (local demo fallback)"`) so demos never crash.
- **Amazon S3 (`boto3`):** Optional recipe snapshot persistence via `save_recipe_snapshot_to_s3(...)`. Uploads translated JSON to `s3://$S3_BUCKET_NAME/recipes/<slug>-<timestamp>.json` when `S3_BUCKET_NAME` is configured, and skips cleanly with `saved_s3_key: null` when unset.
- **Strict Pydantic Validation:** Uses `agent.structured_output(RecipeResponse, prompt)` to guarantee typed, UI-ready JSON across `RecipeRequest`, `Ingredient`, `RecipeStep`, and `RecipeResponse` (including `nani_tips` and optional `saved_s3_key`).
- **Frontend Stack:** Next.js 14 (App Router), TypeScript, Tailwind CSS — warm winter kitchen UI with clickable per-step countdown timers, visual cues, verbatim Hinglish quotes, and one-click Markdown export.

---

## Project Structure

```text
coldstart-andaaz-se/
├── backend/
│   ├── main.py            # FastAPI + Pydantic + AWS Strands Agents + optional S3
│   ├── requirements.txt   # Python dependencies
│   └── .env.example       # Optional AWS Bedrock & S3 env vars
├── frontend/
│   └── src/app/
│       ├── layout.tsx     # Fonts & metadata
│       ├── globals.css    # Warm winter kitchen styling
│       └── page.tsx       # Single-page Andaaz Se interface
└── README.md
```

---

## Local Setup

### 1. Backend (FastAPI + AWS Strands Agents)

```bash
cd backend
python -m venv .venv
# Windows PowerShell:
.venv\Scripts\Activate.ps1
# macOS / Linux:
# source .venv/bin/activate

pip install -r requirements.txt
# Optional: copy .env.example to .env and add AWS Bedrock / S3 settings
uvicorn main:app --reload --port 8000
```

Health check: `GET http://localhost:8000/health`

### 2. Frontend (Next.js 14 + TypeScript + Tailwind CSS)

```bash
cd frontend
npm install
npm run dev
```

Open `http://localhost:3000`, click **Load Sample (Nani's Gajar ka Halwa)** or **Load Sample (Sarson ka Saag)**, choose servings (`2 / 4 / 8`), and click **Translate Recipe**.

---

## AI Coding Tools Used

- **Google Antigravity** — used for scaffolding, rapid iteration, end-to-end verification, and documentation polish.

---

## Team ColdStart

- **SYED MOAZAM** — Team Lead (Backend Architecture, AWS Strands Agent & Repo Setup)
- **MOHAMMED MUBEEN AHMED** (`@mohammed-ma01`) — Frontend UI/UX, Dark Mode toggle, live Web Speech API voice-to-text input (`en-IN` / `hi-IN`), step countdown timers, and demo walkthrough
