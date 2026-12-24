# Multi-arch (arm64 for Mac and Oracle Ampere, amd64 for CI).
FROM public.ecr.aws/docker/library/python:3.12-slim AS base
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy
COPY --from=ghcr.io/astral-sh/uv:0.11 /uv /usr/local/bin/uv
WORKDIR /app
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project
COPY . .
RUN useradd --create-home --uid 10001 app && chown -R app /app
USER app
ENV PATH="/app/.venv/bin:$PATH"
EXPOSE 8000
# Client IPs (rate limits, audit) come from X-Forwarded-For only when the peer is listed in
# FORWARDED_ALLOW_IPS: set it to the nginx address in production, never "*" (issue #32).
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers"]

# The phone line (ADR 0011), started only with the `phone` profile. The speech model is in the image:
# nothing is downloaded, and no sound is sent, when it runs.
FROM base AS phone
USER root
RUN uv sync --frozen --no-dev --no-install-project --group phone \
  && python -c "from faster_whisper import download_model as get; \
get('small', output_dir='/models/small', revision='536b0662742c02347bc0e980a01041f333bce120')"
USER app
ENV PHONE_SPEECH_MODEL=/models/small
CMD ["python", "-m", "app.phone.line"]

# The default image, without all that.
FROM base AS api
