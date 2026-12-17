# 0006. Paid Muse Ember 1.1 endpoint; GLM 5.3 free tried and dropped

Date: 2026-12-17 · Status: accepted · Updates [0002](0002-llm-behind-replaceable-layer.md)

## Context
The free endpoint of Muse Ember 1.1 (`meta/muse-ember-1.1:free`) is no longer offered on
OpenRouter. On 16 December the project switched to GLM 5.3 on its free endpoint
(`z-ai/glm-5.3:free`, published weights) to keep costs at zero. Recording the replay answers
showed it is not usable: about 5 calls in 6 were refused because the provider was overloaded,
and each answer took 30-50 seconds. A match makes up to 14 calls in a row, so an operator would
wait many minutes and a demo match could fail.

## Decision
Muse Ember 1.1 on its paid endpoint (`LLM_MODEL=meta/muse-ember-1.1`) for the whole system, chosen
by Vins on 17 December. 10 of 10 calls succeeded in about 90 seconds. The replay recordings used
by tests, CI and the demo are made with it, on synthetic data, with `MATCHING_TODAY=2026-12-16`.
Everything else in 0002 stays: one replaceable layer, one `.env` string to switch.

## Consequences
- Cost: about 2 cents per match, about 35 cents to record the whole seed-42 set.
- Only synthetic data may be sent until an EU provider with a GDPR agreement or a self-hosted
  open-weight model is in place.
- Changing model means recording again (`python -m app.matching.record`) and re-running `eval/`.
