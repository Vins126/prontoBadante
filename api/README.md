# prontoBadante API

FastAPI service. See the root [README](../README.md) and [AGENTS.md](../AGENTS.md).

```bash
uv sync
uv run alembic upgrade head
uv run python -m app.synthetic.generate --seed 42 --load
uv run uvicorn app.main:app --reload
```
