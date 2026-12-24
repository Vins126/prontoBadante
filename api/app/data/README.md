# Reference data

| File | Content | Source |
|---|---|---|
| `municipalities.csv` | All 7,894 Italian municipalities: ISTAT code, name, province, region, postal codes, coordinates | [Database comuni italiani](https://www.gardainformatica.it/database-comuni-italiani) by Garda Informatica, MIT licence. Rebuild it with `scripts/build_municipalities.py` |
| `municipalities_demo.csv` | 40 towns in Emilia-Romagna used by the synthetic data. Their coordinates are part of the recorded LLM prompts: do not change them without recording again | Written by hand |
| `domestic_pay.json` | Minimum pay of the national contract for domestic work (levels CS and DS) and INPS contributions, one entry per validity period | Links and dates inside each entry |

**Every January:** when the Ministry publishes the new minimum pay and INPS its circular, add an entry to
`domestic_pay.json` (never change an old one) and a worked example to `tests/test_costs.py`. Until then
the estimate says that its figures have expired.

No personal data here.
