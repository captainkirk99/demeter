---
description: Run Demeter verification appropriate to the selected sprint
---

# Demeter Testing and Validation

1. Read the selected sprint plan, `docs/design.md`, and the actual package and CI configuration.
2. Identify the acceptance criteria and the commands that exist now. Before Python implementation lands, verify Markdown links and plan/roadmap consistency; report that no executable suite exists.
3. Once the v0.2 sprint-1 package exists, use an isolated environment and the plan's installation commands, then run `python -m pytest -m "not live"`. Run any configured lint and packaging checks as well.
4. Run live STAC tests separately, only when requested or required by the implementation plan. Use the documented public example polygon, bounded requests, and explicit failure reporting. Network failures are not offline test failures or successful access checks.
5. Test empty searches, pagination, provider-specific band names, interval-valued timestamps, missing metadata, retries, access denials, and redaction. Verify small raster reads without downloading whole scenes.
6. Report commands, pass/fail counts, skipped live checks, and unresolved blockers. Never invent coverage thresholds or results. Do not post to GitHub unless explicitly requested.

No CMake/CTest, Fortran, UDF, or HDF5 plugin setup is required for Demeter's current Python ingestion scope. All existing tests must remain passing.
