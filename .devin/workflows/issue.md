---
description: Research and refine a Demeter GitHub issue without implementing it
---

# Demeter Issue Refinement

1. Resolve the GitHub repository from the remote (currently `captainkirk99/demeter`). Use `gh auth status` and the slow-network guidance before GitHub operations.
2. Read the requested issue and all comments using `gh issue view <number> --repo <owner/repo> --comments`; if empty, request JSON fields `title,body,comments`.
3. Read `docs/design.md`, `docs/prd.md`, `docs/prfaq.md`, the roadmap, and relevant existing plans. Inspect actual source, packaging, tests, and CI rather than assuming directories or build systems exist.
4. Research the reported behavior and external interfaces. For ingestion, examine STAC collection/asset mappings, pagination, quality metadata, observation times, access requirements, and privacy. Separate verified facts from open questions.
5. Ask decision-changing questions together in one numbered message with lettered choices and recommendations. Wait for the whole reply before drafting.
6. Produce a decision-complete plan with goal, accepted decisions, current state, exact files/interfaces, ordered work items, verification commands, and out-of-scope ownership. Do not invent coverage thresholds, completion estimates, or implementation results.
7. Return the proposed issue update for review. Post it using `gh` only if Ed explicitly requests posting. A request to refine locally does not authorize external changes.

This workflow plans only. Do not implement, commit, or push.
