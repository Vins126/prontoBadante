# 0005. Background jobs in PostgreSQL

Date: 2026-12-15 · Status: accepted

## Context
Matching takes tens of seconds (several LLM calls); the operator needs visible progress.
Volume is tiny (a few runs per hour).

## Decision
A `jobs` table polled by the worker with `SELECT ... FOR UPDATE SKIP LOCKED`, with progress
fields. No Redis, Celery or RabbitMQ.

## Consequences
One less service to run on the free VM. Jobs must be idempotent and must not hold a DB
transaction open during LLM calls.
