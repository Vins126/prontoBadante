---
name: Task (human or AI agent)
about: A self-contained unit of work with a spec any AI agent can execute
title: "[X0] "
labels: ["parallel-safe"]
---

**Spec:** `docs/specs/<ID>-<slug>.md` (read it in full before starting; it is the source of truth)

**Lane:** A auth · B caregivers · C families · D matching · E operator/admin web

**Depends on:** none / #...

**Files you may touch:** (copy from the spec; anything else needs a new issue)

### Definition of done
- [ ] Acceptance criteria in the spec are met, each with a test
- [ ] `api`: ruff, mypy, pytest green · `web`: lint, typecheck, test, build green
- [ ] Contract unchanged, or changed in a dedicated issue (openapi.json + schema.d.ts regenerated)
- [ ] `docs/PROGRESS.md` updated; diagrams updated if behaviour changed
- [ ] PR says what was NOT verified
