# Roadmap for Demeter - Global Crop Health, Flood, and Fire Monitoring Based on Public Data

Demeter is a learning project for understanding how to use Clay to process public
satellite imagery and obtain useful results for agriculture. The crop-monitoring
service is the motivating application: it gives the experiments a concrete path
from image discovery to field observations, change detection, and communication.
The main learning outcome is an inspectable, reproducible processing pipeline,
not merely a deployed website or a successful model invocation.

This roadmap assumes familiarity with embeddings, transformers, and LLMs. Its
explanations concentrate on the Earth-observation problems that surround model
inference: what the measurements mean, which pixels are usable, how sensor and
spatial differences affect inputs, and what evidence supports an agricultural
interpretation. Later UI, notification, and operations sprints exercise those
results in an application; they are not prerequisites for learning Clay inference.
Descriptions state intended work and learning goals, not completion claims.
See the README for current verification and blockers. The current public query
area covers much of California's Central Valley; older Kansas measurements
remain historical evidence, not validation of the California experiment.

## Version 0.1 - Getting Started

### Sprint 1 - Basic Docs and Project Goals

This sprint establishes the scientific and engineering question before choosing
an implementation: can a frozen general-purpose Earth-observation encoder help
identify agriculturally useful changes in repeated satellite observations?
Clay provides features, but the project must still define observations, quality
criteria, comparisons, and evidence for interpreting a change. Crop condition,
standing water, and fire effects provide concrete test cases without assuming
that a pretrained representation already solves any of them.

The documents distinguish the intended application from current capabilities
and separate committed sensors from possible future sources. For the learner,
this is the experiment specification: what would count as a useful result, which
claims need validation, and which infrastructure decisions can wait until the
image-processing path works.

Produce the project's written foundation: `docs/prfaq.md`, `docs/prd.md`, `docs/design.md`, and a full 10-version roadmap (0.1–1.0) with sprint-level goals. Committed scope: Clay v1.5 foundation model; core satellites Sentinel-1, Sentinel-2, Landsat 8/9, MODIS; data via STAC APIs (Planetary Computer, Earth Search) and Copernicus Data Space Ecosystem. Sentinel-3/4/5/6, NISAR, and SWOT are documented as "evaluated later," not committed. Out of scope: any implementation, web/infra technology choices, CI/packaging.
Plan: [docs/plan/v0.1-sprint1-basic-docs-and-project-goals.md](plan/v0.1-sprint1-basic-docs-and-project-goals.md)

## Version 0.2 - Data Ingestion Spike

### Sprint 1 - STAC Query Prototype

Before preparing model tensors, we need to learn what imagery can actually be
obtained for a location and time range. A STAC catalog describes scenes and
links to assets; a matching catalog item does not guarantee readable pixels,
coverage of the requested location, or usable observations. This sprint follows
those links far enough to read small raster windows and inspect spectral-band,
projection, radiometric, and quality metadata. It also distinguishes free
catalog access from free pixel access, including requester-pays restrictions.

The timing experiment asks when an acquired observation becomes discoverable,
not how quickly a model runs. Repeated polling provides first-seen bounds rather
than exact publication timestamps. Composite products require different time
semantics from individual satellite passes. These details matter downstream:
Clay cannot recover a missed observation, undo an incorrectly interpreted scale
factor, or make a multi-day composite into an instantaneous view of a field.

- Build an installable Python query/probe CLI for one public example polygon: Sentinel-2 L2A and Landsat 8/9 C2 L2 on Planetary Computer and Earth Search; two MODIS reflectance products on Planetary Computer.
- Inventory bands, quality metadata, observation windows, and access constraints; verify bounded reflectance/quality raster reads without paid fallback.
- Collect seven days of 15-minute first-seen observations; report publication bounds, outages, censoring, and MODIS composite-product lag separately.
- Add offline Python 3.13 PR tests and a manually triggered live smoke job; document evidence and the v0.3 handoff.
- Out of scope: Copernicus/Sentinel-1 (sprint 2), Clay chips/embeddings (v0.3), MODIS fusion (v0.8), and production ingestion (v0.9).
Plan: [docs/plan/v0.2-sprint1-stac-query-prototype.md](plan/v0.2-sprint1-stac-query-prototype.md)

