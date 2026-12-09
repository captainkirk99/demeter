---
trigger: model_decision
---
# Demeter Local Verification

Run commands from the Demeter repository root, not a hard-coded machine path.

Demeter currently contains Markdown documentation and sprint plans only. No build system, Python package, test suite, or CI workflow exists yet. Do not report a successful build or test run when there is nothing to run.

For implementation work, first read the selected plan in `docs/plan/` and inspect the actual package and CI configuration. Use the commands and supported Python versions established there. The v0.2 sprint-1 plan introduces Python packaging and pytest; until implemented, those commands are planned, not available.

Use an isolated Python environment for dependencies. Do not assume packages in Ed's base conda environment are project requirements. Keep live STAC checks separate from offline tests, use bounded network retries, and never store signed asset URLs, credentials, or private field boundaries in fixtures or logs.

No CMake, Autotools, CTest, Fortran, HDF5 plugin paths, or system NetCDF installation is required by the current Demeter design. Add native build requirements only when a researched, approved sprint actually needs them.
