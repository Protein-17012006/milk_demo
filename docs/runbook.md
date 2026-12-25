# Runbook

How to test and release each part. Every step marked **live** changes a running system: it needs the owner's OK for that
exact release, at that time. Names of buckets, apps and machines are not in this public repo; the team's vault has them,
with the history of releases and the incidents behind these rules.

## Before any release

1. The branch is merged into `main` and the tests pass ([AGENTS.md](../AGENTS.md), Commands).
2. Know what runs now and that your commit contains it. A release built from an older base removes what others put live.
3. Keep what you need to go back: the last commit, the last website zip, the last release id.

## Backend (2 Lambdas and the stack)

```bash
python scripts/backend_release.py verify            # what runs now: code hashes, stack status (read only)
python scripts/backend_release.py create <sha>      # package from git, upload, make the change set, print it
python scripts/backend_release.py execute <sha>     # live: run the change set, wait, verify
```

- Read the printed changes. A code release changes the `Code` of `ApiLambda` and `IngestLambda` directly. The API methods,
  rules and permissions are also listed, some as `Conditional`: dynamic references, normal. `Replacement: True`, or any
  change to `RestApi`, a table or a queue: stop.
- The script puts the packages in the stack's own bucket, keeps every other stack parameter and never passes tags. A
  parameter the commit's template no longer has is dropped.
- Back: `create` then `execute` with the commit that ran before.
- After: open `/v1/health`, Dashboard, Category, Model; the two Lambdas show no errors; the dead-letter queue is empty;
  the shelf state moves on at the next 5-minute tick.
- **Saving a shelf plan** (Settings) makes the next ticks rebuild the last 15 days, one day at a time
  (`ingest_recompute.py`). It is done when the store has no `shelf_recompute_requested_at` any more. A backend older than
  that module cannot do it in the Lambda's 60 seconds and leaves the Dashboard empty: do not save a plan on one.
- An import of the SKU Master or the store list, and `/admin/seed`, change only the columns they carry (since the backend of
  23/12/2026). A backend before that replaces whole rows: `merged_into` or a store's shelf plan is lost.

### Facts a person writes for the Model page

```bash
python scripts/model_page_facts.py show FILE         # what is stored for the file's camera (reads only)
python scripts/model_page_facts.py write FILE        # what the file would change (reads only)
python scripts/model_page_facts.py write FILE --live # live: writes it
```

- **A version went live, or was rolled back to:** one sentence on what it does that the one before did not
  (`what_changed`), and the time it went live (`live_from`). Without them the page shows the hour only, and no sentence.
- **The camera was put up or moved:** draw two lines on one photo, the tray's lower edge and the line behind which only
  lids show, with the first day they hold; give the old ones a last day (`to`). The file holds **all** lines of the
  camera, old ones too: `lines` replaces the whole list. Without a line for a day the page says "Not split by place" and
  shows the rest.

## Website

```bash
python scripts/website_release.py verify           # what is live: its commit, the last Amplify job, the backend stack
python scripts/website_release.py build <ref>      # test, build and zip a commit into ~/milk_releases
python scripts/website_release.py deploy <ref>     # live: check, upload, start, wait, compare every file
python scripts/website_release.py back <ref>       # live: the same, to an older commit
```

- Never release the website another way: the script refuses a commit that does not contain the live one, is not on GitHub
  main, or comes while an Amplify job or the backend stack is still changing. Refused? Fix the reason; do not go around it.
- Look at the build with real data before it goes out: unzip it, serve it on `http://localhost:3000` (the API allows that
  origin) and sign in.
- A site released before this script has no `version.json`. `compare <zip>` with the very zip that was released, every file
  `identical`, names its commit: `deploy <ref> --live-commit <its commit>`. A fresh build of that commit never matches
  (Next.js puts a random build id in it). Without that zip ask who released it; never guess, the check rests on it.
- `back` goes only to an earlier version of the live commit. It is also the way out when the site itself cannot be read.
- With a backend release in the same batch: the design says which goes first; without a word in it, website first, then
  backend. The batch of 23/12/2026 (website tidy): **backend first**. The new pages save answers only that backend knows.
- The zips stay in `~/milk_releases`; `back` uses the one of that commit, or builds it again.

## Counting machine (worker, ops, training loop)

The guide is [worker/README.md](../worker/README.md): set-up, releases, the loop's files and switches.