### Sprint 2 - Copernicus Data Space Access

Sentinel-1 adds radar observations, which can remain available when clouds
obscure optical imagery. The immediate lesson is access and georeferencing,
not radar interpretation: discover an appropriate acquisition, authenticate
pixel reads with a free account, and determine whether a bounded chip can be
located correctly. VV and VH are radar polarization channels, not optical
colors; their metadata and physical meaning must be preserved.

This is also a test of library boundaries. A chipper needs sufficient spatial
metadata to map a geographic location to pixels; importing the library or
finding asset URLs is not enough. The experiment records whether stacchip can
handle the available GRD georeferencing or whether a separate reader is needed.
Even a successful raw GRD chip is not yet a Clay-ready radar input. Calibration,
terrain effects, units, and compatibility with the model's expected SAR inputs
belong to the later SAR integration work, not a silent conversion in this probe.

- Add CDSE (`stac.dataspace.copernicus.eu/v1`) `sentinel-1-grd` as a seventh probe route: anonymous IW catalog search, free-account S3 credentials via `CDSE_S3_*` env vars, bounded VV/VH raster reads over `vsis3`, and documented quota/rate-limit evidence.
- Empirically decide stacchip (`NoDataMaskChipIndexer` + chipper) vs a separate SAR reader by attempting a real GRD chip; record the outcome.
- Complete pydoc docstrings across `src/demeter/`; commit generated `docs/api/` with an index of all modules and CLI commands; CI regenerates and fails on drift; README links to it.
- Out of scope: Planetary Computer Sentinel-1/RTC alternatives, EW/SLC, terrain correction or dB conversion, Clay embeddings (v0.3), SAR pipeline and change detection (v0.7), production scheduling (v0.9).
Plan: [docs/plan/v0.2-sprint2-copernicus-data-space-access.md](plan/v0.2-sprint2-copernicus-data-space-access.md)

## Version 0.3 - Clay Embedding Pipeline

### Sprint 1 - Chip-to-Embedding Path

This sprint connects raster access to a reproducible frozen-encoder forward pass.
For someone familiar with text embeddings, the important difference is the input
contract: a satellite asset contains measured values on a geospatial grid, not
interchangeable image channels. Band identity, wavelength, radiometric units,
ground sample distance, nodata, and resampling all affect what reaches Clay.
A correctly shaped tensor can still represent the wrong physical measurements.

The first path uses Sentinel-2 surface-reflectance imagery from Earth Search.
Rather than downloading a complete scene or processing the whole Central Valley
query polygon, it reads one chip near the polygon's center. The chip has ten
spectral bands on a 256×256, 10 m grid, covering about 2.56 km on each side.
Visible, near-infrared, red-edge, and shortwave-infrared measurements expose
different properties of vegetation, water, and soil. Some originate at 20 m:
resampling aligns them to the 10 m grid but does not create finer spatial detail.
The reader masks nodata, applies metadata scale/offset, aligns bands, screens
scene classes such as clouds, and standardizes values for the pinned model.
The radiometric interpretation still needs validation against upstream training
preprocessing; readable pixels alone do not establish input correctness.

The frozen Clay v1.5 encoder receives the prepared spectral pixels, wavelengths,
and ground sample distance. This experiment fixes the output convention to the
1024-dimensional CLS token, rather than leaving pooling or normalization as an
unrecorded choice. Time and location conditioning are explicitly zero-filled
for this spike; actual acquisition time and chip center remain in provenance.
That choice must not be mistaken for encoding the true date and location into
the model. No training or fine-tuning is part of this sprint, and one context
chip is not yet an aggregate representation of a farmer's field.

