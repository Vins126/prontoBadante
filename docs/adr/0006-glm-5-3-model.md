# 0006. GLM 5.3 (free tier on OpenRouter) as the project model

Date: 2026-12-16 · Status: accepted · Supersedes the model choice in [0002](0002-llm-behind-replaceable-layer.md)

## Context
The free endpoint of Muse Ember 1.1 (`meta/muse-ember-1.1:free`) is no longer offered on
OpenRouter, and Vins does not want a paid model for the internship. GLM 5.3 by Z.ai has
published weights ([Hugging Face](https://huggingface.co/zai-org/GLM-5.3)), under a new license
of its own that still has to be read before any production use, and a free endpoint on
OpenRouter (`z-ai/glm-5.3:free`).

## Decision
GLM 5.3 is the default model (`LLM_MODEL=z-ai/glm-5.3:free`). The replayed recordings used by
tests, CI and the demo were made with it, on synthetic data, with `MATCHING_TODAY=2026-12-16`.
Everything else in 0002 stays: one replaceable layer, one `.env` string to switch.

## Consequences
- Matching costs nothing during the internship; free endpoints are slow (30-50 s per call) and
  rate limited, fine for recordings, not for a live demo.
- Free endpoints may keep the prompts they receive: only synthetic data may be sent. Before real
  data, switch to an EU provider with a GDPR data processing agreement or self-host the weights
  (possible because they are published).
- Changing model means recording again (`python -m app.matching.record`) and re-running `eval/`.
