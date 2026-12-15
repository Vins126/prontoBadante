# 0001. Modular monolith in a monorepo

Date: 2026-12-15 · Status: accepted

## Context
Hundreds of caregivers, a few operators, one developer working with several AI agents in
parallel, 4 days to an MVP, free-tier hosting.

## Decision
One FastAPI service (with a worker process from the same codebase), one Next.js app, one
PostgreSQL, all in one repository and one docker compose. Modules by area inside `api/app/`.

## Consequences
Contracts (DB schema, OpenAPI) live next to the code and are checked in CI. Microservices,
Kubernetes and message brokers are explicitly out of scope until load requires them.