The acceptance evidence is a genuinely usable chip producing finite,
reproducible CPU/GPU outputs, with the checkpoint, preprocessing, and input
provenance recorded. Benchmarks separate image acquisition, model loading, and
warm inference so a worker decision is based on the actual bottleneck. Storage
comes next; agricultural interpretation requires subsequent time-series and
validation work. Neither an embedding nor a difference between embeddings is,
by itself, a crop-health diagnosis. These are goals, not a claim that the
unfinished pipeline has passed them.

Planned deliverables:

- Add an optional installable Clay v1.5 CLI for one usable Earth Search Sentinel-2 Collection 1 chip over the public example AOI.
- Use bounded Rasterio reads, explicit ten-band preprocessing and quality checks, and one 1024-value CLS-token embedding with unsigned provenance.
- Benchmark real-chip CPU and local RTX 3060 inference; record cost assumptions and select a provisional worker strategy without deploying infrastructure.
- Preserve lightweight STAC installation and Python 3.13-only offline CI; keep weights, imagery, and GPU/live checks out of PR tests.
- Out of scope: unfinished v0.2 gates, durable storage (sprint 2), detection (v0.4), SAR (v0.7), and production workers (v0.9).
Plan: [docs/plan/v0.3-sprint1-chip-to-embedding-path.md](plan/v0.3-sprint1-chip-to-embedding-path.md)

### Sprint 2 - Embedding Store

A time-series experiment needs more than saved vectors. To compare observations,
we must recover where the pixels came from, when they were acquired, which sensor
and processing contract were used, and whether quality checks passed. Otherwise
a preprocessing change or a shifted footprint can look like agricultural change.
This sprint turns the single-chip result into a persisted observation record
with explicit identity and provenance.

The storage decision supports reproducible experiments, not a requirement to
build a retrieval-augmented application or introduce a vector database for its
own sake. Chronological queries and traceability are essential; vector search
is a separate workload choice. The per-field schema must make the represented
footprint explicit: associating a context chip with a field does not make its
CLS vector a field-only average. Field-level sampling and aggregation require
an explicit method rather than an assumption hidden in storage.

- Add a stdlib-only `demeter.store` SQLite package: versioned migration runner, minimal `fields` table seeded with the public AOI, and an `observations` table carrying full chip provenance, quality flags, contract identifiers, and the 1024-d vector as a float32 blob.
- Unique key `(field_id, platform, item_id, preprocessing_version)`; identical re-ingest is a no-op, conflicting content is rejected, never upserted.
- New `demeter-store` CLI (`init`, `ingest`, `list`); extends pydoc discovery to all subpackages; no new dependencies, CI services, or Postgres/pgvector (deferred to v0.5/v0.9 reconsideration).
- Out of scope: vector search, field registry/accounts (v0.5), baselines and detection (v0.4), non-Sentinel-2 ingest (v0.7/v0.8), backfill of disposable sprint-1 outputs, production durability (v0.9).
Plan: [docs/plan/v0.3-sprint2-embedding-store.md](plan/v0.3-sprint2-embedding-store.md)

## Version 0.4 - Change Detection Baseline (Crop Health, Flood, Fire)

### Sprint 1 - Change Detection

This is the transition from feature extraction to an agricultural hypothesis.
The experiment compares an observation with a field's history and asks whether
the change is meaningful, rather than treating every vector movement as an event.
Seasonal growth, harvest, soil exposure, view conditions, and remaining cloud
contamination can all change an optical scene without indicating crop stress.
The comparison method and baseline must therefore be tested against such cases.

Spectral indices provide independent, interpretable reference signals derived
from the imagery, not decoded from individual embedding dimensions. For example,
NDVI compares near-infrared and red reflectance; water and burn indices use other
band combinations. Agreement with an index can support an interpretation but
is not sufficient ground truth. Known events and unchanged controls are needed
to assess whether Clay-based features add useful information. Thresholds and
baseline statistics must avoid using future observations when evaluating an
earlier detection, or apparent accuracy can be inflated by temporal leakage.

