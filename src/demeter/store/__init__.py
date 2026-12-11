"""Durable observation storage for embedding results, stdlib SQLite only.

The store persists usable ``demeter-embed run`` schema-1 records as versioned
observation rows so later time-series work can recover acquisition time,
sensor, scene identity, preprocessing contract, and quality evidence. It is
experiment storage, not a vector index, field registry, or alert state.
"""
