# 0002. LLM behind a replaceable layer (Muse Ember 1.1 via OpenRouter)

Date: 2026-12-15 · Status: accepted

## Context
The project uses open-source tools only; for the internship a paid API model is acceptable
and declared. Vins chose Muse Ember 1.1 (proprietary, API only), reached via OpenRouter.

## Decision
All LLM access goes through `api/app/llm/` using the OpenAI-compatible API. Changing model is
one `.env` string. Only synthetic data is sent until a self-hosted open-weight model or an EU
provider with a GDPR agreement is in place. Tests use recorded responses.

## Consequences
The only non open-source component is isolated and swappable. Eval results are tied to model
and prompt versions so a switch can be measured.