- Build rolling per-field baseline statistics over embedding time series.
- Implement detectors that flag significant change across three event families: vegetation-condition change, flooding, and fire; validate against NDVI, water/flood indices, and SWIR burn indices on known events (drought, flood, wildfire) over test fields.

### Sprint 2 - Alert Semantics

A detector score is an experimental measurement; an alert is a claim made to a
person. This sprint defines the mapping between them: which event family is
supported, which observation triggered it, what uncertainty remains, and when a
repeat observation should count as the same event. A large embedding distance
does not identify a cause such as disease, drought, or irrigation failure.
Messages must not imply that level of diagnosis without separate evidence.

For learning purposes, this is where false positives become concrete. Inspect
examples that would have notified a farmer, compare them with imagery and event
evidence, and test suppression rules against repeated acquisitions or retries.
Precision concerns the fraction of reported events that are supported; silence
also needs context, since no usable observation is different from an observation
showing no detected change. These semantics give the later UI and email stages
a stable interpretation to present instead of exposing an unexplained score.

- Define what an alert says (plain-language change summary with the detected event family: crop health, flood, or fire) and suppression rules (one alert per field per pass, dedup of repeated changes).
- Precision target: alerts correspond to real, visible change in validation set.

## Version 0.5 - Field-Selection Web UI

### Sprint 1 - Accounts and Map

The public polygon makes initial experiments reproducible, but agricultural
questions concern particular fields. This sprint introduces user-selected
geometries and their ownership. It makes the spatial part of the model pipeline
visible: which satellite scenes intersect a field, which chip locations represent
it, and how much surrounding land enters the model's context. Small or irregular
fields may occupy only part of a chip, so the drawn boundary must not be confused
with an exact model segmentation mask.

Accounts, geographic coordinates, and field storage support that experiment;
they do not alter Clay's weights or solve field-level aggregation. Private field
boundaries also introduce a different data-handling obligation from the public
test area. The map workflow should preserve the distinction between the private
geometry used to request observations and the sanitized evidence suitable for
sharing in a learning repository.

- Email-based signup/login; PostGIS field registry; Leaflet/OpenLayers map for drawing a polygon field.

### Sprint 2 - Field Pages

A field page is an inspection surface for the pipeline, not just a dashboard.
It should let a learner connect a date and sensor to the available observation,
quality information, and any reported change. A time-series gap may reflect
clouds, missing coverage, delayed publication, or processing failure; drawing a
continuous curve without that context would hide limitations of the evidence.

The educational question is whether someone can trace an apparent event back
to its inputs and distinguish a model result from an interpretation. The page
must not present an arbitrary embedding component as a named crop measurement,
or imply that a larger change score always means worse crop health. Timeline
and status presentation exercise the observation and alert semantics defined in
earlier sprints. Advertising is part of the motivating service design, not part
of the image-processing method or a prerequisite for using Clay.

- Per-field page: map, observation timeline, current status; ad slots in the layout.

## Version 0.6 - Notifications

### Sprint 1 - Email Pipeline

Email tests whether the experimental result can be communicated without losing
its qualifications. A useful message identifies the field, acquisition date,
event interpretation, and a route back to the supporting observation. Sensor
acquisition time, catalog discovery time, inference time, and delivery time are
different timestamps; a newly delivered message need not describe a newly
acquired image.

This sprint consumes the detector and alert semantics rather than asking Clay
to generate an agronomic narrative. There is no requirement to add an LLM to
explain a vector. Templates keep statements tied to the evidence actually
produced by the pipeline. Delivery retries and duplicate suppression matter
because repeated emails can make one satellite observation appear to be several
independent confirmations. These are informational observations, not guaranteed
lead-time warnings for floods or fires.

- Pick an email delivery path; send templated alert emails wired to the change detector.

### Sprint 2 - End-to-End Wiring

Individual components passing in isolation does not establish a working remote-
sensing experiment. This sprint traces a small set of fields through discovery,
quality screening, input preparation, Clay inference, persistence, detection,
and notification. Each stage should refer to the same observation identity so
we can explain both a produced alert and the absence of one.

