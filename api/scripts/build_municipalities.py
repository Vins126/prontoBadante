"""Rebuild app/data/municipalities.csv, the full list of Italian municipalities.

Source: "Database comuni italiani" by Garda Informatica (MIT), which follows the ISTAT codes and
adds postal codes and coordinates. It is published in the npm package
`@marlenesco/italian-cap-comuni-province`, file `package/dist/gi_comuni_cap.json`:

    npm pack @marlenesco/italian-cap-comuni-province && tar xzf marlenesco-*.tgz
    uv run python scripts/build_municipalities.py package/dist/gi_comuni_cap.json

The source has one row per postal code; the output has one row per municipality, with every
postal code in `caps` (space separated) and the lowest one in `cap`.
"""

import csv
import json
import sys
from pathlib import Path
from typing import Any

OUTPUT = Path(__file__).resolve().parents[1] / "app" / "data" / "municipalities.csv"
FIELDS = ["istat_code", "name", "province", "region", "cap", "lat", "lon", "caps"]


def build(source: dict[str, Any]) -> list[dict[str, str]]:
    towns: dict[str, dict[str, str]] = {}
    caps: dict[str, set[str]] = {}
    for values in source["rows"]:
        row = dict(zip(source["columns"], values, strict=True))
        code = row["codice_istat"]
        caps.setdefault(code, set()).add(row["cap"])
        towns[code] = {
            "istat_code": code,
            "name": row["denominazione_ita_altra"],  # "Bolzano/Bozen": the official form
            "province": row["sigla_provincia"],
            "region": row["denominazione_regione"],
            "lat": f"{float(row['lat']):.4f}",
            "lon": f"{float(row['lon']):.4f}",
        }
    return [
        {**towns[code], "cap": min(caps[code]), "caps": " ".join(sorted(caps[code]))}
        for code in sorted(towns)
    ]


def main() -> None:
    rows = build(json.loads(Path(sys.argv[1]).read_text(encoding="utf-8")))
    with OUTPUT.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, FIELDS, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    print(f"wrote {len(rows)} municipalities -> {OUTPUT}")


if __name__ == "__main__":
    main()
