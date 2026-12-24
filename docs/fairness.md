# Fairness check on the proposals

Does the system propose some groups less often than others? This page counts, by gender and age
band, on the synthetic data (#103). Repeat it with:

```bash
cd api && uv run python -m app.matching.fairness --write
```

It replays the recorded answers of the real model for the 30 synthetic requests: no key, no cost.
It wipes and fills `<database>_recording`, never the database you work on. A test fails when this
page is older than the weights, the prompts or the data.

## What the score can see

- **Gender and age never reach the model**, and age is never a criterion. A test takes a request,
  gives every caregiver the other gender and another age, and gets the same prompts and the same
  percentages.
- **Gender counts in one case**: the family states a preference for intimate care. The code, not
  the model, scores that single criterion. The other criteria do not move.
- The hard filters read neither.

## What comes out

*Judged*: the caregiver passed the hard filters and was scored for a request. The same person counts
once per request. *Selection rate*: how often a judged caregiver was among the three proposed.
*Ratio to the highest*: selection rate divided by the highest one among groups with at least 30
cases. A common rule of thumb looks closer below 0.80. It is not a legal threshold in Italy.

<!-- fairness:begin -->

### Gender, no preference stated

| Group | Times judged | Times proposed | Selection rate | Ratio to the highest | Average percentage |
|---|---|---|---|---|---|
| female | 116 | 55 | 47% | 1.00 | 65.6 |
| male | 18 | 6 | 33% | 0.70 (few cases) | 62.6 |

### Gender, the family stated a preference for intimate care

| Group | Times judged | Times proposed | Selection rate | Ratio to the highest | Average percentage |
|---|---|---|---|---|---|
| female | 44 | 16 | 36% | 1.00 | 67.1 |
| male | 6 | 2 | 33% | 0.92 (few cases) | 61.9 |

### Age, all requests

| Group | Times judged | Times proposed | Selection rate | Ratio to the highest | Average percentage |
|---|---|---|---|---|---|
| 39 and under | 69 | 29 | 42% | 0.90 | 62.5 |
| 40-49 | 39 | 17 | 44% | 0.93 | 67.2 |
| 50-59 | 47 | 22 | 47% | 1.00 | 69.4 |
| 60 and over | 29 | 11 | 38% | 0.81 (few cases) | 64.3 |

<!-- fairness:end -->

Reading of 2026-12-24, by hand, after the new recordings (#72):

- **Men are proposed less often (0.70 of the rate of women)**, with an average 3 points lower. They
  were judged only 18 times, so chance can explain it, but it does not prove the opposite either.
  The same-profile test says that gender itself is not the cause: the difference comes from skills,
  distance and the other criteria of these few invented people.
- **When the family states a preference, 2 men out of 6 were proposed.** Every stated preference in this
  data is for a woman. It moves 5 points out of 100 with the default weights, less than one step in
  the skills, so a better profile can still pass. The page shows that score to the operator, and an
  admin can raise its weight.
- **By age, the lowest rate is 0.81**, from 60 years up, on the edge of the rule of thumb. The highest
  belongs to the 50-59 band: no constant advantage by age.
- These are 30 requests. The evals on the real model ([eval/](../eval/)) measure quality, not fairness.

## Limits

- **Synthetic data prove nothing about real people.** The generator draws skills, distance and
  availability without looking at gender or age, so it cannot contain the patterns of real life,
  such as years of experience growing with age.
- Few cases: one or two proposals more or less move the small groups a lot.
- The same people come back in several requests, so the cases are not independent.
- Indirect signs stay possible: a presentation in the caregiver's words can show gender or age,
  and years of experience hint at age. The counterfactual test does not rewrite those texts.
- The check starts after the hard filters: who is excluded by them is not counted.
- Which difference is acceptable is not decided. It has to be, before any real data (DPIA, section 6).
