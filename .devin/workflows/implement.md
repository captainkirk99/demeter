---
description: Implement an approved Demeter roadmap sprint
---

# Demeter Sprint Implementation

Usage: `/implement v0.2 sprint 1`.

1. Locate the requested version and sprint in `docs/roadmap.md`; list valid headings and stop if not found.
2. Read its linked `docs/plan/` document. A local approved plan is sufficient; a GitHub issue is not a prerequisite. If neither a plan nor clear approval exists, use the planning workflow first.
3. Read `docs/design.md`, `docs/prd.md`, and `docs/prfaq.md`, then inspect the actual relevant source, packaging, tests, and CI. Treat provider APIs and raster metadata as external interfaces requiring verification.
4. If the sprint links an issue, read its body and comments with `gh issue view` in the repository resolved from the remote. Use the issue to supplement the plan; surface conflicts before implementing.
5. Track work in a todo list. Add failing tests for changed behavior where practical, implement the approved steps, and update documentation for interface or behavior changes.
6. Use the build and verification commands from the plan and actual project configuration. Do not assume CMake, installed C headers, Fortran, or native plugins. Keep offline tests independent of live STAC services.
7. Run the relevant full test suite and inspect the diff for regressions, privacy leaks, signed URLs, and unintended scope changes. Report commands, outcomes, and blockers accurately.

Do not post GitHub comments, close issues, commit, push, or publish unless explicitly requested. Do not infer implementation permission from a planning-only request. Missing credentials and permission failures require Ed's help, not bypasses.
