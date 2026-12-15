"""Matching pipeline. See docs/diagrams/sequence-matching.md and docs/specs/D*.md.

1. extract   (LLM)   form -> ExtractedNeeds (validated)
2. filters   (code)  hard constraints -> ~10-20 caregivers
3. judge     (LLM)   soft criteria scored 1-5 on a fixed rubric, with a one-line reason
4. decision  (code)  weighted MCDA -> percent, top 3
5. explain   (LLM)   strengths and weaknesses of the top 3
6. operator  (human) decides
"""
