# PropPilot AI — Real Estate CRM & AI Property Advisor Backend

**PropPilot AI** is a production-ready FastAPI backend for **mid-sized real estate agencies and property developers in Bangladesh** (Dhaka, Chattogram, Sylhet). It organizes property inventory and buyer/renter leads in BDT, automatically scores leads (`0–100`, Hot/Warm/Cold), matches buyers to available listings, automates SMTP email follow-ups, and powers a grounded AI conversational assistant with **7 database-backed tools**, **hybrid `pgvector` RAG**, and an **MCP server** (Streamable HTTP `/mcp` + `stdio`).

---

## Submission Links
- **GitHub Repository:** https://github.com/asifikbal09/prop-pilot-ai-server
- **Live Swagger API (Render):** `<add-your-render-url>/docs`
- **Demo Video (Google Drive):** `<add-your-google-drive-video-link>`

---

## Why PropPilot AI Is Sellable
- **Target Customer:** Mid-sized real estate brokerage agencies and residential property developers in Bangladesh (10–50 agents managing 50–500 active listings across Dhaka, Chattogram, and Sylhet).
- **Problem Solved:** Agencies lose high-intent buyers every week because listings live in scattered Excel sheets, Facebook pages, and WhatsApp chats; inquiries go unanswered after hours; and agents waste hours manually qualifying cold leads.
- **Why Agencies Pay:** PropPilot AI responds to buyers 24/7 in English, Bangla, or Banglish with real BDT listings and Bangladesh property law/EMI answers (RAG), automatically captures and scores hot leads, matches the best properties, and triggers instant email follow-ups.
- **Business Model:** Monthly B2B SaaS subscription (**BDT 15,000/month per agency branch** + one-time BDT 25,000 onboarding & knowledge-base setup fee).

---

## Tech Stack
- **API & Validation:** FastAPI · Pydantic v2 · `pydantic-settings`
- **Database & Migrations:** PostgreSQL 17 + `pgvector` · async SQLAlchemy 2 · `asyncpg` · Alembic
- **Auth & Security:** Argon2 (`pwdlib[argon2]`) · JWT (`pyjwt`) · DB-backed RBAC (`user`, `admin`)
- **AI & RAG:** Google Gemini (`google-genai`) · HuggingFace Text Embeddings Inference (`unsloth/embeddinggemma-300m`, 768-dim) · Hybrid RRF Search (PostgreSQL Full-Text + `pgvector` Cosine Similarity)
- **MCP:** Official `mcp` SDK — Streamable HTTP (`/mcp`) + `stdio` (`app/mcp/stdio.py`)
- **Email Automation:** Async SMTP (`aiosmtplib`) with safe dry-run mode
- **Tooling & Testing:** `uv` · Docker & Docker Compose · `pytest` + `pytest-asyncio` (81 tests)

---

## Architecture & Module Structure
Every feature follows strict **DRY** and **Single Layer Responsibility** (`controllers` → `services` → `repositories` → `models`, wired via FastAPI `Depends`):

```text
app/
├── api/v1/router.py        # All REST routes under /api/v1
├── core/                   # Typed Settings, Argon2/JWT security, domain errors & global handlers
├── db/                     # Async SQLAlchemy engine, SessionDep, UUID/Timestamp mixins
├── integrations/
│   ├── email/              # Async SMTP sender (aiosmtplib)
│   ├── embeddings/         # HuggingFace TEI client (768-dim)
│   └── llm/                # LLMProvider protocol + GeminiProvider (multi-round tool calling)
├── mcp/                    # MCP Server (/mcp Streamable HTTP) + stdio.py
└── modules/
    ├── health/             # /api/v1/health & /api/v1/health/db
    ├── users/              # /api/v1/auth (register, login, me, password-change)
    ├── properties/         # /api/v1/properties (CRUD, filters, search, BDT pricing)
    ├── leads/              # /api/v1/leads (CRM, buyer inquiries, 0-100 scoring, property matching)
    ├── followups/          # /api/v1/followups (automation, hot-lead auto-trigger, SMTP dispatch)
    ├── knowledge/          # /api/v1/knowledge (pgvector chunks, hybrid RRF search, ingest)
    └── chat/               # /api/v1/chat (persisted sessions, 7 DB-backed tools, grounded RAG)
```

### The 5 DataFlows
1. **API:** `Client → controller (/api/v1) → Depends (DB, user, role) → service → repository → Postgres → Pydantic response`
2. **Chat + Tools:** `POST /api/v1/chat → ChatService (loads/saves DB session) → GeminiProvider → model selects tool → execute_tool → real services & Postgres → result back to model → grounded answer`
3. **RAG:** `ingest_knowledge` chunks `policies.md` + active properties → embeds via TEI (`768` dims) → stores in `knowledge_chunks (pgvector)` → query runs keyword + cosine similarity + RRF fusion → model answers from chunks or explicitly says nothing was found.
4. **MCP:** `MCP Client → /mcp (HTTP) or app.mcp.stdio → 7 shared tools, proppilot://properties/{slug} resources, compare_properties & qualify_lead prompts → real services → Postgres`
5. **Auth:** `POST /auth/register` hashes password with Argon2 → `POST /auth/login` issues expiring JWT → every protected route decodes JWT and loads the fresh user & role from Postgres.

---

## Quick Start (Fresh Clone)

