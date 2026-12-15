# D1. LLM client: OpenRouter, replay mode, call logging

**Lane** D · **Depends on** none · **Wave** 1

## Context
`api/app/llm/client.py` defines the `LlmClient` protocol and `Prompt`. Model: Muse Ember 1.1
via OpenRouter (OpenAI-compatible chat API). Config in `app/config.py`
(`LLM_BASE_URL`, `LLM_API_KEY`, `LLM_MODEL`, `LLM_MODE`). Check the exact model slug on
openrouter.ai/models and update `.env.example` if it differs.

## Goal
Two implementations of `LlmClient` and a factory `get_llm_client()`:
- `OpenRouterClient` (live): `httpx` POST `/chat/completions` with JSON response format,
  parse into the Pydantic schema, retry up to 2 times on invalid JSON/validation error
  (send the validation error back as a short user message), timeout from settings,
  exponential backoff on 429/5xx.
- `ReplayClient` (tests/CI): returns recorded responses from
  `api/tests/llm_recordings/<prompt name>/<sha256 of rendered prompt>.json`; missing
  recording → clear error telling how to record. A `RecordingClient` wrapper writes them when
  `LLM_MODE=record`.
- Every call (including failures and each retry) inserts an `llm_calls` row: purpose, model,
  prompt version, tokens and cost from the response `usage` (OpenRouter returns cost), latency.
  Logging uses its **own short transaction**, never the caller's.
- Helper `wrap_user_text(text) -> str` that delimits user free text
  (`<user_text>...</user_text>`, escaping the closing tag) for prompts.

## Files
`api/app/llm/**`, `api/app/config.py` (new settings only), `api/tests/test_llm_client.py`,
`api/tests/llm_recordings/`, deps (`httpx` to main deps).

## Out of scope
Prompts and pipeline (D3).

## Acceptance criteria
- [ ] Valid response → parsed model; invalid then valid → success on retry, 2 `llm_calls` rows.
- [ ] Always invalid → raises `LlmOutputError` after 3 attempts, rows have `success=false`.
- [ ] 429 then 200 → success (mock with `httpx.MockTransport`).
- [ ] Replay returns the recording; missing one raises with instructions.
- [ ] No test performs a real network call.
- [ ] The API key never appears in logs or exceptions.
