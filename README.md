# milk-camera

Shelf-stock counting from a shop's CCTV camera. Every 5 minutes the system reads the shelf (milk cartons and snack cans),
and a website shows what is in stock, what ran out and when it came back. People label a few frames a day; the system
retrains its own detector from them, and a team admin decides what goes live.

Built by a student team for COS40005 with Datagent, on one pilot stall since 11/2026. Results are kept in the CV Output
format of Datagent's Data Dictionary.

## How it fits together

```mermaid
flowchart LR
  cam["Store camera"] --> hub["Hub on AWS<br/>relay, results"] --> worker["GPU machine<br/>counts, trains"]
  worker --> hub --> be["Serverless backend<br/>Lambda, DynamoDB, S3"] --> web["Website"]
```

Details and the other diagrams: [docs/architecture.md](docs/architecture.md).

## Where to look

| Path | What |
|---|---|
| [AGENTS.md](AGENTS.md) | Start here to change code: map, commands, rules (for people and for AI agents) |
| [docs/architecture.md](docs/architecture.md) | The system, one reading, the learning loop, the code, where data lives |
| [docs/runbook.md](docs/runbook.md) | Testing and releasing each part, going back, the daily check |
| [docs/specs.md](docs/specs.md) | The design documents and what each one settles |
| [worker/README.md](worker/README.md) | The counting machine: set-up, releases, the training loop (Vietnamese) |
| [edge/RELAY.md](edge/RELAY.md) | Connecting a store's camera (Vietnamese) |
| `backend/`, `frontend/`, `server/milk/`, `ops/`, `training/`, `infra/`, `tests/` | The code; `python scripts/code_map.py` lists it |

## Quick start

```bash
python -m venv .venv && . .venv/Scripts/activate     # Python 3.12; on Linux: .venv/bin/activate
pip install -r requirements-dev.txt
python -m pytest -q -n auto --dist loadfile          # AWS is faked with moto; no account needed

cd frontend && npm ci && npm test && npm run dev     # http://localhost:3000, with the real API: needs an account
docker compose up --build                            # the hub alone, on port 8000
```

Pull requests to `main` run four checks: lint, test, cfn-lint, image. Nothing deploys by itself.

## Hub settings

What differs per deployment lives in SSM Parameter Store under `/milk-demo/`. `infra/deploy.ps1` creates the secrets;
they are never written here. After a change run `infra/release.ps1`. The counting machine has its own file, `worker.env`.

| Parameter | Default | Meaning |
|---|---|---|
| `stream/publish_user`, `stream/publish_pass` | random | Login for a store relay |
| `stream/worker_user`, `stream/worker_pass` | random | Read-only login for the counting machine |
| `stream/srt_passphrase` | random | SRT encryption passphrase |
| `web/password` | random | Password of the hub's own page |
| `camera/store_id`, `camera/store_code`, `camera/id` | `DEMO-S01`, `S01`, `CAM-S01-A` | IDs written into CV Output |
| `counter/local` | `off` | `on` counts on the hub's CPU; keep `off` while the counting machine runs |
| `counter/source_path`, `counter/pipeline`, `counter/roi`, `counter/decode`, `counter/max_fps`, `counter/replay` | | Used only by the hub's own counter (`server/milk/config.py`) |

## Data and privacy

- No video is recorded. People and faces are blurred before a frame leaves the GPU machine; frames stay in a private,
  encrypted bucket for 30 days (the official hourly ones for 90). With the store owner's consent, blurred copies are kept
  on the team's own machines to check and improve the counting.
- The stream leaves the store, so the store owner's written consent and a notice in the store come first.
- Never commit keys, passwords, IP addresses, account ids, model weights or store images to this public repository.