### 1. Clone & Configure Environment
```bash
git clone https://github.com/asifikbal09/prop-pilot-ai-server.git
cd prop-pilot-ai-server
cp .env.example .env
```
Edit `.env` and set at least:
- `JWT_SECRET` (required, minimum 32 characters — app refuses to start if missing):
  ```bash
  python3 -c "import secrets; print(secrets.token_urlsafe(48))"
  ```
- `GEMINI_API_KEY` (for live AI chat)
- Optional SMTP credentials (`SMTP_ENABLED=True`, `SMTP_HOST`, `SMTP_USER`, `SMTP_PASSWORD`) for real email delivery.

### 2. Start Services with Docker Compose
```bash
docker compose up -d --build
```
This starts:
- **`proppilot-api`** on `http://localhost:8002` (Swagger UI: `http://localhost:8002/docs`, MCP: `http://localhost:8002/mcp`) — runs `alembic upgrade head` automatically on startup
- **`proppilot-db`** (`pgvector/pgvector:pg17`) on host port `5434`
- **`proppilot-embedder`** (`unsloth/embeddinggemma-300m`) on host port `8090`

### 3. Seed Realistic Data & Ingest RAG Knowledge Base
```bash
uv sync
uv run python -m scripts.seed_properties     # 16 realistic Dhaka/Chattogram/Sylhet properties
uv run python -m scripts.seed_leads          # 8 realistic Hot/Warm/Cold buyer leads
uv run python -m scripts.ingest_knowledge    # 9 Bangladesh real-estate policy sections + properties
```

### 4. Promote a User to Admin
Register an account via `POST /api/v1/auth/register`, then run:
```bash
uv run python -m scripts.make_admin <your-email>
```

---

## API Endpoints & Example Requests

### Auth (`/api/v1/auth`)
```bash
# Register (201)
curl -X POST http://localhost:8002/api/v1/auth/register \
  -H "Content-Type: application/json" \
  -d '{"email":"rahim@example.com","full_name":"Rahim Uddin","password":"secret123"}'

# Login -> JWT (200)
curl -X POST http://localhost:8002/api/v1/auth/login \
  -d "username=rahim@example.com&password=secret123"

# Current user (200)
curl http://localhost:8002/api/v1/auth/me \
  -H "Authorization: Bearer <TOKEN>"
```

### Properties (`/api/v1/properties`)
```bash
# Search & filter properties in Dhaka under 2.5 crore BDT
curl "http://localhost:8002/api/v1/properties?city=Dhaka&listing_type=sale&max_price=25000000&min_bedrooms=3"

# Create property (Admin only, 201)
curl -X POST http://localhost:8002/api/v1/properties \
  -H "Authorization: Bearer <ADMIN_TOKEN>" \
  -H "Content-Type: application/json" \
  -d '{"slug":"banani-3bed-sale","title":"Banani 3-Bed Flat","property_type":"apartment","listing_type":"sale","price_bdt":"28000000.00","area":"Banani","city":"Dhaka","bedrooms":3,"bathrooms":3,"area_sqft":2100}'
```

### Leads, Scoring & Property Matching (`/api/v1/leads`)
```bash
# Buyer submits inquiry (auto-scored 0-100 + Hot/Warm/Cold; HOT leads auto-schedule a follow-up!)
curl -X POST http://localhost:8002/api/v1/leads/inquiry \
  -H "Authorization: Bearer <USER_TOKEN>" \
  -H "Content-Type: application/json" \
  -d '{"phone":"+8801711223344","listing_type":"sale","preferred_type":"apartment","preferred_city":"Dhaka","preferred_area":"Dhanmondi","budget_max_bdt":"25000000.00","min_bedrooms":3,"timeline":"immediate"}'

# Get ranked property matches for a lead (Admin)
curl http://localhost:8002/api/v1/leads/<LEAD_ID>/matches \
  -H "Authorization: Bearer <ADMIN_TOKEN>"
```

### Follow-Up Automation (`/api/v1/followups`)
```bash
# Dispatch all due pending follow-ups via SMTP (Admin)
curl -X POST http://localhost:8002/api/v1/followups/process-due \
  -H "Authorization: Bearer <ADMIN_TOKEN>"
```

### RAG Knowledge Base (`/api/v1/knowledge`)
```bash
# Hybrid search (keyword + pgvector semantic + RRF)
curl "http://localhost:8002/api/v1/knowledge/search?q=home+loan+EMI+Bangladesh&mode=hybrid"
```

### AI Conversational Assistant (`/api/v1/chat`)
```bash
# Multi-turn persisted chat with 7 DB-backed tools & RAG
curl -X POST http://localhost:8002/api/v1/chat \
  -H "Authorization: Bearer <USER_TOKEN>" \
  -H "Content-Type: application/json" \
  -d '{"content":"Show me 3-bedroom flats in Dhanmondi under 2.5 crore BDT and explain DBH home loans."}'
```

### MCP Server (`/mcp` & `stdio`)
```bash
# Verify over Streamable HTTP
uv run python -m scripts.mcp_check http://127.0.0.1:8002/mcp

# Verify over stdio
uv run python -m scripts.mcp_check stdio
```

---

## Running Tests
Tests run against an isolated `proppilot_test` PostgreSQL database (auto-created, Alembic-migrated, and truncated between tests):
```bash
docker compose up -d db
uv run pytest
```
