"""The job runner on the counting machine (operations-loop design 5.2).

Every minute it reads live.json, the release folders, the worker's notes about its candidate and this camera's rows
of the model-versions table, asks ops.decide.next_steps what to do, and does it: registers a new release folder,
puts a waiting release beside the live one, takes a candidate out when it stopped itself or draws boxes at night,
and carries out what a team admin asked on the Model page (put live, discard, roll back) by rewriting live.json and
restarting the worker. A switch counts as done when the worker's own start record names the release.

It never decides that a release is better: that is people's answers and the team admin's request. It never rolls
back on its own either: a worker that does not come up with a release is reported on the Model page.

    python -m ops.runner --root C:\\Users\\huyho\\Datagent --camera CAM-S01-A --store-code S01

Runs as the scheduled task milk-ops (worker/windows/run-ops.ps1) with the machine's AWS profile.
"""

from __future__ import annotations

import argparse
import json
import logging
import os
import subprocess
import time
from collections.abc import Callable
from dataclasses import asdict
from datetime import UTC, datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
from typing import Protocol

from boto3.dynamodb.conditions import Attr, Key
from botocore.exceptions import ClientError
from model_versions import STATE_ID, request_running

from milk import release
from ops.audit_facts import Facts, scan_audits
from ops.audit_facts import facts as read_facts
from ops.close_frames import apply as close_frames
from ops.close_frames import close_due, close_settings
from ops.close_frames import plan as frames_to_close
from ops.cycle_result import TRAINING_FIELDS, stopped_row
from ops.cycle_state import Layout, RunState, list_runs, load_settings, read_run, write_run
from ops.decide import (
    LABEL_FREE_COUNTS,
    cycle_steps,
    labels_after,
    needs_label_free,
    next_steps,
    night_rate,
    parallel_days,
    usable_result,
)
from training.store_view.clean_labels import group_classes, look_alikes_of
from training.store_view.holdout_days import draw_day, read_days, read_entries
from training.store_view.label_free import harvested_until, settings_of

log = logging.getLogger("ops.runner")
ICT = timezone(timedelta(hours=7))
NIGHT_EVERY_S = 30 * 60  # the night rule reads many capture rows: twice an hour is enough
RECONCILE_EVERY_S = 5 * 60  # a restart asked only because the worker runs something else: not more often
NightReader = Callable[[str, str | None], list[dict]]
Launch = Callable[[list[str], Path], None]
CapturesReader = Callable[[str, str | None], list[dict]]


class Child(Protocol):
    """What the runner keeps of a child it started: subprocess.Popen, or a stand-in in tests."""

    def poll(self) -> int | None: ...

    def kill(self) -> None: ...


LaunchChild = Callable[[list[str], Path, Path], Child]
LABEL_FREE_DIR = "label_free"  # in the camera's training folder: <version>.json is the comparison's result
COMPARE_TIMEOUT_S = 20 * 60  # a comparison child still running after this is killed
COMPARE_RETRY_S = 60 * 60  # a comparison that wrote no result is not started again sooner than this
CLOSE_FILE = "close_frames.json"  # in the camera's training folder: the day the close turn last ran, and what it did
CLOSE_RETRY_S = 60 * 60  # a close turn that raised is not tried again sooner than this
SETTINGS_SAID_EVERY_S = 60 * 60  # a settings block that does not read is said again no sooner than this
RUNNING = ("stage1_running", "stage2_running")
FINISHED = ("done", "failed")
LASTING_ERRORS = ("ResourceNotFoundException", "ValidationException")  # mark_fed_back says them once (R60)