Measure the separate delays rather than reporting only encoder latency. Waiting
for a usable optical pass or a catalog publication may dominate a fast GPU
forward pass. Replaying an observation should not create a second independent
event, and a failed quality gate should not silently become a normal-looking
record. This first connected demonstration uses the supported optical path;
SAR fusion and broader multi-sensor claims still depend on later sprints. The
learning outcome is a traceable result, not proof of global coverage or alert
accuracy from one successful email.

- Connect ingestion → embedding → detection → email for a small set of test fields; measure pass-to-email latency.

## Version 0.7 - SAR Integration

### Sprint 1 - Sentinel-1 Pipeline

Radar offers observations through clouds, but it is not an optical channel
substitution. Sentinel-1 VV/VH measurements depend on scattering geometry and
surface properties such as moisture, roughness, and vegetation structure.
Speckle, incidence angle, orbit geometry, and terrain can complicate comparisons.
A raw GRD amplitude window from the access spike does not establish a compatible
input distribution for Clay.

This sprint must work through the SAR preprocessing contract: required
calibration, georeferencing and terrain treatment, units, channel order, and
normalization must be reconciled with the pinned encoder's expected inputs.
Do not assume converting values to decibels alone solves that problem. Then test
repeatability and event/control cases to establish whether the resulting
embeddings support useful change detection. Clay's multi-sensor design motivates
the experiment; it does not eliminate sensor-specific preprocessing or validate
agricultural interpretations automatically.

- Sentinel-1 GRD chips through Clay; verify embeddings are usable for change detection.
- Graceful degradation: SAR-only alerts during cloudy periods.

### Sprint 2 - Fusion Rules

Optical and radar observations describe different physical responses and usually
arrive at different times. This sprint asks how to combine their evidence in a
field history without pretending they are simultaneous or interchangeable.
Putting outputs in the same embedding dimension does not establish a calibrated
cross-sensor distance metric, so direct vector averaging or applying one
threshold to every sensor pair requires evidence, not just matching shapes.

Start from the independently validated sensor paths and define what agreement,
disagreement, and missing data mean. An optical water signal and a radar change
may strengthen a flood interpretation, but radar absence or a cloudy optical
scene must not be treated as evidence of no flood. Compare the chosen fusion
rules with the single-sensor results so their contribution is measurable. This
is evidence integration for the detector, not an assumption that a foundation
model has already fused the field's entire history.

- Combine optical and SAR observations in one field timeline and baseline.

## Version 0.8 - Multi-Sensor Accuracy

### Sprint 1 - Validation

A visually convincing example is useful for debugging, not a general accuracy
claim. This sprint tests whether the processing and detection choices survive
different crop calendars, field sizes, regions, management practices, and event
types. Harvest and normal seasonal change are particularly important controls
for a system intended to report unusual crop-condition changes.

Keep evaluation fields and periods separate from those used to choose
thresholds, and inspect errors by sensor and data quality. Compare the Clay-based
method with simpler spectral-index baselines to learn what the representation
actually contributes. Event evidence should be independent where possible;
reusing the same index as both a detector input and its sole ground-truth label
would make validation circular. Broader validation does not silently add a new
sensor adapter: Landsat remains a committed source, but its model-ready path
still needs an explicit implementation plan before it can enter these tests.

- Broad validation over diverse fields/regions/crop types, including documented flood and fire events; tune thresholds; measure false-alert rate per event family.

### Sprint 2 - MODIS Gap-Filling

MODIS illustrates why multi-sensor support is not just an encoder API problem.
Its coarser pixels may contain several fields and non-crop land, so they cannot
resolve the same spatial question as a Sentinel-2 chip. The currently cataloged
products also have temporal support beyond a single pass: MOD09A1 is an 8-day
reflectance composite, while daily-produced MCD43A4 NBAR uses a 16-day retrieval
window. Daily publication is not equivalent to a fresh daily measurement of a
particular field.

