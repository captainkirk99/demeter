---
description: Draft Demeter release notes from verified changes
---

# Demeter Release Notes

1. Identify the requested version and scope from `docs/roadmap.md` and its plans. Do not assume a three-component version or invent a release date.
2. Resolve the current repository from `git remote -v` (currently `captainkirk99/demeter`). Check `gh auth status` before GitHub operations and follow the slow-network rule. Use `gh`, not guessed MCP tools.
3. Read any existing notes under `docs/releases/`; if none exist, do not claim an established format. Inspect merged PRs, linked issues, and the actual changes in the selected release range.
4. Draft `docs/releases/<version>.md` only when release-note writing is requested. Organize by user impact: data ingestion and supported sensors, embedding pipeline, detection, web experience, notifications, tests/CI, documentation, and dependencies. Omit empty sections.
5. Separate shipped functionality from planned work. Report limitations, interface changes, migration steps, data-access constraints, and Python/dependency requirements where relevant. Link only verified issues and PRs in the correct repository.
6. Validate paths, links, version, and claims against the code and evidence. Give the draft path and unresolved questions.

Drafting notes does not authorize creating tags or GitHub releases, posting comments, committing, or pushing. Those actions require a separate explicit request. Do not apply C-library, UDF, or native-plugin release conventions to Demeter.
