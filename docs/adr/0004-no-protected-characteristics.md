# 0004. No protected characteristics in data or scoring

Date: 2026-12-15 · Status: accepted

## Context
Art. 10 D.Lgs. 276/2003 forbids pre-selecting workers by religion, ethnic or national origin
and other characteristics, even with consent. Families sometimes ask for them.

## Decision
No nationality, religion or ethnicity fields exist in the schema, API or rubric (enforced by a
test). Legitimate needs are expressed as: languages spoken, cooking and diet habits, respect
for the recipient's own religious practices. Gender only as a soft preference for intimate care.

## Consequences
Some family wishes cannot be expressed in the form; the operator explains why. Bias tests in
the eval set check that outcomes do not correlate with name origin.
