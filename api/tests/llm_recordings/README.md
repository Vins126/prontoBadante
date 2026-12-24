# LLM recordings

Recorded model replies used by `LLM_MODE=replay` (the default in tests and CI), so no test
ever calls a real LLM. One folder per prompt name; file name = sha256 of the rendered prompt
and the output schema name (see `app/llm/replay.py`).

To (re)record after changing a prompt: set `LLM_MODE=record` and `LLM_API_KEY` in `.env`,
run the same code path once (e.g. `python -m app.matching.record`), commit the new files and
delete the stale ones. Only synthetic data may appear in a recording.
