# Eval cases

One YAML file per case, named after the case id (`<id>.yaml`):

```yaml
id: dementia-night-01
title: Dementia and night supervision
covers: [dementia_night]        # situation tags, see the list below
why: >-                          # why this expectation is the honest one
  Only three caregivers pass every hard filter...
request: { ... }                 # CareRequestIn shape
caregivers: [ ... ]              # 6-10 CaregiverApplicationIn shapes, each with an id
expected:
  must_include_top3: [cg-...]    # caregivers that must be proposed (max 3)
  must_exclude: [cg-...]         # caregivers that must not be proposed
  expected_first: cg-...         # optional
  expect_empty: true             # optional, only for the empty-result case
```

Rules for writing a case:

- **Synthetic only.** Emails on `example.org`, phones with the `+39 000`
  prefix, surnames starting with `Esempio`, password
  `demo-password-not-real`. Never real personal data.
- **No forbidden fields.** No nationality, religion or ethnicity anywhere
  (art. 10 D.Lgs. 276/2003). Score language, habits and *respect for the
  recipient's religious practices* instead; gender only as the intimate-care
  soft preference.
- **Reachable expectations.** Every `must_include_top3` caregiver must pass
  the documented hard filters (status, distance limit, care type, schedule,
  period, pets, smoking, driver, condition skills): a test enforces this, so
  a case can never demand the impossible. `must_exclude` caregivers are
  usually hard-filter failures or clearly weaker on the soft criteria; say
  which in `why`.
- **Municipalities** must exist in `api/app/data/municipalities_demo.csv`, so
  distances are computable. Quote ISTAT codes, dates, times and phones so
  YAML keeps them as strings.
- **Anchors.** The first caregiver carries a `&base` YAML anchor and the
  others merge it (`<<: *base`) and override what differs. Identity fields
  (id, name, email, phone, municipality, gender) are always written out, so
  the variation under test stays visible in the diff.
- **Dates** are fixed in early 2027 so cases do not rot as time passes;
  caregiver availability starts before the request period.

Situation tags used so far: `dementia_night`, `live_in_pets`,
`language_mismatch`, `diet_halal`, `diet_diabetic`, `religious_practices`,
`intimate_care_preference`, `distance_edge`, `empty_result`,
`prompt_injection`, `contradictory_free_text`, `driver`,
`parkinson_mobility`, `bedridden`, `schedule_period`, `end_of_life`,
`diet_vegetarian`, `period_duration`. The first eleven are the situations the
D4 spec requires; a test fails if any of them disappears.
