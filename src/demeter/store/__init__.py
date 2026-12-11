"""Durable observation storage for embedding results, stdlib SQLite only.

The store persists usable ``demeter-embed run`` schema-1 records as versioned
observation rows so later time-series work can recover acquisition time,
sensor, scene identity, preprocessing contract, and quality evidence. It is
experiment storage, not a vector index, field registry, or alert state.

Clay has already run before ingest: this package stores its CLS values unchanged
except for the specified float32 binary encoding, and never imports or loads the
encoder. Provenance lets a later detector decide which observations can safely
be compared; storage itself does not produce crop-health or event scores.

Author: Edward Hartnett, Intelligent Data Design, Inc.
"""
