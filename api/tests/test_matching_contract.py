import ast
import math
from pathlib import Path

from app.matching.criteria import CODE_SCORED, DEFAULT_WEIGHTS, LLM_SCORED, RUBRIC, SoftCriterion

MIGRATION = (
    Path(__file__).resolve().parents[1] / "migrations/versions/0002_default_scoring_weights.py"
)


def test_default_weights_cover_all_criteria_and_sum_to_one() -> None:
    assert set(DEFAULT_WEIGHTS) == set(SoftCriterion)
    assert math.isclose(sum(DEFAULT_WEIGHTS.values()), 1.0)


def test_llm_and_code_criteria_partition_the_rubric() -> None:
    assert set(SoftCriterion) == LLM_SCORED | CODE_SCORED
    assert not LLM_SCORED & CODE_SCORED
    assert set(RUBRIC) == LLM_SCORED  # the LLM only scores what has a written rubric


def test_seeded_weights_match_code_defaults() -> None:
    tree = ast.parse(MIGRATION.read_text())
    node = next(
        n
        for n in tree.body
        if isinstance(n, ast.Assign) and getattr(n.targets[0], "id", "") == "WEIGHTS_V1"
    )
    seeded = ast.literal_eval(node.value)
    assert seeded == {k.value: v for k, v in DEFAULT_WEIGHTS.items()}
