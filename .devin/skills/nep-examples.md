# Demeter Examples

This file retains its copied filename for existing references; its instructions apply to Demeter.

Examples demonstrate public-data ingestion and, in later sprints, chip generation, embeddings, and crop-health detection. Add them only as required by an approved sprint; no examples or application implementation exist at the documentation-only baseline.

- Use Python interfaces actually present in this repository. Do not invent C/Fortran wrappers, native plugins, or format handlers.
- Use a checked-in public, non-private example field and explicit time bounds. Never include account field boundaries or credentials.
- Keep downloads bounded. Read small raster windows rather than entire scenes when demonstrating access.
- Record provider, collection, item, asset key, observation interval, scale/offset, nodata, quality flags, and access limitations where relevant.
- Never persist signed URLs; sign immediately before access and redact credentials from diagnostics.
- Distinguish live examples from offline fixtures and tests. Use deterministic offline tests for normal CI.
- Follow the selected plan's file layout and verification commands. Use `Author: Edward Hartnett, Intelligent Data Design, Inc.` for required attribution in plain comments.
