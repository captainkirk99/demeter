# Demeter — Press Release and FAQ

Author: Edward Hartnett, Intelligent Data Design, Inc.

## Press Release

**FOR IMMEDIATE RELEASE**

**Demeter Turns Free Satellite Data Into Free Crop Health, Flood, and Fire Alerts for Every Farmer on Earth**

*Intelligent Data Design, Inc. today announced Demeter, a free web service that watches any field on Earth from orbit and emails the farmer when crop health changes, water floods the field, or fire burns it.*

Every five days, on average, a public satellite passes over every farm on Earth. Sentinel-2 sees leaf chlorophyll at 10-meter resolution. Sentinel-1 sees through clouds with radar. Landsat adds a 50-year historical baseline. Until now, turning that firehose of public data into an answer to a simple question — *"how is my field doing?"* — required a remote-sensing specialist and a computing budget.

Demeter closes that gap. A farmer visits the website, draws their field on a map, and enters an email address. From then on, each new satellite pass over that field is processed by Clay v1.5, an open Earth-observation foundation model that converts raw imagery into a compact mathematical fingerprint of the land. Demeter compares each pass to the field's baseline and emails the farmer when something changes: stress from drought, disease, or pests, standing water from flooding, or the burn signature of a fire — often days before it is visible from the ground.

The service is free, supported by advertising. It works anywhere on Earth, for any crop, using only public data from ESA and NASA missions — no drones, no sensors, no subscriptions.

"Public space agencies have already paid for the eyes in the sky," said Edward Hartnett of Intelligent Data Design, Inc. "Demeter just points them at a field and explains what they see."

Demeter is built on the Clay Foundation Model v1.5 and imagery from the Sentinel, Landsat, and MODIS missions, accessed through public STAC catalogs and the Copernicus Data Space Ecosystem.

## FAQ

### Customer questions

**What does Demeter cost?**
Nothing. The product is free and supported by advertising shown on the website.

**What do I need to use it?**
An email address and the ability to draw your field on a map. No app install, no hardware, no agronomy knowledge.

**How quickly will I hear about a problem?**
Alerts go out by email after each usable satellite pass over your field — typically within a day of the pass, subject to cloud cover for optical sensors. Sentinel-1 radar can see through clouds and fills many of the gaps.

**Does it work for my crop?**
Yes. Demeter is crop-agnostic. It measures vegetation condition relative to your field's own history, not against a crop-specific model, so it works for corn, wheat, vineyards, pasture, or anything else that grows.

**Does it work outside the United States?**
Yes. Sentinel and Landsat coverage is global, and the product is designed for the whole Earth from day one.

**What exactly is an alert?**
An email telling you that the satellite signature of your field changed significantly versus its baseline — for example a drop in greenness consistent with water stress, new standing water consistent with flooding, or the char and thermal signature of a recent burn — with a link to view the field and the imagery behind the alert.

**Can Demeter warn me about floods or wildfires?**
It can tell you when your field's signature shows flooding or fire effects, including Sentinel-1 radar detection of floodwater through clouds. It is not an emergency-warning system: alerts arrive after a usable satellite pass, not in real time, so it supplements rather than replaces local warnings.

**Who owns my field data?**
You do. Your field boundaries are used only to fetch and process imagery for your account.

### Internal questions

**Why the Clay Foundation Model?**
Clay v1.5 is a sensor-agnostic masked autoencoder trained on 70 million globally distributed image chips. One frozen checkpoint embeds Sentinel-1 SAR, Sentinel-2, Landsat, and MODIS imagery without per-sensor retraining, which lets a small team cover multiple satellites. It is Apache-2.0 licensed, and its weights are freely downloadable.

**Why these satellites and not others?**
Sentinel-1 (SAR, cloud-penetrating), Sentinel-2 (10 m optical), Landsat 8/9 (30 m optical with deep history), and MODIS (daily 500 m context) cover global agriculture with free, well-documented near-real-time feeds — and all are natively supported by Clay v1.5. Sentinel-3/4/5/6 are ocean/atmosphere missions of marginal crop value; NISAR and SWOT are promising but unproven for this use case. They are listed as "evaluated later" in the design doc.

**Where does the data come from and what does it cost?**
Public STAC APIs — Microsoft Planetary Computer and Earth Search on AWS — plus the Copernicus Data Space Ecosystem for Sentinel-1. All are free; the licensing permits derived products and redistribution.

**How does the product make money?**
Advertising on the website. Possible later revenue (API access, enterprise dashboards) is out of scope for 1.0.

**What is the biggest technical risk?**
Turning embeddings into a reliable "field changed" signal that does not spam farmers with false alarms. That is why a dedicated sprint (v0.4) builds and validates the change-detection baseline before the notification pipeline ships.

**Who are the competitors?**
Commercial precision-ag platforms (e.g., EOS Data Analytics, Planet subscriptions) sell similar monitoring for a fee. Demeter's differentiation is free access, crop-agnostic operation, and zero hardware.

### Anticipated objections

**"Free satellite monitoring already exists."**
True — Sentinel Hub EO Browser and similar tools let specialists look at imagery. Demeter differs by pushing interpreted alerts to a farmer's inbox, not waiting for them to pull pixels.

**"Clouds will make optical data useless."**
Sentinel-1 SAR provides cloud-independent coverage, and alerts degrade gracefully to "no usable observation this pass" rather than silence or false alarms.

**"Foundation model embeddings are not a health index."**
Correct — embeddings are the intermediate representation. The alert signal is a change-detection layer on top, validated against known vegetation indices (NDVI et al.) for crop health and water/burn indices for flood and fire during v0.4 and v0.8.
