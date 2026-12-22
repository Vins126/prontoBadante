# J1. Search with no result: alternatives, family contact, edit and retry (#76)

**Area:** matching, operator web. **Depends on:** D3, E2, E3.

## Goal
When no caregiver passes the hard filters, the operator can still move the request on.

## API (contract change)
- `GET /requests/{id}/alternatives`: up to 3 active caregivers, each with every hard filter
  failed (`requested_it`, `offered_it`). Order: fewest differences, no missing skill first,
  distance. Left out: more than 3 differences, or more than twice the distance they accept.
  `matching_now` counts who passes every filter on the current data. No LLM, no percentage.
- `POST /requests/{id}/family-contact`: `email` sends the operator's text; `phone` and `other`
  only record the contact. The text is never stored or audited.
- `PUT /requests/{id}/terms`: type, schedule, period, private room, driver, pets, smoking.
  Care needs are not editable. The request goes back to `in_review`.
- Contact and edit need `in_review` or `proposed` (`409` otherwise).

## Rules
- Hard filters stay hard: an alternative becomes a proposal only through an edited request and
  a new match. Distance and skills depend on the caregiver, so no edit removes them.
- `condition_skills` reveals a care need: shown to staff (audited), never put in the email draft.
- An empty match sets the request to `in_review`, not `proposed`.

## Files
`api/app/matching/{alternatives,filters,service}.py`, `api/app/families/{follow_up,service}.py`,
`api/app/routers/requests.py`, `api/app/schemas/requests.py`, `web/src/components/match/**`.
