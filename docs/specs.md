# Design documents

Each spec in `superpowers/specs/` says why a part works as it does (written in Vietnamese). They are dated: where a
spec and the code differ, the code is right. **Bold** = read this one first for its area. Read one section, not the file:
`grep -n '^#' <spec>` lists the sections.

| Area | Spec | What it settles |
|---|---|---|
| What a reading is | [2026-11-23-sampled-counting](superpowers/specs/2026-11-23-sampled-counting-design.md) | The worker reads 30 s of stream every 5 minutes, and why |
|  | [2026-11-25-th-store-view](superpowers/specs/2026-11-25-th-store-view-design.md) | TH milk at the store camera's distance: one merged class, tiles of 1280 px |
|  | [2026-11-26-common-read-path](superpowers/specs/2026-11-26-common-read-path-design.md) | **One read path for every product group**: find, confirm, merge; duplicate boxes |
|  | [2026-11-30-slide-barbecue-fifth-flavour](superpowers/specs/2026-11-30-slide-barbecue-fifth-flavour-design.md) | The fifth Slide flavour; how to add a flavour |
|  | [2026-12-10-slide-top-edge](superpowers/specs/2026-12-10-slide-top-edge-design.md) | Boxes on the top edge of the frame are left out (`MILK_SLIDE_TOP_EDGE`) |
|  | [2026-12-22-sam3-count](superpowers/specs/2026-12-22-sam3-count-design.md) | SAM 3 counts the cans the live model misses, without a flavour (`MILK_SLIDE_FINDER`). Built 22/12/2026, not live |
|  | [2026-11-25-slide-fusion-gallery](superpowers/specs/2026-11-25-slide-fusion-gallery-design.md) | Reading a flavour from the colour gallery. The worker does not use it; the labelling loop does |
| What the website shows | [2026-11-24-dashboard-shelf-metrics](superpowers/specs/2026-11-24-dashboard-shelf-metrics-design.md) | **OSA, out of stock, restock**: definitions, opening hours, shelf plan, events |
|  | [2026-11-24-reliability](superpowers/specs/2026-11-24-reliability-design.md) | When the shelf is not seen, nothing is counted; photos of events; corrections |
|  | [2026-11-28-shelf-not-in-view](superpowers/specs/2026-11-28-shelf-not-in-view-design.md) | A product still in the frame keeps counting; one that cannot be seen is "not in view" |
|  | [2026-11-22-products-grouping-frame-viewer](superpowers/specs/2026-11-22-products-grouping-frame-viewer-design.md) | Products page: variants of one line grouped; the frame viewer |
|  | [2026-11-23-model-quality-page](superpowers/specs/2026-11-23-model-quality-page-design.md) | Model page: label frames, the 12 measures, live health. Its layout is now that of 2026-12-25-model-page |
|  | [2026-11-26-website-feature-review](superpowers/specs/2026-11-26-website-feature-review-design.md) | Which features viewers need and which the team needs |
|  | [2026-12-23-website-tidy](superpowers/specs/2026-12-23-website-tidy-design.md) | **Every page stays and is tidied inside**: one job a page, one wording a fact, shared parts, the order of releases. Live since 23/12/2026 |
|  | [2026-12-24-landing-page](superpowers/specs/2026-12-24-landing-page-design.md) | **The front page `/`**: a drawn shelf in front of the app, the way to log in, the box as one constant. Replaces section 4.8 of 2026-12-23 for `/`. Live since 25/12/2026 |
|  | [2026-12-25-label-team-desk](superpowers/specs/2026-12-25-label-team-desk-design.md) | **Label is the one place where the team works**: frames to label and ten alerts to review; the list of readings to check is gone, the Dashboard and Category are for looking only. Replaces section 4.5 of 2026-12-23. Live since 25/12/2026 |
|  | [2026-12-25-model-page](superpowers/specs/2026-12-25-model-page-design.md) | **The Model page: of 100 units, how many are counted right, where the rest is lost, and day by day**; a question with two photos when the count halves; the client's 12 measures move to a file. Replaces section 4.4 of 2026-12-23. Backend live since 26/12/2026; website built 26/12/2026, not released |
| Labels | [2026-12-02-label-studio](superpowers/specs/2026-12-02-label-studio-design.md) | **The label studio**: keeping answers through the day, what an answer changed. The page in front of it (5.6) and how it looks (5.7) are now those of 2026-12-25, sections 3 and 7 |
|  | [2026-11-28-blind-flavour-labels](superpowers/specs/2026-11-28-blind-flavour-labels-design.md) | Look-alike flavours are labelled without the model's name |
|  | [2026-11-29-missed-flavour-not-visible](superpowers/specs/2026-11-29-missed-flavour-not-visible-design.md) | Missed cans whose flavour cannot be seen; covered cans |
| The learning loop | [2026-11-27-operations-loop](superpowers/specs/2026-11-27-operations-loop-design.md) | **The whole loop**: releases, parallel run, put live, frames to label |
|  | [2026-11-29-operations-loop-part4-slow-loop](superpowers/specs/2026-11-29-operations-loop-part4-slow-loop-design.md) | **The slow loop**: when a run starts, its steps, gates 1 and C, the run's record |
|  | [2026-11-25-auto-label](superpowers/specs/2026-11-25-auto-label-design.md) | The auto-labeller: proposals, segments, the decision for each can, grey areas, gate 1 |
|  | [2026-12-02-self-labelling-loop](superpowers/specs/2026-12-02-self-labelling-loop-design.md) | No person or agent in the loop's steps: label-free check, ghost mask, closing old frames |
|  | [2026-12-09-robustness-data-first](superpowers/specs/2026-12-09-robustness-data-first-design.md) | The benchmark: frames, episodes, statistics |
|  | [2026-12-09-robustness-part2-label-loop](superpowers/specs/2026-12-09-robustness-part2-label-loop-design.md) | Cans the labels missed: what was measured and changed |
|  | [2026-12-09-robustness-part3-train-recipe](superpowers/specs/2026-12-09-robustness-part3-train-recipe-design.md) | Training recipe: closed-stall night frames, light copies, seeds |
| Machines | [2026-11-23-huyhoang-gpu-machine](superpowers/specs/2026-11-23-huyhoang-gpu-machine-design.md) | Moving the worker and training to the Windows GPU machine |

The implementation plans were removed on 16/12/2026; the git tag `archive/before-cleanup-20261216` has them, with the
former ECS pipeline (`infra/app.yml`, `infra/platform.yml`, `scripts/ci/`) and one-off scripts.

[NHAT-P01.md](NHAT-P01.md) is the backend's first design (21/11/2026): API contract, tables, access, costs.