def _plain(value):
    """DynamoDB's numbers as Python's."""
    if isinstance(value, Decimal):
        return int(value) if value == value.to_integral_value() else float(value)
    if isinstance(value, dict):
        return {k: _plain(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_plain(v) for v in value]
    return value


def _for_table(value):
    return json.loads(json.dumps(value), parse_float=Decimal)


class Runner:
    def __init__(
        self,
        root: Path,
        camera_id: str,
        table,
        restart: Callable[[], None],
        night_reader: NightReader | None = None,
        confirm_timeout_s: float = 600.0,
        poll_s: float = 2.0,
        clock: Callable[[], float] = time.time,
        sleep: Callable[[float], None] = time.sleep,
        layout: Layout | None = None,
        audits_reader: Callable[[], list[dict]] | None = None,
        corrections_table=None,
        launch: Launch | None = None,
        now: Callable[[], datetime] | None = None,
        captures_reader: CapturesReader | None = None,
        launch_child: LaunchChild | None = None,
        audits_table=None,
    ) -> None:
        self.root = Path(root)
        self.camera_id = camera_id
        self.table = table
        self._restart_worker_now = restart
        self._night_reader = night_reader
        self._confirm_timeout_s = confirm_timeout_s
        self._poll_s = poll_s
        self._clock = clock
        self._sleep = sleep
        self._asked_at: datetime | None = None
        self._night_at = 0.0
        self._night_value: float | None = None
        self._night_of: str | None = None
        self._reconciled_at = float("-inf")
        # the slow loop (ops.decide.cycle_steps); without a layout the runner is only the door
        self._layout = layout
        self._audits_reader = audits_reader
        self.corrections_table = corrections_table
        self._launch: Launch = launch or launch_detached
        self._cycle_now: Callable[[], datetime] = now or (lambda: datetime.now(ICT))
        self._facts: Facts | None = None
        self._facts_at: float | None = None
        self._audit_rows: list[dict] | None = None
        self._skipped_seen = 0
        # the label-free comparison of a loop-made parallel release (spec 5.7)
        self._captures_reader = captures_reader
        self._launch_child: LaunchChild = launch_child or start_child
        self._compare_tried_at: dict[str, float] = {}
        # the comparison children this process started and still follows: version -> (child, started on self._clock)
        self._compare_children: dict[str, tuple[Child, float]] = {}
        # closing the frames nobody touched (spec 5.8): the table is written to, so it is asked for by name
        self._audits_table = audits_table
        self._close_failed_at: float | None = None
        # a settings block that does not read holds the slow loop; the error is said once an hour, not every turn
        self._settings_error: str | None = None
        self._settings_error_at = float("-inf")

    # --- reading ------------------------------------------------------------------------------------------------

    def _key(self, version_id: str) -> dict:
        return {"camera_id": self.camera_id, "version_id": version_id}

    def _rows(self) -> dict[str, dict]:
        cond = Key("camera_id").eq(self.camera_id)
        resp = self.table.query(KeyConditionExpression=cond)
        items = resp.get("Items", [])
        while "LastEvaluatedKey" in resp:
            resp = self.table.query(KeyConditionExpression=cond, ExclusiveStartKey=resp["LastEvaluatedKey"])
            items.extend(resp.get("Items", []))
        return {item["version_id"]: _plain(item) for item in items}

    def _state(self) -> dict:
        return _plain(self.table.get_item(Key=self._key(STATE_ID)).get("Item") or {})

    def _candidate_status(self) -> dict | None:
        try:
            return json.loads((self.root / release.CANDIDATE_STATUS_FILE).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None

    def _night(self, state: dict, rows: dict[str, dict]) -> float | None:
        candidate = state.get("candidate")
        row = rows.get(candidate or "") or {}
        if not self._night_reader or not candidate or row.get("status") != "parallel":
            return None
        if self._night_of != candidate or self._clock() - self._night_at >= NIGHT_EVERY_S:
            self._night_value = night_rate(self._night_reader(candidate, row.get("parallel_started_at")), candidate)
            self._night_of, self._night_at = candidate, self._clock()
        return self._night_value

    # --- one turn -----------------------------------------------------------------------------------------------

    def tick(self) -> list[tuple]:
        """Reads everything once and carries out the steps it calls for. Returns the steps done. A step that fails
        ends the turn; the next turn reads again and goes on from there."""
        try:
            pointer = release.read_pointer(self.root)
        except ValueError as exc:
            log.warning("nothing done: %s", exc)
            return []
        rows = self._rows()
        state = {k: v for k, v in rows.pop(STATE_ID, {}).items() if k not in ("camera_id", "version_id")}
        label_free, harvested = self._label_free_facts(rows.get(state.get("candidate") or ""))
        steps = next_steps(
            pointer,
            state,
            rows,
            release.release_ids(self.root),
            self._candidate_status(),
            self._night(state, rows),
            now=datetime.now(ICT),
            worker_started=release.read_worker_status(self.root),
            label_free=label_free,
            harvested_until=harvested,
        )
        done: list[tuple] = []
        door_failed = False
        asked_by_a_request = any(s[0] == "confirm" for s in steps)
        for step in steps:
            if step == ("restart_worker",) and not asked_by_a_request:
                # the worker runs something else than live.json names: ask again, but not every minute
                if self._clock() - self._reconciled_at < RECONCILE_EVERY_S:
                    continue
                self._reconciled_at = self._clock()
            try:
                outcome = getattr(self, "_do_" + step[0])(*step[1:])
            except Exception:  # noqa: BLE001 - the next turn reads the state again and goes on
                log.exception("step %s failed", step)
                door_failed = True
                break
            if outcome is False:  # asked for again every turn, and not due yet: no work, so the slow loop may go on
                continue
            log.info("done: %s", step)
            done.append(step)
        if self._layout is not None and not done and not door_failed:
            done.extend(self._cycle_turn(state, rows))  # what the door just did changes what it read: next turn
            self._close_turn(rows)
        self._heartbeat()
        return done

    def _result_path(self, version: str) -> Path:
        return self._layout.training / LABEL_FREE_DIR / f"{version}.json"

    def _read_result(self, version: str) -> dict | None:
        """The comparison's result file of `version` when it is usable (ops.decide.usable_result); None when it is not
        there, not readable, or not usable. The one reading of the file: the facts for next_steps, whether a result is
        already there, and whether an ended child left one all take it."""
        try:
            result = json.loads(self._result_path(version).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None
        return result if usable_result(result, version) else None

    def _label_free_facts(self, row: dict | None) -> tuple[dict | None, str | None]:
        """What next_steps needs about the comparison of the running candidate: its result file and the last day the
        frames were harvested. Only read when the candidate is waiting for the comparison. The manifest is appended by
        another task while this one runs, so a last row that does not read (half-written, or whole but odd) is no day
        for this turn (R12): this fact must never keep the door's own steps from running."""
        if self._layout is None or not needs_label_free(row):
            return None, None
        version = (row or {}).get("version_id") or ""
        try:
            harvested = harvested_until(self._layout.frames)
        except Exception as exc:  # noqa: BLE001 - whatever the row holds, the door's turn goes on without the day
            log.warning("harvest day not read this turn: %s: %s", type(exc).__name__, exc)
            harvested = None
        return self._read_result(version), harvested

    def _heartbeat(self) -> None:
        try:
            self._set(STATE_ID, {"runner_seen_at": self._now()}, must_exist=True)
        except ClientError as exc:
            if exc.response.get("Error", {}).get("Code") != "ConditionalCheckFailedException":
                raise

    # --- writing ------------------------------------------------------------------------------------------------

    @staticmethod
    def _now() -> str:
        return datetime.now(ICT).isoformat(timespec="seconds")

    def _set(self, version_id: str, values: dict, remove: tuple[str, ...] = (), must_exist: bool = False) -> None:
        names = {f"#{i}": k for i, k in enumerate([*values, *remove])}
        placeholders = {v: k for k, v in names.items()}
        parts = []
        if values:
            parts.append("SET " + ", ".join(f"{placeholders[k]} = :{placeholders[k][1:]}" for k in values))
        if remove:
            parts.append("REMOVE " + ", ".join(placeholders[k] for k in remove))
        kwargs = {
            "Key": self._key(version_id),
            "UpdateExpression": " ".join(parts),
            "ExpressionAttributeNames": names,
        }
        if values:
            kwargs["ExpressionAttributeValues"] = {f":{placeholders[k][1:]}": _for_table(v) for k, v in values.items()}
        if must_exist:
            kwargs["ConditionExpression"] = "attribute_exists(version_id)"
        self.table.update_item(**kwargs)

    def _put_new(self, version_id: str, item: dict) -> None:
        try:
            self.table.put_item(
                Item={**self._key(version_id), **_for_table(item)},
                ConditionExpression="attribute_not_exists(version_id)",
            )
        except ClientError as exc:
            if exc.response.get("Error", {}).get("Code") != "ConditionalCheckFailedException":
                raise

    def _answer(self, request_id: str, ok: bool, message: str) -> None:
        result = {"request_id": request_id, "ok": ok, "message": message, "at": self._now()}
        self._set(STATE_ID, {"last_result": result})

    def _restart(self) -> None:
        self._asked_at = datetime.now(UTC).replace(microsecond=0)  # the start record has whole seconds
        self._restart_worker_now()

    # --- the steps of ops.decide.next_steps ------------------------------------------------------------------------

    def _do_init_state(self, pointer: release.Pointer) -> None:
        item = {"live": pointer.live}
        if pointer.previous:
            item["previous"] = pointer.previous
        if pointer.candidate:
            item["candidate"] = pointer.candidate
        self._put_new(STATE_ID, item)

    def _do_register(self, release_id: str) -> None:
        try:
            found = release.load_release(self.root, release_id)
        except ValueError as exc:  # shown on the Model page as it is; not read again every minute
            self._put_new(
                release_id, {"status": "stopped", "stopped_reason": str(exc)[:300], "created_at": self._now()}
            )
            return
        live = release.read_pointer(self.root).live
        item = {
            "kind": found.kind,
            "status": "live" if release_id == live else "candidate",
            "criteria": found.criteria,
            "created_at": found.created_at or self._now(),
        }
        if found.parent:
            item["parent"] = found.parent
        try:  # load_release drops the keys it does not know; the training ones are read from the raw file
            raw = json.loads((self.root / release_id / release.RELEASE_FILE).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            raw = {}
        item.update({k: raw[k] for k in TRAINING_FIELDS if k in raw})
        self._put_new(release_id, item)

    def _do_adopt(self, pointer: release.Pointer) -> None:
        """live.json was changed by hand: the table follows what the worker will load."""
        old_live = self._state().get("live")
        values = {"live": pointer.live}
        remove = []
        for name in ("previous", "candidate"):
            if getattr(pointer, name):
                values[name] = getattr(pointer, name)
            else:
                remove.append(name)
        self._set(STATE_ID, values, tuple(remove))
        if old_live != pointer.live:
            self._set(pointer.live, {"status": "live"})
            if old_live:
                self._set(old_live, {"status": "replaced"})

    def _worker_runs(self, wanted: release.Pointer) -> tuple[bool, dict | None]:
        """Waits for the worker's start record, written after the restart just asked for, to name what `wanted`
        names. Returns whether it did in time, and the last record seen."""
        asked_at = self._asked_at or datetime.now(UTC).replace(microsecond=0)
        deadline = self._clock() + self._confirm_timeout_s
        while True:
            seen = release.read_worker_status(self.root)
            if (
                seen
                and datetime.fromisoformat(seen["started_at"]) >= asked_at
                and seen.get("live") == wanted.live
                and (seen.get("candidate") or None) == wanted.candidate
            ):
                return True, seen
            if self._clock() >= deadline:
                return False, seen
            self._sleep(self._poll_s)

    def _do_start_parallel(self, release_id: str) -> None:
        """Puts a waiting release beside the live one. The table says "parallel" only once the worker has said it
        started with it; a worker that does not is put back as it was and the release is marked stopped. A restart
        that cannot even be asked leaves the release waiting, and the next turn tries again."""
        pointer = release.read_pointer(self.root)
        without = release.Pointer(pointer.live, pointer.previous, None)
        wanted = release.Pointer(pointer.live, pointer.previous, release_id)
        release.write_pointer(self.root, wanted)
        try:
            self._restart()
        except Exception:
            release.write_pointer(self.root, without)
            self._set(STATE_ID, {}, remove=("candidate",))
            raise
        if not self._worker_runs(wanted)[0]:
            release.write_pointer(self.root, without)
            self._set(release_id, {"status": "stopped", "stopped_reason": "the worker did not start with it"})
            self._set(STATE_ID, {}, remove=("candidate",))
            self._restart()
            return
        self._set(release_id, {"status": "parallel", "parallel_started_at": self._now()})
        self._set(STATE_ID, {"candidate": release_id})

    def _do_stop(self, release_id: str, reason: str) -> None:
        pointer = release.read_pointer(self.root)
        if pointer.candidate == release_id:
            release.write_pointer(self.root, release.Pointer(pointer.live, pointer.previous, None))
        self._set(release_id, {"status": "stopped", "stopped_reason": reason})
        self._set(STATE_ID, {}, remove=("candidate",))
        self._restart()

    def _do_fail(self, request_id: str, message: str) -> None:
        self._answer(request_id, False, message)

    def _do_mark_discarded(self, request_id: str, release_id: str) -> None:
        """A release that is not running is discarded: its row says so, and nothing else changes."""
        request = self._state().get("request") or {}
        decided = {"decided_by": request.get("by", ""), "decided_at": request.get("at", "")}
        self._set(release_id, {"status": "discarded", **decided})
        self._answer(request_id, True, "")

    def _do_point(self, pointer: release.Pointer) -> None:
        release.write_pointer(self.root, pointer)

    def _do_restart_worker(self) -> None:
        self._restart()

    def _do_sync_status(self, release_id: str, numbers: dict) -> None:
        self._set(release_id, {"worker": numbers})

    def _do_confirm(self, request_id: str, version: str) -> None:
        """Waits for the worker's start record to name `version` (and the pointer's candidate), then writes what the
        request changed and answers it. A worker that does not get there in time is reported; nothing is undone.

        The rows of the releases are written first; the state row's new live/previous/candidate and the answer go in
        ONE write. ops.decide works out where live.json must point from the state row, so the state may only change
        together with the answer: cut anywhere before that write, the next turn does the same request again and ends
        in the same place."""
        runs, seen = self._worker_runs(release.read_pointer(self.root))
        if not runs:
            said = f"its last start was with {seen.get('live')}" if seen else "it has written no start record"
            self._answer(request_id, False, f"The worker did not start with {version}: {said}.")
            return
        state = self._state()
        request = state.get("request") or {}
        old_live, running, action = state.get("live"), state.get("candidate"), request.get("action")
        decided = {"decided_by": request.get("by", ""), "decided_at": request.get("at", "")}
        answer = {"request_id": request_id, "ok": True, "message": "", "at": self._now()}
        if action == "discard":
            self._set(request["version_id"], {"status": "discarded", **decided})
            self._set(STATE_ID, {"last_result": answer}, remove=("candidate",))
            return
        self._set(version, {"status": "live", **(decided if action == "put_live" else {})})
        if old_live and old_live != version:
            self._set(old_live, {"status": "replaced"})
        if running and running != version:  # a candidate that was running beside the old live release
            self._set(running, {"status": "stopped", "stopped_reason": f"taken out when {version} went live"})
        values = {"live": version, "last_result": answer}
        remove = ["candidate"]
        if old_live and old_live != version:
            values["previous"] = old_live
        else:
            remove.append("previous")
        self._set(STATE_ID, values, remove=tuple(remove))

    # --- the slow loop's turn (ops.decide.cycle_steps) ----------------------------------------------------------

    def _cycle_turn(self, state: dict, versions: dict[str, dict]) -> list[tuple]:
        """Asks cycle_steps what the slow loop is due to do and carries out that one step. Whatever goes wrong here (a
        corrupt state.json, the audits table, the disk) is logged and ends only this part of the turn (R42)."""
        try:
            if request_running(state):
                return []
            layout = self._layout
            settings = load_settings(layout)
            if not self._settings_read(settings):
                return []
            runs = list_runs(layout)
            facts = self._facts_for(settings, runs) if settings.get("enabled") else self._facts
            steps = cycle_steps(
                self._cycle_now(), state, versions, runs, facts, read_entries(layout.holdout_file), settings
            )
        except Exception:  # noqa: BLE001 - never stops the door's steps
            log.exception("cycle part failed")
            return []
        done: list[tuple] = []
        for step in steps:
            try:
                getattr(self, "_do_" + step[0])(*step[1:])
            except Exception:  # noqa: BLE001 - the next turn reads the state again and goes on
                log.exception("step %s failed", step)
                break
            log.info("done: %s", step)
            done.append(step)
        return done

    def _settings_read(self, settings: dict) -> bool:
        """Whether the `label_free` and `close_stale` blocks read exactly. One that does not holds the slow loop as a
        settings file that cannot be read does: nothing is launched or advanced until it is mended, so a typo is found
        before a night of training, not at the gate. The error is said when it appears or changes, then at most once
        every SETTINGS_SAID_EVERY_S. The door's own steps never wait on it."""
        try:
            settings_of(settings)
            close_settings(settings)
        except ValueError as exc:
            said = str(exc)
            if said != self._settings_error or self._clock() - self._settings_error_at >= SETTINGS_SAID_EVERY_S:
                log.error("slow loop held, nothing launched: the settings do not read: %s", said)
                self._settings_error, self._settings_error_at = said, self._clock()
            return False
        self._settings_error = None
        return True

    # --- closing the frames nobody touched (spec 5.8) ---------------------------------------------------------------

    def _close_path(self) -> Path:
        return self._layout.training / CLOSE_FILE

    def _last_close_day(self) -> str | None:
        try:
            return json.loads(self._close_path().read_text(encoding="utf-8")).get("day")
        except (OSError, ValueError, AttributeError):
            return None

    def _close_turn(self, versions: dict[str, dict]) -> None:
        """Once a day from the configured hour, sets the old pending frames that nobody touched to skipped. It reads
        the audits itself, right now (not the copy the facts keep for 30 minutes), and closes each frame by its own
        conditional write, so one a person saved meanwhile stays as it is and is named in `left`. A turn that ran is
        not repeated that day, whatever it closed. One that raises is logged and tried again no sooner than
        CLOSE_RETRY_S later; it never keeps another part of the turn from running (R13)."""
        if self._layout is None or self._audits_table is None:
            return
        if self._close_failed_at is not None and self._clock() - self._close_failed_at < CLOSE_RETRY_S:
            return
        try:
            now = self._cycle_now()
            settings = close_settings(load_settings(self._layout))
            if not close_due(now, self._last_close_day(), settings):
                return
            audits = scan_audits(self._audits_table, self.camera_id)
            picked = frames_to_close(audits, versions, self._layout, now, settings.after_days, self.camera_id)
            closed, left = close_frames(self._audits_table, picked, now)
            path = self._close_path()
            tmp = path.with_name(path.name + ".tmp")
            tmp.write_text(
                json.dumps(
                    {
                        "day": now.date().isoformat(),
                        "at": now.isoformat(timespec="seconds"),
                        "closed": closed,
                        "left": left,
                    }
                ),
                encoding="utf-8",
            )
            os.replace(tmp, path)
            self._close_failed_at = None
            log.info("closed %d stale frame%s, left %d", len(closed), "" if len(closed) == 1 else "s", len(left))
        except Exception:  # noqa: BLE001 - never stops the loop; the next try is in an hour
            log.exception("close turn failed")
            self._close_failed_at = self._clock()

    def _facts_for(self, settings: dict, runs: list[RunState]) -> Facts | None:
        """The facts of the audits, worked out on every turn from the runs and the held-out days as they are now (R53).
        Only the audit rows are kept between turns: they are read again every check_every_minutes, and a read that
        fails keeps the last rows. No rows yet means no facts."""
        if self._audits_reader is None:
            return None
        every_s = settings.get("check_every_minutes", 30) * 60
        if self._facts_at is None or self._clock() - self._facts_at >= every_s:
            self._facts_at = self._clock()
            try:
                self._audit_rows = self._audits_reader()
            except Exception:  # noqa: BLE001 - AWS may be away; the last rows stand until the next check
                log.exception("audits not read")
        if self._audit_rows is None:
            return None
        try:
            layout = self._layout
            config = json.loads(layout.camera_config.read_text(encoding="utf-8"))
            group = settings["group"]
            unfinished = sorted((r for r in runs if r.status not in FINISHED), key=lambda r: r.created_at)
            self._facts = read_facts(
                self._audit_rows,
                look_alikes_of(config, group),
                labels_after(runs),
                read_days(layout.holdout_file),
                review_audits=frozenset(unfinished[-1].review_audits) if unfinished else frozenset(),
                held=frozenset(),
                classes=group_classes(config, group),
            )
        except Exception:  # noqa: BLE001 - without facts no labels trigger and no stage 2 (R40)
            log.exception("facts not worked out")
            self._facts = None
        skipped = self._facts.skipped if self._facts else 0
        if skipped != self._skipped_seen:  # said when it changes, not on every turn
            self._skipped_seen = skipped
            if skipped:
                log.warning("facts: %d malformed audit row%s skipped", skipped, "" if skipped == 1 else "s")
        return self._facts

    def _own_run(self, run_id: str) -> RunState:
        """The run to change, but only when no stage process owns its state.json: a running stage saves its whole state
        on every heartbeat and would overwrite this write (R42). Created, paused, done, failed and stalled runs are free."""
        run = read_run(self._layout, run_id)
        if run.status in RUNNING and run.heartbeat_at:
            stall = timedelta(minutes=load_settings(self._layout)["stall_minutes"])
            if self._cycle_now() - datetime.fromisoformat(run.heartbeat_at) <= stall:
                raise RuntimeError(f"{run_id} is {run.status} with a heartbeat at {run.heartbeat_at}: a stage owns it")
        return run

    def _cycle_stamp(self) -> str:
        return self._cycle_now().isoformat(timespec="seconds")

    def _do_holdout_draw(self, start) -> None:
        span = load_settings(self._layout).get("holdout_span_days", 3)
        draw_day(self._layout.holdout_file, self.camera_id, start, span=span)

    def _do_cycle_start(self, run_id: str, trigger: str) -> None:
        if (self._layout.runs / run_id / "state.json").exists():  # the same minute twice: the first one stands
            return
        created = RunState(id=run_id, status="created", stage=1, created_at=self._cycle_stamp(), trigger=trigger)
        write_run(self._layout, created)

    def _start_stage(self, run_id: str, stage: int, restart: bool) -> None:
        """Says the stage runs, then launches it. A launch that raises counts toward the run's restarts (R61): the run
        is put back as it was, to be launched again on a later turn, and after 1 + max_restarts tries, as a stage that
        keeps stalling, it fails "could not launch stage N"."""
        layout = self._layout
        run = self._own_run(run_id)
        before = (run.stage, run.status, run.heartbeat_at)
        run.stage, run.status, run.heartbeat_at = stage, f"stage{stage}_running", self._cycle_stamp()
        if restart:
            run.restarts += 1
        write_run(layout, run)  # said to run before it does: the next turn then finds a fresh heartbeat
        argv = [str(layout.python("ops")), "-m", "ops.cycle", "--root", str(layout.root), "--camera", self.camera_id]
        argv += ["--run", run_id, "--stage", str(stage)]
        try:
            self._launch(argv, layout.repo)
        except Exception as exc:
            limit = load_settings(layout)["max_restarts"]
            if restart:
                left = run.restarts < limit  # decide restarts a stalled stage only below the limit
            else:
                run.restarts += 1  # the next launch is a restart
                left = run.restarts <= limit
            run.stage, run.status, run.heartbeat_at = before
            if not left:
                run.status, run.ended_at = "failed", self._cycle_stamp()
                run.error = f"could not launch stage {stage}: {type(exc).__name__}: {exc}"[:300]
            write_run(layout, run)
            raise

    def _do_cycle_launch(self, run_id: str, stage: int) -> None:
        self._start_stage(run_id, stage, restart=False)

    def _do_cycle_restart(self, run_id: str, stage: int) -> None:
        self._start_stage(run_id, stage, restart=True)

    def _do_cycle_fail(self, run_id: str, reason: str) -> None:
        run = self._own_run(run_id)
        run.status, run.error, run.ended_at = "failed", reason, self._cycle_stamp()  # the error back-off counts from it
        write_run(self._layout, run)

    def _do_cycle_record(self, run_id: str) -> None:
        """A run that made no release leaves one Stopped row on the Model page, named by the run (never a release id)."""
        run = self._own_run(run_id)
        live = run.base_release or self._state().get("live") or ""
        self._put_new(run.id, stopped_row(run, live, self._now()))
        run.recorded_at = self._cycle_stamp()
        write_run(self._layout, run)

    def _do_mark_fed_back(self, release_id: str) -> None:
        """The corrections whose frames the live release learned from are marked as fed back; once per run."""
        row = _plain(self.table.get_item(Key=self._key(release_id)).get("Item") or {})
        run = self._own_run(row["training_run"])
        run_dir = self._layout.runs / run.id
        result: dict
        try:
            used = json.loads((run_dir / "labels" / "used_audits.json").read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:  # no list of the frames it used: nothing to mark, said once (R51)
            result = {"error": f"used_audits.json not readable: {exc}"[:300]}
        else:
            try:  # a passing AWS error (throttling, a 5xx, a timeout) propagates: the step runs again next turn
                result = {"marked": self._mark_corrections(set(used), release_id)}
            except ClientError as exc:
                code = exc.response.get("Error", {}).get("Code")
                if code == "AccessDeniedException":
                    result = {"error": "not permitted"}
                elif code in LASTING_ERRORS:  # retried, it would stall every step after it (R60)
                    result = {"error": code}
                else:
                    raise
        path = run_dir / "fed_back.json"
        tmp = path.with_name(path.name + ".tmp")
        tmp.write_text(json.dumps(result), encoding="utf-8")
        os.replace(tmp, path)
        run.fed_back_at = self._cycle_stamp()  # in both cases: the step runs once
        write_run(self._layout, run)

    def _mark_corrections(self, audits: set[str], release_id: str) -> int:
        if self.corrections_table is None:
            raise ClientError({"Error": {"Code": "AccessDeniedException", "Message": "no corrections table"}}, "Scan")
        kwargs = {"FilterExpression": Attr("label_audit_id").exists()}
        found: list[dict] = []
        while True:
            page = self.corrections_table.scan(**kwargs)
            found.extend(i for i in page.get("Items", []) if i.get("label_audit_id") in audits)
            if not page.get("LastEvaluatedKey"):
                break
            kwargs["ExclusiveStartKey"] = page["LastEvaluatedKey"]
        marked = 0
        for item in found:
            try:
                self.corrections_table.update_item(
                    Key={"store_id": item["store_id"], "correction_id": item["correction_id"]},
                    UpdateExpression="SET #t = :t, #v = :v",
                    ExpressionAttributeNames={"#t": "fed_back_to_model", "#v": "fed_back_version"},
                    ExpressionAttributeValues={":t": True, ":v": release_id},
                    ConditionExpression="attribute_exists(correction_id)",  # one deleted meanwhile is not brought back
                )
                marked += 1
            except ClientError as exc:
                if exc.response.get("Error", {}).get("Code") != "ConditionalCheckFailedException":
                    raise
        return marked

    def _do_sync_training(self, summary: dict) -> None:
        self._set(STATE_ID, {"training": summary}, must_exist=True)

    # --- the label-free comparison of a loop-made parallel release (spec 5.7) --------------------------------------

    def _do_label_free_compare(self, version: str) -> bool | None:
        """Reads the candidate's captures and starts the comparison with the live release as a child process of the
        label venv (it needs numpy and cv2), without waiting for it: the door never stands still for it, and a later
        turn finds <training>/label_free/<version>.json, which the child writes whole or not at all.

        Returns False when nothing was started: a child of this version still runs (one running longer than
        COMPARE_TIMEOUT_S is killed), a child has just ended (the next turn reads what it wrote; an exit code that is
        not 0, or no usable result, is said), a result is already there, or the last try began less than
        COMPARE_RETRY_S ago. One milk-ops process never runs two children of one version; a restarted one forgets its
        children, and an orphan may still finish and write its result."""
        if self._follow_compare_child(version):
            return False
        if self._read_result(version) is not None:
            return False
        if self._clock() - self._compare_tried_at.get(version, float("-inf")) < COMPARE_RETRY_S:
            return False
        self._compare_tried_at[version] = self._clock()
        layout = self._layout
        row = _plain(self.table.get_item(Key=self._key(version)).get("Item") or {})
        if not row.get("training_run") or not row.get("parallel_started_at"):
            raise RuntimeError(f"{version}: the row names no training_run or no parallel_started_at to compare from")
        if self._captures_reader is None:
            raise RuntimeError("no captures reader: the comparison has nothing to read")
        days = parallel_days(row)  # the same reading as next_steps', which asks only when it is a number
        if days is None:
            raise RuntimeError(f"{version}: the row's criteria give no number of days (min_days) to compare over")
        settings = load_settings(layout)
        started_at = row["parallel_started_at"]
        out = self._result_path(version)
        out.parent.mkdir(parents=True, exist_ok=True)
        captures = out.with_name(f"{version}.captures.json")
        tmp = captures.with_name(captures.name + ".tmp")
        tmp.write_text(json.dumps(self._captures_reader(version, started_at)), encoding="utf-8")
        os.replace(tmp, captures)
        argv = [str(layout.python("label")), "-m", "training.store_view.label_free_run", "parallel"]
        argv += ["--captures", str(captures), "--frames", str(layout.frames)]
        argv += ["--gallery", str(layout.runs / row["training_run"] / "gallery.npz")]
        argv += ["--config", str(layout.camera_config), "--group", settings.get("group", "slide")]
        argv += ["--candidate", version, "--started-at", started_at, "--days", str(days)]
        argv += ["--settings", json.dumps({"label_free": asdict(settings_of(settings))}), "--out", str(out)]
        child = self._launch_child(argv, layout.repo, out.with_name(out.name + ".log"))
        self._compare_children[version] = (child, self._clock())
        log.info("label-free comparison of %s started", version)
        return None

    def _follow_compare_child(self, version: str) -> bool:
        """Whether a comparison child of `version` was being followed this turn: still running (killed when it has run
        longer than COMPARE_TIMEOUT_S, then forgotten) or just ended (forgotten; a bad end is said once)."""
        followed = self._compare_children.get(version)
        if followed is None:
            return False
        child, started = followed
        code = child.poll()
        if code is None:
            if self._clock() - started <= COMPARE_TIMEOUT_S:
                return True
            try:
                child.kill()
            except OSError as exc:  # still followed: never a second child beside one that may be running
                log.warning("label-free comparison of %s ran over its time and could not be killed: %s", version, exc)
                return True
            del self._compare_children[version]
            log.warning(
                "label-free comparison of %s ran longer than %d min: killed; tried again %d min after its start",
                version,
                COMPARE_TIMEOUT_S // 60,
                COMPARE_RETRY_S // 60,
            )
            return True
        del self._compare_children[version]
        usable = self._read_result(version) is not None
        if code != 0 or not usable:
            log.warning(
                "label-free comparison of %s exited with %s%s; tried again %d min after its start",
                version,
                code,
                "" if usable else " and left no usable result",
                COMPARE_RETRY_S // 60,
            )
        return True

    def _do_label_free_pass(self, version: str, result: dict) -> bool | None:
        """Writes that the comparison passed and opens put-live: the counts of the criteria that wait for days, frames
        and differing boxes become 0, the criteria as they were are kept beside. One conditional write, which a second
        call does not apply (next_steps asks for it again until the row has `label_free`). This is the one write that
        opens put-live, so it checks its own input: nothing is written (False) unless `passed` is True and the result
        is this version's (a result without a `version` key is taken as this version's, as next_steps takes it)."""
        if not (usable_result(result, version) and result["passed"] is True):
            log.warning("label-free pass of %s not written: the result is not a pass of this version", version)
            return False
        row = _plain(self.table.get_item(Key=self._key(version)).get("Item") or {})
        if not row:
            return
        before = row.get("criteria") or release.DEFAULT_CRITERIA.get(row.get("kind"), {})
        criteria = {**before, **dict.fromkeys(LABEL_FREE_COUNTS, 0)}
        label_free = {
            "passed": True,
            "at": self._now(),
            "where": result.get("where"),
            "frames": result.get("frames"),
            "live": result.get("live"),
            "new": result.get("new"),
        }
        try:
            self.table.update_item(
                Key=self._key(version),
                UpdateExpression="SET #c = :c, #b = :b, #l = :l",
                ConditionExpression="attribute_exists(version_id) AND attribute_not_exists(#l)",
                ExpressionAttributeNames={"#c": "criteria", "#b": "criteria_before_label_free", "#l": "label_free"},
                ExpressionAttributeValues={
                    ":c": _for_table(criteria),
                    ":b": _for_table(before),
                    ":l": _for_table(label_free),
                },
            )
        except ClientError as exc:
            if exc.response.get("Error", {}).get("Code") != "ConditionalCheckFailedException":
                raise


def launch_detached(argv: list[str], cwd: Path) -> None:
    """Starts a stage of the slow loop and returns at once: its own process group, no console, at idle priority, so it
    outlives this turn and never slows the counting worker. Its output goes to runs/<id>/stage<N>.log."""
    options = dict(zip(argv[2:], argv[3:], strict=False))
    layout = Layout(Path(options["--root"]), options["--camera"])
    log_path = layout.runs / options["--run"] / f"stage{options['--stage']}.log"
    log_path.parent.mkdir(parents=True, exist_ok=True)
    flags = sum(
        getattr(subprocess, name, 0) for name in ("DETACHED_PROCESS", "CREATE_NEW_PROCESS_GROUP", "IDLE_PRIORITY_CLASS")
    )
    breakaway = getattr(subprocess, "CREATE_BREAKAWAY_FROM_JOB", 0)
    with open(log_path, "ab") as out:
        # Away from the scheduled task's job first, so a milk-ops restart (a deploy) does not kill a running stage (R52)
        for extra in (breakaway, 0) if breakaway else (0,):
            try:
                subprocess.Popen(
                    argv, cwd=cwd, stdin=subprocess.DEVNULL, stdout=out, stderr=out, creationflags=flags | extra
                )
            except OSError as exc:
                refused = isinstance(exc, PermissionError) or getattr(exc, "winerror", None) == 5
                if not (extra and refused):  # only a refused breakaway is tried again, without it
                    raise
                log.warning("stage launch: Windows refused breakaway from the job (%s); launching inside it", exc)
                continue
            log.info("stage launched %s the task's job: %s", "outside" if extra else "inside", " ".join(argv[-4:]))
            return


def start_child(argv: list[str], cwd: Path, log: Path) -> subprocess.Popen:
    """Starts a child at idle priority, so it never slows the counting worker, and returns it at once without waiting.
    Its output is appended to `log`; the caller polls the child and kills it when it runs too long."""
    log.parent.mkdir(parents=True, exist_ok=True)
    flags = getattr(subprocess, "IDLE_PRIORITY_CLASS", 0)
    with open(log, "ab") as log_file:  # the child keeps its own handle: this one is closed when it has started
        return subprocess.Popen(
            argv, cwd=cwd, stdin=subprocess.DEVNULL, stdout=log_file, stderr=log_file, creationflags=flags
        )


def restart_worker_task() -> None:
    """Stops and starts the scheduled task that keeps the counting worker running."""
    command = "Stop-ScheduledTask -TaskName milk-worker; Start-ScheduledTask -TaskName milk-worker"
    subprocess.run(["powershell", "-NoProfile", "-Command", command], check=True, timeout=180)


def _captures_since(captures_table, camera_id: str, store_code: str, since: str | None, filter_expr, projection: str):
    """The captures of this camera from the day of `since` on (capture ids are CAP-<store code>-<YYYYMMDD>-<HHMMSS>)
    that pass `filter_expr`, with the attributes of `projection`, all pages."""
    day = (since or "")[:10].replace("-", "")
    low, high = f"CAP-{store_code}-{day}", f"CAP-{store_code}-~"
    kwargs = {
        "KeyConditionExpression": Key("camera_id").eq(camera_id) & Key("capture_id").between(low, high),
        "FilterExpression": filter_expr,
        "ProjectionExpression": projection,
    }
    resp = captures_table.query(**kwargs)
    items = resp.get("Items", [])
    while "LastEvaluatedKey" in resp:
        resp = captures_table.query(ExclusiveStartKey=resp["LastEvaluatedKey"], **kwargs)
        items.extend(resp.get("Items", []))
    return [_plain(item) for item in items]


def night_reader_for(captures_table, camera_id: str, store_code: str) -> NightReader:
    """Reads, from the backend's captures table, the captures of this camera taken with the display away that a
    candidate has read since its parallel run started, with the live release's boxes of each, which the night rule
    holds the candidate to."""

    def read(version: str, since: str | None) -> list[dict]:
        return _captures_since(
            captures_table,
            camera_id,
            store_code,
            since,
            Attr("candidate_version").eq(version) & Attr("display_visible").eq(False),
            "display_visible, candidate_version, candidate_detections_json, detections_json",
        )

    return read


def captures_reader_for(captures_table, camera_id: str, store_code: str) -> CapturesReader:
    """Reads, from the backend's captures table, every capture of this camera that a candidate has read since the day
    its parallel run started, with the live release's boxes and the candidate's: what the label-free comparison
    reads."""

    def read(version: str, since: str | None) -> list[dict]:
        return _captures_since(
            captures_table,
            camera_id,
            store_code,
            since,
            Attr("candidate_version").eq(version),
            "capture_id, capture_timestamp, display_visible, detections_json, candidate_version, "
            "candidate_detections_json",
        )

    return read


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Carry out the Model page's requests on the counting machine.")
    parser.add_argument(
        "--root", required=True, type=Path, help="the counting machine's folder; releases are in <root>/releases"
    )
    parser.add_argument("--camera", required=True, help="camera id, e.g. CAM-S01-A")
    parser.add_argument("--store-code", required=True, help="store code in capture ids, e.g. S01")
    parser.add_argument("--env", default="development", help="backend environment in the table names")
    parser.add_argument("--audits-table", help="default milk-backend-<env>-audits")
    parser.add_argument("--corrections-table", help="default milk-backend-<env>-corrections")
    parser.add_argument("--region", default="ap-southeast-1")
    parser.add_argument("--interval", type=float, default=60.0, help="seconds between turns")
    parser.add_argument("--once", action="store_true", help="one turn, then exit")
    args = parser.parse_args(argv)
    args.audits_table = args.audits_table or f"milk-backend-{args.env}-audits"
    args.corrections_table = args.corrections_table or f"milk-backend-{args.env}-corrections"
    return args


def main(argv: list[str] | None = None) -> None:
    args = parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

    import boto3

    dynamodb = boto3.resource("dynamodb", region_name=args.region)
    captures = dynamodb.Table(f"milk-backend-{args.env}-captures")
    audits = dynamodb.Table(args.audits_table)
    runner = Runner(
        args.root / "releases",
        args.camera,
        dynamodb.Table(f"milk-backend-{args.env}-model-versions"),
        restart=restart_worker_task,
        night_reader=night_reader_for(captures, args.camera, args.store_code),
        captures_reader=captures_reader_for(captures, args.camera, args.store_code),
        layout=Layout(args.root, args.camera),
        audits_reader=lambda: scan_audits(audits, args.camera),
        corrections_table=dynamodb.Table(args.corrections_table),
        audits_table=audits,
    )
    while True:
        try:
            runner.tick()
        except Exception:  # noqa: BLE001 - AWS or the disk may be away for a while; try again next turn
            log.exception("turn failed")
        if args.once:
            return
        time.sleep(args.interval)


if __name__ == "__main__":
    main()
