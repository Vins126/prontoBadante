# Eval cases

One YAML file per case: `request` (CareRequestIn shape), `caregivers` (list of
CaregiverApplicationIn shapes with an `id`), `expected` (`must_include_top3`,
`must_exclude`, optional `expected_first`) and a `why` explaining the expectation.
See `docs/specs/D4-eval-set.md` for the list of situations to cover.
