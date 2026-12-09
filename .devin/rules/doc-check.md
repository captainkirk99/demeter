---
trigger: always_on
---

# Demeter Documentation Check

Before planning code changes:
1. Read [docs/design.md](../../docs/design.md), [docs/prd.md](../../docs/prd.md), and [docs/prfaq.md](../../docs/prfaq.md).
2. Read the relevant entry in [docs/roadmap.md](../../docs/roadmap.md) and existing plans under `docs/plan/`; carry forward accepted decisions and deferred work.
3. Verify compatibility against actual Demeter interfaces and documented behavior. For STAC and raster work, check provider collection IDs, band mappings, timestamps, scale/offset, nodata, quality metadata, and asset-access requirements against live metadata and authoritative specifications.
4. Inspect the actual packaging, tests, and CI before proposing changes. Keep them consistent where they exist; do not invent CMake, Autotools, Spack, conda, installed C headers, or Doxygen requirements.
5. Include documentation updates when names, interfaces, dependencies, or behavior change. Author string: `Edward Hartnett, Intelligent Data Design, Inc.`

This repository is Demeter (`captainkirk99/demeter`), not the project from which this `.devin` directory was copied. Specialized scientific-format skills retained here are external reference material, not evidence of Demeter implementations. Any references in them to another project's source trees, UDFs, C/Fortran APIs, plugins, build options, release history, or local installation paths do not apply to Demeter. Use only relevant format facts, verify them independently, and never rename another project's symbols to pretend they exist here.

Do not create GitHub issues, post comments, publish releases, commit, or push during a planning-only request.