This sprint evaluates those products as regional context or baseline support
between usable higher-resolution observations. It must preserve observation
windows and quality information rather than assigning a composite to an
invented instantaneous acquisition. Resampling a coarse raster cannot recover
field-scale detail, and combining sensors must not turn missing fine-resolution
measurements into fabricated observations. The useful result is evidence that
context improves an agricultural inference, with its spatial and temporal
limitations still visible.

- Use quality-screened MODIS products for context and baseline support between Sentinel revisits, preserving composite/retrieval windows rather than treating daily publication as a single daily pass.

## Version 0.9 - Hardening and Beta

### Sprint 1 - Scale and Reliability

Once the small experiment works, scaling tests whether its assumptions remain
valid across many fields and repeated acquisitions. Overlapping fields may
share source imagery, while repeated model loading or redundant raster reads
can dominate cost. Earlier CPU/GPU measurements provide a starting point, but
actual scheduling, data access, and quality rejection determine useful
observations per unit of compute.

Operational correctness is also scientific correctness here. Retries must not
duplicate observations, partial reads must not produce accepted tensors, and
unavailable imagery must remain distinguishable from a negative detection.
Checkpoint and preprocessing versions must stay traceable when results are
recomputed. The learning goal is to preserve the meaning and reproducibility
of the small pipeline as workload grows, not to add distributed infrastructure
before measurements show a need.

- Ingestion at scale for a beta cohort; monitoring, retries, and "no usable observation" reporting.

### Sprint 2 - Beta

A small user study tests whether the system's observations answer a meaningful
agricultural question and whether the evidence is understandable. A farmer may
recognize an apparent anomaly as irrigation, harvest, or a boundary error that
was not obvious from model outputs. That feedback can reveal weaknesses in
sampling, quality screening, baselines, or presentation; not every reported
problem calls for a different encoder or model fine-tuning.

Separate usability findings from validation labels. A user understanding an
alert does not prove it is correct, and a convenient onboarding flow does not
establish detector precision. Review how people distinguish missing data from
stable conditions and how they interpret uncertainty. Any new labels used to
adjust the method need provenance and a later independent evaluation. This
closes the loop between technical experiments and actual agricultural use
without turning anecdotal approval into a performance claim.

- Private beta with real users; fix onboarding friction; confirm <10 minute landing-to-watched-field flow.

## Version 1.0 - Launch

### Sprint 1 - Launch Readiness

The intended public application packages the learning path into a repeatable
workflow: select a field, acquire supported observations, prepare sensor-correct
inputs, run the pinned Clay encoder, compare against validated baselines, and
inspect or receive supported change notices. Readiness means documenting which
sensors, processing paths, and interpretations actually passed their gates,
rather than inferring capability from the list of sources or Clay's training
coverage.

For this project as a learning tool, a reader should also be able to reproduce
the experiments and see where the method fails. Examples need enough provenance
to connect inputs to results without distributing private field boundaries or
credentials. Public release and advertising belong to the motivating service;
they do not substitute for reproducible inference, honest accuracy evidence,
or clear limitations. Crop-condition observations remain distinct from causal
agronomic diagnoses and emergency warnings.

- Public launch of basic functionality: register, draw a field, receive email alerts per usable pass.
- Advertising live on site; docs and support path in place.

### Sprint 2 - Post-Launch

After the initial workflow is established, new results should remain comparable
and explainable as data products, dependencies, checkpoints, or preprocessing
change. A representation shift caused by a software upgrade must not be reported
as a field event. Reprocessing and method revisions need explicit versioning,
repeatable checks, and a record of which observations were affected.

The runbook and feedback backlog turn discoveries into new experiments: identify
a limitation, state a hypothesis, choose an evaluation set and baseline, then
measure whether the change improves an agricultural result. More sensors, field
aggregation methods, fine-tuning, or richer interfaces should enter through
that process rather than being assumed necessary. The continuing value of
Demeter is the accumulated understanding of when Clay helps, when simpler
methods suffice, and which remote-sensing uncertainties remain unresolved.

- Operational runbook, feedback triage, and backlog grooming for post-1.0 (multi-field accounts, trend charts, API).
