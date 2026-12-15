# Diagrams

Diagrams as code (Mermaid): GitHub renders them, diffs are readable, and AI agents can read
them. Update a diagram in the same PR as the code that changes its behaviour.

| Diagram | Shows | Contract? |
|---|---|---|
| [use-cases.md](use-cases.md) | Actors and what they can do | no |
| [er.md](er.md) | Entities and relations (mirrors `api/app/models/`) | **yes** |
| [states.md](states.md) | Lifecycle of caregiver, request, match | **yes** |
| [activities.md](activities.md) | The four flows: application, request, matching, outcome | no |
| [sequence-matching.md](sequence-matching.md) | Matching run across web, api, worker, LLM, DB | yes (step order) |
| [c4.md](c4.md) | System context and containers, local and Oracle deploy | no |
