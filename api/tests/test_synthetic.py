import json
from pathlib import Path

from app.matching.scores import STRONG_QUALIFICATIONS
from app.synthetic.generate import generate

FIXTURES = Path(__file__).resolve().parents[2] / "fixtures"


def test_generator_is_deterministic() -> None:
    assert generate(7, 20, 5) == generate(7, 20, 5)


def test_committed_fixtures_match_seed_42() -> None:
    data = generate(42, 200, 30)
    for name, rows in data.items():
        committed = json.loads((FIXTURES / f"{name}.json").read_text(encoding="utf-8"))
        assert committed == json.loads(json.dumps(rows, default=str)), name


def test_no_real_contacts() -> None:
    data = generate(1, 50, 20)
    for row in data["caregivers"]:
        assert row["application"]["email"].endswith("@example.org")
        assert row["application"]["phone"].startswith("+39 000")
    for req in data["requests"]:
        assert req["requester"]["email"].endswith("@example.org")


def test_nobody_is_active_or_busy_without_a_main_qualification() -> None:
    """The same rule an operator meets when approving an application (review.py)."""
    for row in generate(42, 200, 30)["caregivers"]:
        types = {q["type"] for q in row["application"]["qualifications"]}
        if row["status"] in ("active", "busy"):
            assert types & STRONG_QUALIFICATIONS
