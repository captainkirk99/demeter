---
name: refine-roadmap
description: Turn one Demeter roadmap sprint into a researched, decision-complete plan and refine its roadmap entry without implementing it.
argument-hint: "<version> sprint <N> e.g. v0.2 sprint 1"
triggers:
  - user
allowed-tools:
  - read
  - grep
  - glob
---

# Refine a Demeter Sprint

Match the requested version and sprint to headings in `docs/roadmap.md`, accepting an optional `v` prefix. If either argument is missing or unmatched, list existing versions and sprints and stop. Do not silently pick a sprint.

This skill plans only. Do not implement, create GitHub issues, post comments, commit, or push.

## 1. Research before questions

- Read `docs/roadmap.md`, including the selected version's other sprints and later dependencies.
- Read `docs/design.md`, `docs/prd.md`, `docs/prfaq.md`, and every existing plan in `docs/plan/`. Carry forward accepted decisions, deferred scope, and handoff notes.
- Resolve the repository from `git remote -v` (currently `captainkirk99/demeter`). For every linked issue run `gh issue view <n> --repo <owner/repo> --comments`; if empty, use `--json title,body,comments`. Record title, problem, discussion, and proposed fix. Follow the slow-network rule; do not query an unrelated repository.
- Inspect source, packaging, tests, workflows, and docs that will be touched. State when these do not exist rather than inferring a build system from copied instructions.
- For STAC work, verify collection IDs, provider-specific band/asset mappings, platform restrictions, pagination, time semantics, coverage, licensing, quality metadata, and signing/access constraints. Distinguish catalog access from readable imagery and public metadata from free pixel access.
- Invoke relevant sensor or data-format skills. Treat references to external libraries or other projects as reference material, not Demeter implementations. Verify API claims against current dependencies and authoritative specifications.
- Check required Python/tool versions and installed dependencies. Inspect the current GitHub runner image and explicitly select Python in CI. Native compilers, CMake, Doxygen, NetCDF/HDF5 plugins, Spack, and conda are not default Demeter requirements.
- If packaging exists or the sprint adds it, inspect its actual files and follow through on changed dependencies, Python versions, entry points, installed files, and test data. Apply Spack/conda checks only if Demeter actually has or is adding those packages; never query another project's feedstock.
- Mark unverified claims as open questions. Record paths for repository facts and dates/sources for external observations. Never present historical plan claims as current verification.

## 2. Ask all clarifying questions together

Present 3–5 numbered questions in a single message, each with 2–4 lettered answers. Mark one answer **(Recommended)** and give a one-line reason. Ask only about decisions affecting scope, interface names, behavior, compatibility, tests, CI, or release impact—not facts research settled.

Do not use an interactive tool that delivers questions sequentially. Wait for one reply to the whole set before writing files. Ed may accept all recommendations at once.

## 3. Write the plan

Create `docs/plan/<version>-sprint<N>-<slug>.md`, with a short kebab-case title slug. Use these sections in order:

1. `# <Version> Sprint <N>: <Title>` and `Source: docs/roadmap.md, "<version heading> / Sprint <N>".`
2. **Goal**: one paragraph describing the result, not steps.
3. **Decisions**: topic/decision table including Ed's answers.
4. **Current state (<today's date>)**: verified facts with paths; external evidence, limitations, and open questions clearly labeled.
5. **Work items**: numbered subsections naming exact files, function signatures, CLI flags, schemas, dependencies, tricky cases, and ownership. Make implementation choices explicit rather than leaving a menu to the implementer.
6. **Verification**: exact installation and test commands, tests to add/change, local and CI gates, and separate live-service checks. Do not claim unavailable commands already work.
7. **Out of scope**: exclusions with owning sprint/version, or explicit unscheduled backlog ownership.

Conventions:

- Author: `Edward Hartnett, Intelligent Data Design, Inc.` Use plain attribution comments in Python tests, not Doxygen.
- Document Python public interfaces with docstrings and CLI usage. Do not require installed C headers or invent C/Fortran APIs.
- Keep existing tests passing and any configured documentation build warning-free. Where no suite/docs build exists, say so and specify the appropriate verification introduced by this sprint.
- Update documentation for every changed documented name, signature, dependency, or behavior.
- Separate deterministic offline tests from live integration checks. Do not make external availability a hidden requirement for pull-request CI.
- Never retain credentials, private field boundaries, or signed asset URLs in fixtures, output, logs, or committed evidence.
- If packaging depends on a changed interface or dependency, include exact recipe/metadata and CI changes, including version gating where older releases remain supported. If no packaging is affected, say so in Current state.

## 4. Refine the roadmap

Replace only the selected sprint's text with a 3–8-line summary of accepted scope and exclusions, followed by `Plan: [docs/plan/<file>](plan/<file>)`. Other sprints change only to receive work explicitly moved out of this sprint. Keep the detailed interfaces in the plan, not the roadmap.

## 5. Verify and stop

Check links, heading/filename consistency, decision coverage, and the diff. Report the plan path, a 3–5-line summary, and remaining open questions. Do not implement, commit, or push.
