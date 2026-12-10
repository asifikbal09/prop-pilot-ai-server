# PropPilot AI

AI-powered real estate CRM backend for property agencies in Bangladesh.
Manage properties and leads, and let an AI assistant help buyers find the right property.

> Work in progress. Properties, leads, AI chat, RAG, follow-ups and MCP are coming next.

## Stack

FastAPI · async SQLAlchemy 2 · PostgreSQL 17 + pgvector · Alembic · uv · Docker · JWT (argon2)

## Run locally

```bash
cp .env.example .env                 # then set JWT_SECRET (32+ chars)
docker compose up -d --build         # API on :8000, Postgres on :5433, migrations run on boot
```

Or run the API on the host (DB still in Docker):

```bash
docker compose up -d db
uv sync
uv run alembic upgrade head
uv run uvicorn app.main:app --reload
```

Swagger UI: http://localhost:8000/docs

Promote a user to admin: `uv run python -m scripts.make_admin <email>`

## Endpoints so far

| Method | Path | Auth | Notes |
| --- | --- | --- | --- |
| GET | `/api/v1/health` | – | App status |
| GET | `/api/v1/health/db` | – | DB + pgvector check |
| POST | `/api/v1/auth/register` | – | `201`, JSON `{email, full_name, password}` |
| POST | `/api/v1/auth/login` | – | OAuth2 form (`username`=email, `password`) → JWT |
| GET | `/api/v1/auth/me` | Bearer | Current user |
| POST | `/api/v1/auth/password-change` | Bearer | `{current_password, new_password}` |

```bash
curl -X POST localhost:8000/api/v1/auth/login -d 'username=rahim@example.com&password=secret123'
# {"access_token":"eyJ...","token_type":"bearer","expires_in":1800}
```

## Tests

Tests run against the Docker Postgres in a separate `proppilot_test` database
(created and migrated automatically).

```bash
docker compose up -d db
uv run pytest
```
