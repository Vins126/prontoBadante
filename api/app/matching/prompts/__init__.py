"""Versioned prompts of the matching pipeline (D3). Bump VERSION on every change, re-run evals.

Inputs are built by `app.matching.anonymise`: no names, emails, phones or addresses ever
reach a prompt. Free text from users is wrapped with `wrap_user_text` as data.
"""

from app.matching.prompts import explain, extract, judge

PROMPT_VERSION = "+".join((extract.VERSION, judge.VERSION, explain.VERSION))

__all__ = ["PROMPT_VERSION", "explain", "extract", "judge"]
