# 0009. A learned ranking runs in the shadow of the explicit one

Date: 2026-12-22 · Status: accepted for the shadow; replacing the explicit model needs a new ADR

## Context
ADR 0003 leaves room for a model trained on real outcomes. There are none yet, and a model that
ranks people for a job is high-risk under the AI Act: "it was learned" is not an explanation.

## Decision
- `app/matching/learning.py` builds the cases from the answers of the families, compares a LightGBM
  model with the explicit weights and trains one. Offline, by hand.
- A case is seven scores from 1 to 5 and yes or no. No identifiers, texts, age or gender.
  `intimate_care_preference` stays out: it tells whether the caregiver has the preferred gender.
- Good: the family said yes and no problem was reported. "No answer" teaches nothing.
- It learns yes or no, not an order: of three proposed, only the chosen one gets an answer.
- A better score can never lower the result.
- Under 200 answers, or 40 of each kind, it refuses. The numbers are a floor to run at all, not proof.
- With `SHADOW_MODEL` the worker logs, after saving the proposals, the order the learned model would
  have given: only positions. No page or API shows it. Without the `learning` packages, or with a
  broken file, the search goes on.
- Invented answers try the code. Their report says so, and a model trained on them is refused.

## What would justify replacing the explicit model
All of these, on real answers, in an ADR of its own:
1. At least 500 answers, 100 of them negative, from more than one operator and six months.
2. The whole 95% interval of the difference above zero, on answers the model has not seen.
3. The check by gender and age (`docs/fairness.md`) not worse than with the explicit model.
4. A reason for each position that an operator can read and dispute.
5. The hard filters and the operator's decision stay as they are.

## Consequences
- The answers are about caregivers that the explicit model proposed and an operator chose. A model
  learns from them what operators already like, and nothing about who was never proposed.
- LightGBM (MIT) and its packages are for development only. They are not in the API image, so the
  shadow on a server needs an image built with `uv sync --group learning` and `libgomp1`.
