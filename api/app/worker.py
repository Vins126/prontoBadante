"""Background worker: polls the `jobs` table (FOR UPDATE SKIP LOCKED) and runs handlers.

The `run_match` handler is implemented in lane D (docs/specs/D3-matching-pipeline.md).
Rules: jobs are idempotent; LLM calls happen outside DB transactions.
"""

import logging
import time

logging.basicConfig(level=logging.INFO, format='{"level":"%(levelname)s","msg":"%(message)s"}')
log = logging.getLogger("worker")


def main() -> None:
    log.info("worker started (no handlers registered yet)")
    while True:
        time.sleep(5)


if __name__ == "__main__":
    main()