- The machine's clone is on a deploy branch. To update it (**live**): make a `backup/` branch there, bring the new
  commit as a git bundle, check that the live release's settings are known to the new code, restart the task
  `milk-worker` just after a window (second 40 to 100 of the 5 minutes).
- Run `tests/test_torch_first.py` there after any change of torch or pyarrow. Never upgrade torch in `.venv`.
- A new model is a release folder (`python -m ops.make_release`), then the Model page. Back: `Roll back` in the card `Live version` on that page (team admins).
- Going back with both a release and the clone: the release first, then the clone.
- **AWS key.** The machine uses the user of `infra/gpu-access.yaml`, not a person's. New key (**live**): make it with
  `aws iam create-access-key` and write it straight into the `[milk]` section of the machine's credentials file, never
  to a screen or a file elsewhere; look at the runner, harvest and worker logs; then deactivate the old key, and delete
  it a few days later. A program that gets `AccessDenied` needs its call added to that template first.
- **Results straight to S3** (**live**): `boto3` in the worker's `.venv` (`pip install --no-deps boto3 botocore
  s3transfer jmespath`; nothing else there may change), then in `worker.env` `MILK_RESULTS_BUCKET`, `AWS_PROFILE` and
  `AWS_SHARED_CREDENTIALS_FILE`, and restart `milk-worker` just after a window. Back: take `MILK_RESULTS_BUCKET` out.
- **Boxes of the training loop** (**live**): `"box_source": "sam3"` in the loop's `settings.json` makes the proposers find
  the cans with SAM 3; it needs `.venv-sam3` (transformers 5) and the weights as real files in `_sam3\sam3`, since the
  task runs as SYSTEM and sees no user's Hugging Face cache. No restart. Back: take the key out (YOLOE).
- **Cans the live model misses** (**live**, built but never run there): in this order, the clone on a commit that has
  `server/milk/finder.py`; `MILK_SAM3_ROOT=<the folder with .venv-sam3 and _sam3>` in `worker.env` (`MILK_DISPLAY_ZONE` must be
  there too); a release made from the live one with `--set MILK_SLIDE_FINDER=sam3`, put live. It needs about 4 GB of GPU
  memory. A release that changes nothing else reads the same boxes, so a parallel run has nothing to compare: the finder
  runs with the live release only.
  - Before: as the task's account (SYSTEM), `..\.venv-sam3\Scripts\python -m training.store_view.sam3_serve --weights
    ..\_sam3\sam3` run in the clone's folder must print `{"ready": true}` (end it with Ctrl+Z, Enter).
  - After: `SAM 3 is ready` in the worker's log, and `extra_cans` in a new `results/.../<capture>.json`: `units` a number, or
    `why` there is none. With a backend that knows the field, `scripts/live_check.py` has a line for it.
  - Back: `Roll back` in the card `Live version` on the Model page (team admins). The number leaves the website within three captures.
- **Backup.** The task `milk-backup` runs at 23:30 (`worker/windows/register-backup-task.ps1`) and sends
  only between 23:00 and 05:30 (by hand at another hour: `run-backup.ps1 -AnyTime`); its log is
  `logs\backup-<month>.log`. The machine's key cannot read the backup: get files back with a person's own key.

## Hub

```powershell
.\infra\deploy.ps1                 # live: secrets in SSM, the stacks. Read the change set: never replace the server
.\infra\release.ps1                # live: upload server/ and apply it on the hub
.\infra\server-power.ps1 -Start    # start or stop by hand; it starts 05:45 and stops 23:00 by itself
.\infra\remote-run.ps1 "journalctl -u milk-web -n 50 --no-pager"
```

A new hub has a new self-signed certificate: copy it to the counting machine (worker/README.md).

## Daily check (reads only)

```bash
python scripts/live_check.py        # a line with "!" needs a look; exit code 0 all well, 1 something to look at, 2 no AWS
```

- Windows: one every 5 minutes while the hub is on; 0 to 3 missing in a day is normal.
- The newest capture is read by the live release; a candidate is one somebody started on the Model page.
- The runner was seen within the last 5 minutes; Lambda errors 0; dead-letter queue empty.
- What it does not see: the GPU machine's tasks, logs and disk, and whether the Dashboard's numbers make sense.
- The last line of the backup log says 0 failed.
