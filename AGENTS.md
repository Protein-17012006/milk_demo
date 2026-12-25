# milk_demo: guide for agents

A CCTV camera over a shop's shelf; every 5 minutes the system reads which products stand there and how many, and a
website shows stock, out-of-stock events and reports. It also collects labels and retrains its own detector. This repo
is **public**. The team's decisions, partners and machine details are in a private vault, not here.

## Find your way (do this before opening files)

1. This file. Then only the part of `docs/architecture.md` you need (diagrams, data stores, who runs what).
2. `python scripts/code_map.py` lists the folders; `... code_map.py ops backend` gives one line per module;
   `... code_map.py backend/shelf.py` gives one file's functions with line ranges. Read those lines, not whole files.
3. `docs/specs.md` says which design document explains which part. Read a spec's section, not all of it.

| Folder | What | Runs on |
|---|---|---|
| `backend/` | Website backend. `api/handler.py` and `ingest/handler.py` are routers; routes live in `api_*.py`, `ingest_*.py`; shared rules sit beside them (`shelf`, `audit_scoring`, `keep`, `compare`...) | 2 AWS Lambdas, imports by bare name (a flat zip) |
| `frontend/` | Website: Next.js 16, static export. Logic in `lib/*.ts` with a test beside it; screens in `components/<page>/`; the front page is `landing/` | Amplify |
| `server/milk/` | The counting worker (`counter.py`) and the hub (`web/app.py`): one package, two programs | GPU machine; hub (EC2) |
| `ops/` | `runner.py` starts and switches releases; `cycle*.py` runs one training cycle; `close_frames.py`; `backup.py` (nightly copy to S3) | GPU machine, scheduled tasks |
| `training/store_view/` | Harvest, auto-labelling (`auto_label_*`), data set, training, gates, benchmark (`bench_*`) | GPU machine |
| `training/slide_synth/` | Blender renders of cans for training | GPU machine, by hand |
| `worker/` | Windows tasks and the guide of the counting machine | GPU machine |
| `infra/` | CloudFormation: `backend.yaml`, `base.yaml`, `server.yaml`, `server-start.yaml`, `gpu-access.yaml`; hub scripts | AWS Singapore |
| `scripts/` | `backend_release.py` and `website_release.py` (package, check, release, go back), `live_check.py` (the daily check, reads only), `code_map.py`, measuring tools | laptop |
| `.claude/` | For Claude Code: the `merge-code` skill, and the live commands that always ask a person first. Nothing else goes there: the repo is public | laptop |
| `tests/` | One file per module or per topic; `backend_loader.py` loads a Lambda, `backend_support.py` has the fixtures | laptop, CI |

| To change | Start at |
|---|---|
| An API route | the router `backend/api/handler.py`, then the `api_*.py` it names; `backend/openapi.yaml`; `frontend/lib/api.ts` + `api-types.ts` |
| What happens to a new capture | `backend/ingest/ingest_captures.py` |
| In stock / out of stock / not in view | `backend/shelf.py` (rules), `backend/ingest/ingest_shelf.py` (the 5-minute tick), `ingest_recompute.py` (past days after a new plan) |
| The e-mail when a camera goes quiet | `backend/ingest/ingest_watch.py` |
| What the GPU machine may do in AWS | `infra/gpu-access.yaml`: a program that makes a new AWS call needs it there first |
| Which frames people label | `backend/ingest/ingest_frames.py`, `backend/label_signals.py` |
| The front page `/` | `frontend/landing/README.md`: a page of its own in plain JavaScript, put in front of the app by the build |
| The numbers of the Model page | `backend/model_page.py` puts the page together from `model_score.py` (labelled photos), `model_days.py` (day by day, the three rules) and `model_photos.py` (which photos may be opened); the reads are in `backend/api/api_model_page.py` |
| A page of the website | `frontend/README.md` (shared parts), `frontend/components/<page>/`, its rules in the spec of 23/12 (`website-tidy`, section 3) |
| The label studio | `backend/api/api_label.py`, `backend/keep*.py`, `frontend/components/label/`, `frontend/lib/label-studio.ts` |
| How a can or carton is read | `server/milk/pipeline.py`, `slide_adapter.py`, `long_adapter.py`; the cans they miss: `finder.py`; settings of a release: `server/milk/release.py` |
| A step of the training loop | `ops/cycle_steps.py` (the list of steps), then the module the step runs |
| A gate | gate 1: `training/store_view/auto_label_gate.py`; gate C: `slide_gate.py` |

## Commands

```bash
# Python 3.12 environment: pip install -r requirements-dev.txt
python -m pytest -q -n auto --dist loadfile      # all tests, about 1.5 minutes; loadfile: test_web.py needs its order
python -m pytest -q tests/test_shelf.py          # while working: only the files of what you change
ruff check . && ruff format .
cd frontend && npm ci && npm test && npm run build && npx tsc --noEmit    # tsc needs one build first
```

## Rules

- **Live systems.** Any change to AWS, the website, the hub or the GPU machine needs the owner's OK for that exact
  change, at that time. An earlier OK does not carry over. Checks that only read are fine. How: `docs/runbook.md`.
- **Never:** pass `--tags` to the backend stack; update the hub stack without a change set (it can replace the hub);
  delete a bucket that holds Lambda code; run two counting workers at once; upgrade torch in the worker's venv;
  put this repo's `main` on the GPU machine without checking that its live release still loads.
- **Public repo.** No keys, passwords, IP addresses, account ids, bucket names, store images or model weights. Look at
  the whole diff before a push.
- **No invented data** on the website or in reports. A number on a page comes from the database.
- **No LLM step in the long-running pipeline** (worker, ops, training loop): agents help people build it, it runs alone.
- **Names that must stay:** the scheduled tasks and release files call modules by name (`milk.counter`, `ops.runner`,
  `ops.cycle`, `ops.close_frames`, `training.store_view.*`). Renaming one breaks the counting machine.
- `backend/` modules import each other by bare name and hold no third-party package but boto3.
- `server/milk/look.py` repeats the colour code of `training/store_view/slide_gallery.py` on purpose (the worker does
  not import training code); a test keeps them equal.

## Keeping it cheap to work in

- One session, one piece of work. Done, changing subject, or near 200,000 tokens: write down where you are, start anew.
- A small, clear change (three files or fewer): do it with its test, without a design, a plan or subagents.
- A subagent is for work of many calls. Give it paths, a commit range and the spec section, not pasted text.
- A module does one thing and stays under about 600 lines. When it grows past that, split it by topic, and move code
  without changing it in a commit of its own.
- Every module starts with a docstring whose first sentence says what it is: `code_map.py` prints it, a test checks it.
- Specs go in `docs/superpowers/specs/` with a line in `docs/specs.md`. A plan is a working paper: delete it when its
  branch is merged (git keeps it). Nothing generated goes into git.
- Changed a module, a flow or a release step? Update this file, `docs/architecture.md` or `docs/runbook.md` in the same
  branch. Decisions, releases and incidents go in the vault.
- **Reviewing:** `git diff --stat` first, then `git diff A..B -- <file>` for the files that matter. Do not write a whole
  branch's diff to a file and read it back; give a reviewer the commit range and the spec section.
- **Long output:** use `-q`, `tail`, `--stat`, `cut -c1-200`. Use Grep before Read, and give Read an offset and a limit.
