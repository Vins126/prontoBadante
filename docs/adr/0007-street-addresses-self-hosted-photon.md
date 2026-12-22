# 0007. Street addresses, searched on our own map server

Date: 2026-12-22 · Status: accepted

## Context
The forms asked only for the municipality and distances ran between municipality centres. In a
large municipality that can be wrong by 10 km or more, and families expect to type their street.
On 22 December Vins decided to ask for the street and to store the full address, house number
included.

An elderly person's home address is personal data. Public geocoders do not fit: the
[Nominatim policy](https://operations.osmfoundation.org/policies/nominatim/) forbids suggestions
while typing and asks not to send personal data, and
[Photon's demo server](https://github.com/komoot/photon#demo-server) is for very occasional
searches.

## Decision
- [Photon](https://github.com/komoot/photon) (Apache-2.0) with OpenStreetMap data for Italy
  (ODbL, weekly dumps by GraphHopper), as a container on our own server. Only the API calls it,
  through `api/app/geocoding.py`.
- Addresses travel in request bodies, never in URLs, and are not logged. The browser's position
  is used once to propose nearby addresses and is not stored.
- `care_recipients` and `caregivers` get optional `street`, `house_number`, `postal_code`, `lat`
  and `lon`. The municipality stays required.
- Distance is measured from the address when there is one, otherwise from the municipality
  centre. A caregiver radius of 0 still means "only my municipality".
- Staff see the address; caregivers, families and the LLM do not. The street is also removed
  from free text before it reaches the LLM.
- No map server, or a street it does not know: the forms fall back to the municipality.

## Consequences
- One more service (Java) on the free VM, only with `--profile maps`. Sizes: `infra/README.md`.
- House numbers missing from OpenStreetMap are typed by hand; the point is then the street's.
- The forms must credit OpenStreetMap.
- The data protection impact assessment and the erasure job (#67) must cover the new columns.
