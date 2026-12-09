# Demeter — Product Requirements Document

Author: Edward Hartnett, Intelligent Data Design, Inc.

See also: [prfaq.md](prfaq.md) · [design.md](design.md) · [roadmap.md](roadmap.md)

## Problem statement

Public satellites image every farm on Earth several times a week, for free. Almost no farmer uses that data, because turning raw imagery into "is my field okay" requires remote-sensing expertise and infrastructure. Demeter converts public satellite observations into emailed alerts about crop health, flooding, and fire with no specialist in the loop.

## Target users

- **Primary:** individual farmers, anywhere on Earth, with a field they can locate on a map and an email address.
- **Secondary:** agronomists and co-op advisors monitoring fields on behalf of clients.

The product is crop-agnostic and global. There is no crop-type onboarding and no regional restriction beyond satellite coverage itself.

## User stories

1. As a farmer, I can create an account with an email address so my fields and alerts are saved.
2. As a farmer, I can draw or upload my field boundary on a map so Demeter knows what to watch.
3. As a farmer, I receive an email after each usable satellite pass when my field's condition changed significantly — including standing water from flooding or burn/thermal signatures from fire.
4. As a farmer, I can view my field's recent observations and alert history on the website so I can judge an alert in context.
5. As a farmer, I can delete my field or account so my data is removed.

## Functional requirements

| ID | Requirement | Priority |
|---|---|---|
| FR-1 | Account registration and login by email | Must (1.0) |
| FR-2 | Interactive map to draw/edit a polygon field boundary (GeoJSON stored server-side) | Must (1.0) |
| FR-3 | Automated acquisition of new Sentinel-1, Sentinel-2, Landsat 8/9, and MODIS scenes intersecting registered fields via STAC APIs and Copernicus Data Space | Must (1.0) |
| FR-4 | Per-field, per-pass embedding generation with Clay v1.5 | Must (1.0) |
| FR-5 | Change detection comparing each new observation to the field's rolling baseline, covering vegetation-condition, flood, and fire signatures | Must (1.0) |
| FR-6 | Email alert when change exceeds threshold, including a link to the field view | Must (1.0) |
| FR-7 | Web page per field showing observation timeline and current status | Must (1.0) |
| FR-8 | Advertising slots on website pages | Must (1.0) |
| FR-9 | Multiple fields per account | Should (post-1.0 candidate) |
| FR-10 | Historical trend charts per field | Should (post-1.0 candidate) |
| FR-11 | Public API for field status | Could (post-1.0) |

## Non-functional requirements

- **Latency:** alert email sent within 24 hours of a usable satellite pass over the field; best effort below that. (Decision: no tighter commitment for 1.0.)
- **Coverage:** global, all land areas covered by the committed sensors.
- **Scale:** designed to grow; 1.0 does not commit to a user-count target, but the ingestion pipeline must not require per-field manual steps.
- **Cost:** zero marginal data cost (public sources only); infrastructure sized for a free, ad-supported product.
- **Privacy:** field boundaries are private to the account; no sale or sharing of user field data.
- **Reliability:** missed passes are acceptable (reported as "no usable observation"); false or duplicate alerts are not.

## Non-goals (1.0)

- Yield prediction, commodity pricing, or market features.
- Machinery control, prescription maps, or variable-rate outputs.
- Paid/premium tiers, a public API, or SMS/push notifications (email only).
- Drone or on-farm sensor integration.
- Crop-type classification or crop-specific agronomic advice — alerts are condition changes, not diagnoses.
- Emergency or disaster-warning service — flood and fire alerts are informational field observations, not life-safety notifications, and carry no guaranteed lead time.
- Paid satellite data sources (Planet, Airbus, etc.).
- Sentinel-3/4/5/6, NISAR, SWOT ingestion — listed as "evaluated later" in [design.md](design.md).

## Success metrics

- A registered field produces a processed observation for every usable pass (≥90% pipeline completeness).
- Alert precision: in early field validation, the large majority of alerts correspond to a real, visible change in the field (validated in v0.4/v0.8).
- A new user can go from landing page to a watched field in under 10 minutes.
