"""Bounded STAC discovery and access probes, not production ingestion.

This package establishes which satellite metadata and raster assets can be
obtained for the public example area, with safe transport and timing evidence.
It does not initialize or run Clay. Catalog matches and tiny access probes
are prerequisites for, but not proof of, model-ready imagery; the separate
embedding package owns Sentinel-2 preprocessing and the frozen encoder path.

Author: Edward Hartnett, Intelligent Data Design, Inc.
"""
