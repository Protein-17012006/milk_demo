# Architecture

State of 16/12/2026, checked against the code and the live stacks. The diagrams are Mermaid text: edit them here, in the
same branch as the change they describe. Design reasons are in the specs ([specs.md](specs.md)).

1. [The system](#1-the-system) · 2. [One reading](#2-one-reading) · 3. [How the model learns](#3-how-the-model-learns) ·
4. [The code](#4-the-code) · 5. [Where data lives](#5-where-data-lives)

## 1. The system

AWS relays the camera, stores and serves data. Counting and training run on the team's GPU machine.

```mermaid
flowchart LR
  cam["Store camera<br/>2560x1440, RTSP"]

  subgraph aws["AWS Singapore"]
    subgraph hubbox["Hub: one EC2, on 05:45 to 23:00"]
      mtx["MediaMTX<br/>stream relay"]
      hub["milk.web<br/>receives results"]
    end
    s3hub[("S3 hub bucket<br/>frames, results, kept")]
    sqs["SQS"]
    ingest["Ingest Lambda"]
    ddb[("DynamoDB<br/>12 tables")]
    s3an[("S3 analytics bucket<br/>CV Output, photos")]
    api["API Lambda<br/>behind WAF + API Gateway"]
    cog["Cognito + MFA"]
    amp["Amplify<br/>static website"]
  end

  subgraph gpu["GPU machine (Windows)"]
    worker["milk-worker<br/>milk.counter"]
    runner["milk-ops<br/>ops.runner, every minute"]
    harvest["milk-harvest<br/>daily 12:30"]
    cycle["ops.cycle<br/>training run"]
    rel[("releases/<br/>live.json")]
  end

  people(["Viewers and the team"])

  cam -->|RTSP| mtx
  mtx -->|"RTSPS, 30 s every 5 min"| worker
  worker -->|"HTTPS: counts, frames with people blurred"| hub
  hub --> s3hub
  s3hub -->|new result file| sqs --> ingest
  ingest --> ddb
  ingest --> s3an
  api <--> ddb
  api --> s3an
  amp -->|page files| people
  people -->|sign in| cog
  people -->|"REST /v1, from the browser"| api
  rel --> worker
  runner <--> rel
  runner -->|starts| cycle
  runner <-->|requests, status| ddb
  harvest --> s3hub
  cycle -->|new release folder| rel
```

- **Schedules.** EventBridge runs the ingest Lambda every 5 minutes (the shelf tick) and every hour (official capture,
  frames to label, model health). The hub starts at 05:45 and stops at 23:00, Vietnam time.
- **What the store site needs:** only the camera. The hub pulls its stream while someone reads it.
- **Two ways for results.** Without `MILK_RESULTS_BUCKET` the worker sends them to the hub with a token, and the hub
  writes to S3 (as drawn). With it the worker writes the same files to S3 itself (`server/milk/results.py`).
- **The GPU machine's AWS user** (`infra/gpu-access.yaml`, profile `milk`) may only do what its programs do: read and
  write the labelling tables, read frames, write captures, review frames and its backup. It cannot write where the
  Lambda packages are.
- **When something goes quiet:** the five-minute tick e-mails when a store has sent no capture for 20 minutes in
  opening hours (`ingest_watch.py`); alarms in `infra/backend.yaml` cover the tick itself, its errors and the
  dead-letter queue.

## 2. One reading

```mermaid
flowchart TD
  w["Window: 30 s of stream every 5 min<br/>sampling.py, stream.py"] --> f["Newest frame"]
  f --> m["long_adapter: milk cartons<br/>detector + look-up database"]
  f --> s["slide_adapter: Slide cans, 5 flavours<br/>one detector; boxes on the frame's top edge left out"]
  m --> j["pipeline.py: one list of boxes,<br/>no object counted twice"]
  s --> j
  j --> c["Count per product; flags:<br/>low confidence, unrecognised"]
  f --> d["display.py: is the cabinet in view?"]
  j -.->|"release setting MILK_SLIDE_FINDER"| x["finder.py: cans SAM 3 sees in the cabinet zone<br/>and the models miss; no flavour"]
  x -.->|"extra_cans, a field of its own"| h
  c --> p["privacy.py: people and faces blurred"]
  d --> p
  p -->|3 or 4 captures a window| h["Hub, then S3"]
  h --> i["ingest_captures.py<br/>names from the SKU Master, no capture twice"]
  i --> l["Latest stock:<br/>lower median of the last 3 captures"]
  i --> q["Review queue: flagged readings"]
  l --> t["ingest_shelf.py, every 5 min, rules in shelf.py"]
  t --> v{"Shelf in view?"}
  v -->|no| n["Not in view: nothing is measured, never a 0"]
  v -->|yes| o["In stock, low, out of stock<br/>events with photos; hour and day rollups"]
  o --> web["Website: Home, Dashboard, Category"]
  n --> web
```

- The live release on 16/12/2026 is `long-store-v1-det+slide-r1-topedge-20261210`. `releases/live.json` on the GPU
  machine is the truth, and the Model page shows it.
- Every capture keeps the release's name in `model_version`, so numbers can be compared before and after a change.
- A **candidate** release reads the same stored frames after each window. Its results are kept apart and never shown as
  stock (`candidate.py`, `backend/compare.py`).
- **Cans the models miss.** When the live release sets `MILK_SLIDE_FINDER=sam3`, the worker starts a second process
  (`training/store_view/sam3_serve.py`, in `.venv-sam3`) and shows it the cabinet zone of each capture it saves. Its count
  has no flavour: the backend adds it to "units that matched no SKU" and to nothing else. Without an answer in 3 s the
  capture goes on without it. Why: [the design](superpowers/specs/2026-12-22-sam3-count-design.md).

## 3. How the model learns

```mermaid
flowchart TD
  live["Live release counts"] --> pick["ingest_frames.py, each camera-hour:<br/>1 scoring frame AUD, 1 teaching frame TRN;<br/>CMP frames while a candidate runs"]
  pick --> lab["People label in the label studio<br/>names of look-alike flavours hidden"]
  lab --> score["model_score.py: the Model page's numbers<br/>AUD frames are never trained on"]
  lab --> start{"14 days since the last run,<br/>or 300 new clean labels"}
  start -->|ops.runner| s1["Stage 1: gather frames, propose cans at night,<br/>decide them with the colour gallery"]
  s1 --> g1{"Gate 1: are the machine's<br/>own labels right?"}
  g1 -->|no| stop["Stopped, with the reason,<br/>on the Model page"]
  g1 -->|yes| rev["A few review frames to people<br/>(setting review_cap)"]
  rev --> s2["Stage 2, at night: write labels,<br/>build the set, train from the live weights"]
  s2 --> gc{"Gate C: not worse<br/>than the live model?"}
  gc -->|no| stop
  gc -->|yes| cand["New release folder:<br/>runs beside the live one for days"]
  cand --> ver["Model page: verdict from<br/>the frames people scored"]
  ver --> adm{"Team admin"}
  adm -->|Put live| live
  adm -->|Discard| stop
```

- Nothing goes live by itself, and no step calls a language model.
- The steps of both stages are listed in `ops/cycle_steps.py`; a run's files are described in `worker/README.md`.
- Cans are proposed by two sources: the live Slide detector (boxes and flavours) and one that only finds boxes, YOLOE or
  SAM 3 (`proposers.py`, `sam3_boxes.py`, setting `box_source`).
- Switches are in `training/<camera>/settings.json` on the GPU machine; defaults in `training/store_view/cameras/`.
- The benchmark (`training/store_view/bench_*.py`) compares any two detectors on labelled frames, outside the loop.

## 4. The code

Arrows mean "imports". `python scripts/code_map.py <folder>` prints every module with what it does.

```mermaid
flowchart LR
  subgraph lambdas["backend/ (2 Lambdas)"]
    ah["api/handler.py<br/>router"] --> ar["api/api_*.py"]
    ih["ingest/handler.py<br/>router"] --> ir["ingest/ingest_*.py"]
    ar --> rules["shared rules: common, shelf,<br/>audit_scoring, compare, keep,<br/>model_health, label_*"]
    ir --> rules
  end
  subgraph machine["GPU machine"]
    ops["ops/<br/>runner, decide, cycle_*"] --> tsv["training/store_view/"]
    ops --> milk["server/milk/"]
    tsv --> milk
  end
  ops --> rules
  tsv --> rules
  fe["frontend/lib/api.ts"] -. REST .-> ah
```

- `frontend/`: a page in `app/` shows one component of `components/<page>/`, built from `components/ui` and `common`; what
  it computes is in `lib/*.ts`, which has no React and has tests. Home, Dashboard and Category read the same
  `GET /products` once a minute and draw it with the same parts, so they cannot say different things.
- `frontend/landing/`: the front page `/`, plain JavaScript and three.js without React. The build puts it in front of the pages of
  the app; it asks the API nothing, and hands only the light (`sessionStorage`) to `/login/`.
- `server/milk/` never imports `ops` or `training`.

## 5. Where data lives

| Store | Holds | Kept |
|---|---|---|
| S3 hub bucket | `frames/` (blurred), `results/` (one JSON per capture) | kept since 23/12/2026 (the two expiry rules of `infra/base.yaml` are off) |
| DynamoDB `captures`, `latest-stock`, `review-queue`, `corrections` | Readings, stock now, flagged readings, people's corrections (one per reading; a withdrawn one stays) | captures expire |
| DynamoDB `shelf`, `shelf-events` | 5-minute checks (15 days), hour and day rollups (90 days), events with people's verdicts; the state of the shelf, and where the tray's edge runs in the photo (`tray#<camera>`), which stay | expire |
| DynamoDB `audits` | Frames to label and their answers (`AUD-`, `TRN-`, `CMP-`, `REV-`) | kept |
| DynamoDB `model-versions`, `model-health` | Releases, what each one changed and since when it is live, requests (row `#state`); hourly health, with both releases' boxes while a candidate runs | health expires |
| DynamoDB `sku-master`, `store-list`, `user-prefs` | Catalogue, stores and cameras, settings | kept |
| S3 analytics bucket | CV Output and Capture Log (one official capture an hour), event photos, frames to label | photos 90 days |
| S3 analytics bucket, `releases/` | Lambda packages (stack parameter `CodeBucket`) | kept |
| S3 analytics bucket, `backup/gpu/` | What the GPU machine alone holds, every night (`ops/backup.py`) | kept; replaced files 30 days |
| GPU machine | `releases/`, `training/<camera>/` (frames, proposals, runs, held-out days) | kept |

What an answer carries depends on who asks. Team accounts get the model's alias, confidence and flags, the review queue
(no page of the website shows it since the design of 25/12/2026) and what was answered; other accounts get named fields only (`api/api_products.py`, `openapi.yaml`). What a person said
about a reading is in `api/api_answers.py`: it belongs to that reading, and the last answer counts.

The Model page is one call, `GET /model/page`: labelled frames say how many of 100 units are counted right and where the
rest is lost, hourly health and the rollups say how each day went. Past days are read only from what is kept 90 days or
for good, never from the 5-minute checks, so the page stays as it is when the camera is off. `GET /model/photos` gives
the marks and the pictures behind the numbers, and keeps back every frame that would tell a labeller an answer
(`backend/model_photos.py`). The 12 measures are a file the page makes when asked, from `GET /model/summary`; who labels
like whom is on Label, for team admins. Why: [the design](superpowers/specs/2026-12-25-model-page-design.md).

Formats: CV Output and Capture Log follow Datagent's Data Dictionary (`server/milk/cvoutput.py`, `backend/common.py`).
The backend's first design, with table contracts and reasons, is [NHAT-P01.md](NHAT-P01.md) (21/11/2026).
