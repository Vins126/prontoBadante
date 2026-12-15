# 0003. The code computes the score: explicit weighted MCDA

Date: 2026-12-15 · Status: accepted

## Context
LLMs are inconsistent at producing numeric rankings and can be manipulated through user text.
Operators and the AI Act require explainable, reproducible decisions.

## Decision
The LLM only scores soft criteria 1-5 on a written rubric with reasons. Code applies hard
filters and computes the percentage with versioned, admin-editable weights. Phase 2 may
replace weights with learning-to-rank trained on real outcomes, after an offline comparison.

## Consequences
Same inputs and scores give the same ranking; every match stores model, prompt and weights
versions. Prompt injection can at most move a 1-5 score, never the final decision.
