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

## Update, 2026-12-24 (#72, #93)
Six live evals showed two places where chance decided the order:
- **What the family did not ask.** With no diet, cooking habits or religious practices in the form, the
  model scored the same profile 3, 4 or 5. Now the code gives everybody 3, the neutral level of the rubric.
  Only the form counts: a wish written in the free text is for the operator, who can add it to the form.
- **Ties.** Same percentage and same distance went by identifier. Now the years of experience in the
  skills the request needs come first.
