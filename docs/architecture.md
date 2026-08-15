# DataQualify — Architecture

DataQualify is a B2B SaaS platform that qualifies and preprocesses raw/messy
datasets before data-entry / BPO workers process them. Each record is classified
as `QUALIFIED`, `REJECTED`, or `REVIEW_REQUIRED` with full, explainable evidence.

## 1. Guiding Principles

- **Tenant isolation is non-negotiable.** Every organization's data is isolated
  at the application (service) layer and enforced defensively.
- **Deterministic first, AI last.** AI is used only where it adds value
  (semantic/industry/commercial-intent classification). Validation, dedup,
  URL syntax, and numeric checks are deterministic and free.
- **Never claim legality.** The system performs objective validation, screens
  against configurable risk categories, collects evidence, and assigns
  confidence. Terminology: "verified against configured criteria",
  "risk detected", "insufficient evidence", "requires human review".
- **No fake functionality.** External dependencies are behind clean provider
  interfaces. Local dev uses clearly-labeled deterministic mocks.
- **Everything explainable and auditable.** Every decision stores evidence,
  the rules that passed/failed, confidence, and a processing version.

## 2. High-Level Architecture

```
Browser (Next.js 16 App Router, TypeScript, Tailwind)
        │ HTTPS / JWT + secure cookie session
        ▼
FastAPI (apps/api)  ──  /api/v1/*
        │
        ├── PostgreSQL  (SQLAlchemy 2.0 + Alembic; primary dialect)
        │                 (SQLite fallback is dev-only)
        ├── Job Queue   (Celery + Redis in production;
        │                in-process ThreadPoolRunner for local dev)
        ├── Object Storage (S3/MinIO in production; local filesystem in dev)
        └── AI Provider (OpenAI / Anthropic / DeterministicMock for dev)
```

## 3. Repository Structure

```
.
├── apps/
│   ├── web/          # Next.js 16 frontend
│   └── api/          # FastAPI backend (Python 3.12)
├── workers/          # Celery worker entrypoint + tasks
├── packages/
│   ├── schemas/      # Shared data contracts (Pydantic + TS types)
│   └── shared/       # Shared constants/utilities
├── infrastructure/   # docker-compose, Dockerfiles, nginx, deploy
├── scripts/          # dev/seed/ci helper scripts
├── tests/            # unit, integration, e2e, fixtures
├── docs/             # all documentation
├── .github/workflows # CI
├── docker-compose.yml
├── .env.example
├── README.md
└── Makefile
```

## 4. Tenancy & Authorization Model

- Roles: `platform_owner`, `org_admin`, `project_manager`, `data_analyst`,
  `reviewer`, `viewer` with a strict permission matrix.
- Every tenant-scoped table has an `organization_id`. All service-layer queries
  are scoped by the caller's organization. Additional RLS-style checks are
  applied for project-scoped entities (users may only access projects of their
  org and, where required, only projects they can see).
- `packages/schemas` + `apps/api` validate input with Pydantic; SQLAlchemy
  parameterized queries prevent SQL injection.

## 5. Database

PostgreSQL with UUID primary keys. Key tables: `users`, `organizations`,
`organization_members`, `projects`, `datasets`, `dataset_columns`, `records`,
`record_decisions`, `rules`, `rule_versions`, `processing_jobs`,
`processing_attempts`, `reviews`, `exports`, `api_keys`, `webhooks`,
`usage_events`, `audit_logs`, `subscriptions`, `notifications`.

Design notes:
- Original uploaded files live in object storage, never in PostgreSQL.
- `records` stores both `original_data` (JSON) and `normalized_data` (JSON).
- `record_decisions` stores decision, reason, failed/passed rules, evidence,
  confidence, processing version, and timestamps.
- Heavy indexes on `(organization_id, dataset_id, status)` and dedupe keys.

## 6. Processing Pipeline

```
upload (streamed, never fully in memory)
  → import job (chunked reads, schema detect, column mapping, row validation)
  → per-record pipeline:
      1. Deterministic normalization
      2. Deduplication (exact + normalized, configurable keys)
      3. Validation (required fields, formats)
      4. Website/domain check (SSRF-guarded, timeouts, retries, cache)
      5. Business classification (deterministic signals first)
      6. Industry classification (configurable taxonomy; AI for ambiguous)
      7. Paid/commercial detection (evidence: pricing pages, etc.)
      8. Risk screening (configurable categories; NEVER legal certification)
      9. Rule engine (user-configured AND/OR/NOT rules)
     10. Decision engine → QUALIFIED / REJECTED / REVIEW_REQUIRED
```

AI is invoked ONLY for records the deterministic pipeline flags as ambiguous.
AI results are cached; cost is tracked per project (`usage_events`).

## 7. Security Model

- Argon2 password hashing; JWT access tokens + secure HttpOnly cookie sessions.
- Brute-force protection and rate limiting (Sliding window) on auth endpoints.
- MFA-ready and OAuth-ready seams (documented, not enabled by default).
- SSRF protection: URL/domain validation, private/loopback/metadata address
  blocking, re-resolution check after redirects, timeouts, concurrency caps.
- File upload validation: extension/MIME allowlist, size limits, streaming.
- CSRF protection for cookie-authenticated state-changing requests.
- Audit logging for all sensitive actions.

## 8. Observability

- Structured JSON logs with request IDs and job IDs.
- `/health` and `/ready` endpoints.
- Metrics counters for processing progress and AI spend.
- Job-level progress is driven by real database state (never fake progress).

## 9. Key Architectural Decisions & Rationale

| Decision | Choice | Why |
|---|---|---|
| Backend | FastAPI + Pydantic v2 | Mature, typed, async, OpenAPI out of the box |
| DB access | SQLAlchemy 2.0 + Alembic | Portable, production-proven, migrations |
| DB | PostgreSQL (prod) / SQLite (dev-only) | Postgres required; SQLite lets local dev run with zero installs |
| Queue | Celery 5.6 + Redis (prod) / ThreadPoolRunner (dev) | Same clean interface; local runnable without Docker |
| Storage | S3/MinIO (prod) / local FS (dev) | Uploads never live in the DB |
| AI | OpenAI/Anthropic providers + DeterministicMock (dev) | Provider abstraction; no hard coupling |
| Frontend | Next.js 16 + TypeScript + Tailwind | Mature, scalable, SSR-friendly |
| Monorepo | pnpm/npm + uv/pip | Clean boundaries |

## 10. Deployment

Default: containerized on a single cloud VM (or managed services):
- API + workers in Docker (Dockerfile per app), PostgreSQL managed (e.g.
  RDS/Cloud SQL), Redis managed, S3-compatible object storage, HTTPS via
  reverse proxy (nginx/Traefik) + Let's Encrypt.
- Full instructions in `docs/deployment.md`. No credentials in source;
  everything via environment variables.

## 11. Non-Goals / Explicitly Out of Scope (MVP)

- No automatic legal certification (by design — see Safety section).
- No CAPTCHA bypass / auth bypass / prohibited scraping (by design).
- Multi-region HA and horizontal autoscaling are deferred until load-tested.
- Automated malware scanning (of uploaded files) is scaffolded via a provider
  interface but disabled by default in local dev.
