"""Label frames of the Model page (spec docs/superpowers/specs/2026-11-23-model-quality-page-design.md): the queue, one
frame, saving and skipping it, the answer key, and the keeping of a can's answer along a day."""

from __future__ import annotations

import json
import os
import uuid
from datetime import datetime
from typing import Any

import blind_labels
import compare
import keep_store
import label_checks
import label_home
import model_versions
from api_core import (
    ADMIN_GROUPS,
    ANALYTICS_BUCKET,
    AUDITS_TABLE,
    ICT,
    MODEL_VERSIONS_TABLE,
    SKU_MASTER_TABLE,
    _json_response,
    _parse_body,
    _presign_frame,
    _require_groups,
    _within_days,
)
from api_reads import _is_scoring, _purpose, _whole_audit
from audit_scoring import SKIP_REASONS, validate_labels
from common import DEFAULT_ALIAS_MAP, from_dynamodb, scan_all, to_dynamodb_safe

# What the browser is never told about a frame: that it is a check sheet, whose it is, or that it is an answer key
# (operations-loop design 5.4: a labeller is not told which frame has a known answer)
# picked_by and correction_id are left out for the same reason: every sampled training frame has picked_by and a
# check sheet never does.
_NOT_TOLD = (
    "check_of",
    "assigned_to",
    "answer_key",
    "answer_key_by",
    "answer_key_at",
    "picked_by",
    "correction_id",
)


def _without_source(entries: list[dict]) -> list[dict]:
    """Verdicts or marks without `kept_from`: where a kept answer was given stays on the server (spec 5.5)."""
    return [{k: v for k, v in entry.items() if k != "kept_from"} for entry in entries]


def _audit_view(item: dict[str, Any], look: blind_labels.LookAlikes = blind_labels.NONE) -> dict[str, Any]:
    """The audit as the browser gets it: no box says which release drew it or carries its look, no answer or mark says
    where a kept answer came from, and nothing says the frame is a check sheet or an answer key. With `look`
    (_look_alikes), a box named as a product that has look-alikes shows no name and only the answers given without the
    name are shown again (spec 2026-11-28-blind-flavour-labels-design)."""
    out = _whole_audit(item)
    stored = out["ai_boxes"]
    out["verdicts"] = _without_source(blind_labels.serve_verdicts(stored, out["verdicts"], look))
    out["missed"] = _without_source(out["missed"])
    out["ai_boxes"] = compare.public_boxes(blind_labels.serve_boxes(stored, look))
    for name in _NOT_TOLD:
        out.pop(name, None)
    return out


def _find_audit(ddb, audit_id: str) -> dict[str, Any] | None:
    found = [a for a in scan_all(ddb.Table(AUDITS_TABLE)) if a.get("audit_id") == audit_id]
    return found[0] if found else None


def _in_my_queue(audit: dict[str, Any], user: dict[str, Any]) -> bool:
    """Every frame is everyone's, except a check sheet: that one exists for its labeller alone."""
    return not label_checks.is_sheet(audit) or audit.get("assigned_to") == user["email"]


def _find_my_audit(ddb, audit_id: str, user: dict[str, Any]) -> dict[str, Any] | None:
    """The audit, unless it is another labeller's check sheet: to anyone else that sheet does not exist."""
    audit = _find_audit(ddb, audit_id)
    return audit if audit and _in_my_queue(audit, user) else None


def _assign_check(ddb, user: dict[str, Any]) -> None:
    """After a labeller saved a frame: when their next frame is due to be a check (label_checks.due) and an answer
    key suits them, puts a check sheet of the newest such key in their queue. Never fails the save."""
    try:
        audits = scan_all(ddb.Table(AUDITS_TABLE))
        email = user["email"]
        if not label_checks.due(audits, email):
            return
        keys = label_checks.eligible_keys(audits, email)
        if not keys:
            return
        now_iso = datetime.now(ICT).isoformat(timespec="seconds")
        sheet = label_checks.sheet_for(label_checks.newest_key(keys), email, now_iso, uuid.uuid4().hex[:8])
        ddb.Table(AUDITS_TABLE).put_item(Item=to_dynamodb_safe(sheet))
    except Exception as exc:  # noqa: BLE001 - the labels are saved; a check that cannot be made is only logged
        print(json.dumps({"check_sheet_failed": repr(exc)}))


def _choices_of(masters: list[dict[str, Any]]) -> dict[str, str]:
    """Model label -> official product name from rows carrying `model_alias` and `sku_id`, the built-in alias table
    for the rest."""
    choices = {s["model_alias"]: s["sku_id"] for s in masters if s.get("model_alias")}
    for label, entry in DEFAULT_ALIAS_MAP.items():
        choices.setdefault(label, entry["sku_id"])
    return choices


def _sku_choices(ddb) -> dict[str, str]:
    """Model label -> official product name: SKU Master first, the built-in alias table for the rest."""
    return _choices_of(scan_all(ddb.Table(SKU_MASTER_TABLE)))


def _look_alikes(masters: list[dict[str, Any]]) -> blind_labels.LookAlikes:
    """Which boxes the labeller sees without the model's name: the look-alike groups of the catalogue (SKU Master
    first, the built-in alias table for the rest), or none when LABEL_BLIND_FLAVOURS is "0"."""
    if os.environ.get("LABEL_BLIND_FLAVOURS", "1") == "0":
        return blind_labels.NONE
    return blind_labels.look_alike_groups(masters, DEFAULT_ALIAS_MAP)


# The labelling rule frames are saved under. A (24/11): Slide cans on the display's top tray. B (25/11, spec
# 2026-11-25-th-store-view): every unit of the store's shelf plan whose face, lid or top shows, so the TH packs too.
LABEL_RULE = "B"


def _before_current_rule(audit: dict[str, Any]) -> bool:
    """A done scoring frame labelled under an older rule (label_rule not LABEL_RULE): its numbers follow that rule
    until the team relabels it."""
    return audit.get("status") == "done" and _is_scoring(audit) and audit.get("label_rule") != LABEL_RULE


# --- Keeping (spec 2026-12-02-label-studio-design 5.2-5.4, 5.10; the rule is keep.py, the table keep_store.py) -------
# Off unless the API Lambda's LABEL_KEEP is "1" (template parameter LabelKeep). Then a box keeps the answer a person
# gave earlier that day at the same place with the same look, only new or changed spots are asked, and the frames that
# have nothing to ask are closed by the system: after a save or a skip, and before the queue or the opening page is
# read. A row that cannot be a frame (bad JSON, a box without a place, ...) is left out of its day where the day is
# read (keep_store.day_frames logs it; Ruling R25): the rest of the day keeps keeping, and that frame is served and
# saved as with keeping off. Nothing else is caught here: a programming error surfaces as a 500 with its traceback.


def _keep_switches() -> tuple[bool, bool]:
    """(keeping on, "no box here now" questions on), read at request time: keeping only when LABEL_KEEP is "1"; with
    it the lost-box questions, unless LABEL_KEEP_LOST is "0"."""
    on = os.environ.get("LABEL_KEEP") == "1"
    return on, on and os.environ.get("LABEL_KEEP_LOST", "1") != "0"


def _day_of(audit: dict[str, Any]) -> tuple[str, str, str]:
    """(store, camera, day) of a frame: the camera-day keeping reads it with."""
    return audit["store_id"], str(audit.get("camera_id") or ""), str(audit.get("capture_timestamp") or "")[:10]


def _keep_plan(ddb, audit: dict[str, Any], masters: list[dict[str, Any]], lost_on: bool):
    """(the keep plan of a pending hourly frame, its day's frames as read, the day's rows as read): keep_store.plan_for
    on the frame's camera-day, with the catalogue, the look-alikes and the rule a save uses. (None, [], None) when there
    is nothing to read (it would get no plan: then every box is asked, as with keeping off); a plan of None, the day
    read, also for a row that cannot be a frame (frames_of leaves it out)."""
    if not keep_store.is_hourly(audit) or audit.get("status") != "pending":
        return None, [], None  # plan_for gives none: nothing to read
    store_id, camera_id, day = _day_of(audit)
    rows = keep_store.day_rows(ddb.Table(AUDITS_TABLE), store_id, camera_id, day)
    frames = keep_store.frames_of(rows)
    catalog, look = set(_choices_of(masters)), _look_alikes(masters)
    plan = keep_store.plan_for(frames, audit["audit_id"], catalog, LABEL_RULE, lost_on=lost_on, look_alikes=look)
    return plan, frames, rows


def _day_following(
    ddb,
    store_id: str,
    camera_id: str,
    day: str,
    masters: list[dict[str, Any]],
    source: str | None = None,
    corrections=(),
    moved=(),
) -> list[dict]:
    """One camera-day's frames (keep_store.day_frames), read now, after what was kept from the frame `source` has
    followed the answers a person changed on it (keep_store.follow, with the look-alikes a save uses): `corrections`
    (box source, new answer) and `moved` (x, y, the product of the mark there now or None); the frames follow what was
    written."""
    table = ddb.Table(AUDITS_TABLE)
    frames = keep_store.day_frames(table, store_id, camera_id, day)
    if source is not None and (corrections or moved):
        keep_store.follow(table, frames, source, boxes=corrections, marks=moved, look_alikes=_look_alikes(masters))
    return frames


def _walk_day(
    ddb,
    store_id: str,
    camera_id: str,
    day: str,
    masters: list[dict[str, Any]],
    lost_on: bool,
    source: str | None = None,
    corrections=(),
    moved=(),
):
    """Closes what one camera-day can close now (keep_store.advance_day, with the catalogue, look-alikes and rule a save
    uses), once what was kept from the answers a person changed on the frame `source` has followed them
    (_day_following), so nothing closes with an answer a person has just changed: (the audit ids closed, in order; the
    day's frames after the walk)."""
    now = datetime.now(ICT).isoformat(timespec="seconds")
    frames = _day_following(ddb, store_id, camera_id, day, masters, source, corrections, moved)
    catalog, look = set(_choices_of(masters)), _look_alikes(masters)
    closed = keep_store.advance_day(ddb.Table(AUDITS_TABLE), frames, catalog, look, LABEL_RULE, now, lost_on=lost_on)
    return closed, frames


def _walk_waiting_days(
    ddb, audits: list[dict[str, Any]], masters=None, switches: tuple[bool, bool] | None = None
) -> tuple[list[str], dict[tuple[str, str, str], list[dict]]]:
    """With keeping on: walks every camera-day that has a pending hourly frame among `audits` (rows already read), so
    nobody is handed a frame the system can close: (the audit ids closed, each walked camera-day's frames as they are
    after the walk, by (store, camera, day)). Nothing, and no frames, with keeping off. `masters` (a function giving
    the SKU Master rows) and `switches` (_keep_switches) are the caller's when it has them already."""
    keeping, lost_on = switches or _keep_switches()
    days = sorted(
        {_day_of(a) for a in audits if a.get("status") == "pending" and keep_store.is_hourly(a)} if keeping else set()
    )
    if not days:
        return [], {}
    rows = masters() if masters else scan_all(ddb.Table(SKU_MASTER_TABLE))
    closed: list[str] = []
    read: dict[tuple[str, str, str], list[dict]] = {}
    for day in days:
        ids, read[day] = _walk_day(ddb, *day, rows, lost_on)
        closed += ids
    return closed, read


def _close_waiting_days(ddb, audits: list[dict[str, Any]]) -> list[str]:
    """_walk_waiting_days, the audit ids it closed."""
    return _walk_waiting_days(ddb, audits)[0]


def _lone_sheets(ddb, audits: list[dict[str, Any]]) -> set[str]:
    """The waiting check sheets of cameras that have no shelf job to put them in: not listed and not counted."""
    waiting = [a for a in audits if a.get("status") == "pending"]
    lone: set[str] = set()
    for camera_id in {a.get("camera_id") for a in waiting if label_checks.is_sheet(a)}:
        frames = [a for a in waiting if a.get("camera_id") == camera_id]
        key = {"camera_id": camera_id, "version_id": model_versions.STATE_ID}
        state = ddb.Table(MODEL_VERSIONS_TABLE).get_item(Key=key).get("Item") or {}
        if not label_home.has_shelf_job(frames, (state.get("training") or {}).get("holdout_day")):
            lone.update(a["audit_id"] for a in frames if label_checks.is_sheet(a))
    return lone


def _handle_model_audits(event: dict[str, Any], user: dict[str, Any], ddb) -> dict[str, Any]:
    """Audits of the last `days` days (0: all), newest first, optionally of one status; old_rule=1 keeps only the
    frames labelled under an older rule, for the Model page's "Relabel them". counts are always those of the range.
    A check sheet is listed, and counted, for its own labeller only, and only while its camera has a shelf job to put
    it in; it reads like any frame of its purpose. With
    keeping on, the frames of the range the system can close are closed first and the list is read again."""
    params = event.get("queryStringParameters") or {}
    status = params.get("status") or ""
    days = int(params.get("days") or 7)
    old_rule = params.get("old_rule") in ("1", "true")

    def in_range() -> list[dict[str, Any]]:
        mine = [a for a in scan_all(ddb.Table(AUDITS_TABLE)) if _in_my_queue(a, user)]
        lone = _lone_sheets(ddb, mine)  # judged on every waiting frame, as the worklist is, not on the range
        return [
            a for a in mine if a["audit_id"] not in lone and _within_days(str(a.get("capture_timestamp", "")), days)
        ]

    audits = in_range()
    if _close_waiting_days(ddb, audits):
        audits = in_range()
    counts = {s: sum(1 for a in audits if a.get("status") == s) for s in ("pending", "done", "skipped")}
    chosen = sorted(
        (a for a in audits if (not status or a.get("status") == status) and (not old_rule or _before_current_rule(a))),
        key=lambda a: str(a.get("capture_timestamp", "")),
        reverse=True,
    )
    items = [
        {
            "audit_id": a["audit_id"],
            "camera_id": a.get("camera_id"),
            "capture_id": a.get("capture_id"),
            "capture_timestamp": a.get("capture_timestamp"),
            "model_version": a.get("model_version"),
            "purpose": _purpose(a),
            "status": a.get("status"),
            "n_boxes": len(json.loads(a.get("ai_boxes_json") or "[]")),
            "labeled_by": a.get("labeled_by"),
            "label_rule": a.get("label_rule"),
            # when the frame entered the queue: the labeller gets frames in this order, so a check sheet comes
            # as the newest frame, whatever the age of its picture
            "queue_at": a.get("sampled_at") or a.get("capture_timestamp"),
        }
        for a in chosen
    ]
    return _json_response(200, {"items": items, "counts": counts}, event)


def _labeller_view(audit: dict[str, Any], masters: list[dict[str, Any]], s3) -> dict[str, Any]:
    """One frame as a labeller opens it (GET /model/audits/{id}): _audit_view with the look-alikes of the catalogue,
    the "flavour not visible" groups, a link to the picture and the products to pick from."""
    look = _look_alikes(masters)
    view = _audit_view(audit, look)
    view["missed_groups"] = blind_labels.missed_groups(look)
    view["frame_url"] = _presign_frame(s3, audit.get("image_key", ""), ANALYTICS_BUCKET)
    view["sku_choices"] = sorted(
        ({"label": label, "name": name} for label, name in _choices_of(masters).items()), key=lambda c: c["name"]
    )
    return view


def _handle_model_audit_get(audit_id: str, event: dict[str, Any], user: dict[str, Any], s3, ddb) -> dict[str, Any]:
    audit = _find_my_audit(ddb, audit_id, user)
    if not audit:
        return _json_response(404, {"error": "NOT_FOUND", "audit_id": audit_id}, event)
    return _json_response(200, _labeller_view(audit, scan_all(ddb.Table(SKU_MASTER_TABLE)), s3), event)


def _set_audit(ddb, audit: dict[str, Any], values: dict[str, Any], remove: tuple[str, ...] = ()) -> dict[str, Any]:
    names = {f"#{k}": k for k in values}
    expr = "SET " + ", ".join(f"#{k} = :{k}" for k in values)
    if remove:
        expr += " REMOVE " + ", ".join(remove)
    table = ddb.Table(AUDITS_TABLE)
    key = {"store_id": audit["store_id"], "audit_id": audit["audit_id"]}
    table.update_item(
        Key=key,
        UpdateExpression=expr,
        ExpressionAttributeNames=names,
        ExpressionAttributeValues={f":{k}": v for k, v in values.items()},
    )
    return from_dynamodb(table.get_item(Key=key)["Item"])


def _handle_model_audit_put(audit_id: str, event: dict[str, Any], user: dict[str, Any], ddb) -> dict[str, Any]:
    audit = _find_my_audit(ddb, audit_id, user)
    if not audit:
        return _json_response(404, {"error": "NOT_FOUND", "audit_id": audit_id}, event)
    body = _parse_body(event)
    verdicts, missed = body.get("verdicts"), body.get("missed")
    if not isinstance(verdicts, list) or not isinstance(missed, list):
        return _json_response(400, {"error": "INVALID_LABELS", "message": "verdicts and missed must be lists"}, event)
    if body.get("misses_checked") is not True:
        return _json_response(
            400,
            {
                "error": "INVALID_LABELS",
                "message": "misses_checked must be true: check for cans the model missed",
            },
            event,
        )
    masters = scan_all(ddb.Table(SKU_MASTER_TABLE))
    look = _look_alikes(masters)
    stored_boxes = json.loads(audit.get("ai_boxes_json") or "[]")
    errors = _labels_errors(stored_boxes, verdicts, missed, masters, look)
    if errors:
        return _json_response(400, {"error": "INVALID_LABELS", "message": "; ".join(errors)}, event)
    # a flavour picked on a box shown without its name is stored as Right or Wrong SKU, marked blind
    clean_verdicts = blind_labels.normalise_answers(
        stored_boxes,
        [
            {
                "box_id": v["box_id"],
                "verdict": v["verdict"],
                **({"true_sku_id": v["true_sku_id"]} if v["verdict"] == "wrong_sku" else {}),
            }
            for v in verdicts
        ],
        look,
    )
    saved = _store_labels(ddb, audit, user, clean_verdicts, _clean_missed(missed, look))
    return _json_response(200, _audit_view(saved, look), event)


def _labels_errors(
    stored_boxes: list[dict], verdicts: list[dict], missed: list[dict], masters: list[dict[str, Any]], look
) -> list[str]:
    """What stops a labelling from being saved (both label routes): validate_labels against the catalogue and its
    "flavour not visible" groups, and a missed point without numbers x and y."""
    groups = [g["look_alikes"] for g in blind_labels.missed_groups(look)]
    errors = validate_labels(stored_boxes, verdicts, missed, set(_choices_of(masters)), groups=groups)
    if any(not isinstance(m.get("x"), (int, float)) or not isinstance(m.get("y"), (int, float)) for m in missed):
        errors.append("every missed point needs numbers x and y")
    return errors


def _clean_missed(missed: list[dict], look: blind_labels.LookAlikes) -> list[dict]:
    """The missed points as they are stored: a product and x, y, or a "flavour not visible" group in its order."""
    return [
        {"sku_id": m["sku_id"], "x": m["x"], "y": m["y"]}
        if m.get("sku_id") is not None
        else {
            "sku_id": None,
            "look_alikes": blind_labels.find_group(look, m["look_alikes"]),
            "x": m["x"],
            "y": m["y"],
        }
        for m in missed
    ]


def _store_labels(
    ddb,
    audit: dict[str, Any],
    user: dict[str, Any],
    verdicts: list[dict],
    missed: list[dict],
    extra: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Saves a person's labelling of a frame (both label routes) and returns the stored row; then, unless the frame
    is a check sheet, puts a check in their queue when one is due. `extra`: more fields to write (a save under a keep
    plan writes checks_json and lost_json). The frame becomes the person's: whatever the row held when they read it,
    `keep_closed` goes (the system may close a frame between a person's read and their write; their save wins, and
    the row must not go on saying the system closed it)."""
    saved = _set_audit(
        ddb,
        audit,
        {
            "verdicts_json": json.dumps(verdicts, separators=(",", ":")),
            "missed_json": json.dumps(missed, separators=(",", ":")),
            "status": "done",
            "label_rule": LABEL_RULE,
            "misses_checked": True,
            "labeled_by": user["email"],
            "labeled_at": datetime.now(ICT).isoformat(timespec="seconds"),
            **(extra or {}),
        },
        remove=("skip_reason", "skip_note", "keep_closed"),
    )
    if not label_checks.is_sheet(saved):  # answering a check is not a frame towards the next one
        _assign_check(ddb, user)
    return saved


_KEY_FIELDS = ("answer_key", "answer_key_by", "answer_key_at", "key_verdicts_json", "key_missed_json")


def _handle_model_answer_key(audit_id: str, event: dict[str, Any], user: dict[str, Any], ddb) -> dict[str, Any]:
    """A team admin vouches for a labelled frame's answers ({"on": true}) or takes that back ({"on": false}). The
    key keeps a copy of the answers as they are now: labelling the frame again later does not move the key."""
    denied = _require_groups(user, ADMIN_GROUPS, event)
    if denied:
        return denied
    audit = _find_my_audit(ddb, audit_id, user)
    if not audit:
        return _json_response(404, {"error": "NOT_FOUND", "audit_id": audit_id}, event)
    on = _parse_body(event).get("on")
    if not isinstance(on, bool):
        return _json_response(400, {"error": "INVALID_BODY", "message": "on must be true or false"}, event)
    if on:
        reason = label_checks.can_be_key(audit)
        if reason:
            return _json_response(400, {"error": "NOT_A_KEY_FRAME", "message": reason}, event)
        _set_audit(
            ddb,
            audit,
            {
                "answer_key": True,
                "answer_key_by": user["email"],
                "answer_key_at": datetime.now(ICT).isoformat(timespec="seconds"),
                "key_verdicts_json": audit.get("verdicts_json") or "[]",
                "key_missed_json": audit.get("missed_json") or "[]",
            },
        )
    else:
        ddb.Table(AUDITS_TABLE).update_item(
            Key={"store_id": audit["store_id"], "audit_id": audit["audit_id"]},
            UpdateExpression="REMOVE " + ", ".join(_KEY_FIELDS),
        )
    return _json_response(200, {"audit_id": audit_id, "answer_key": on}, event)


def _given(answers_json: str | None) -> int:
    """How many of the stored answers (verdicts or marks) a person gave: those kept from an earlier one are not."""
    return sum(1 for x in json.loads(answers_json or "[]") if not x.get("kept_from"))


def _label_tally(audits: list[dict[str, Any]]) -> dict[str, int]:
    """Frames a person saved, and the answers they gave on them (a kept answer is not theirs)."""
    return {
        "frames": len(audits),
        "boxes": sum(_given(a.get("verdicts_json")) for a in audits),
        "missed": sum(_given(a.get("missed_json")) for a in audits),
    }


def _handle_model_audit_skip(audit_id: str, event: dict[str, Any], user: dict[str, Any], ddb) -> dict[str, Any]:
    """Skips a frame with a reason; answers the frame as the audit route serves it. With keeping on, the day of a
    skipped hourly frame is walked (the frames behind it may close now) and the answer also says what a save says:
    `closed`, the frames the system closed, and `next`, the first hourly frame after this one still waiting (null when
    none); otherwise the answer is the frame alone, as before."""
    audit = _find_my_audit(ddb, audit_id, user)
    if not audit:
        return _json_response(404, {"error": "NOT_FOUND", "audit_id": audit_id}, event)
    body = _parse_body(event)
    if body.get("reason") not in SKIP_REASONS:
        return _json_response(
            400, {"error": "INVALID_REASON", "message": f"reason must be one of {list(SKIP_REASONS)}"}, event
        )
    saved = _set_audit(
        ddb,
        audit,
        {
            "status": "skipped",
            "skip_reason": body["reason"],
            "skip_note": str(body.get("note") or "")[:500],
            "labeled_by": user["email"],
            "labeled_at": datetime.now(ICT).isoformat(timespec="seconds"),
        },
        remove=("keep_closed",),  # a person's skip: the row no longer says the system closed it
    )
    masters = scan_all(ddb.Table(SKU_MASTER_TABLE))
    keeping, lost_on = _keep_switches()
    out = _audit_view(saved, _look_alikes(masters))
    if keeping and keep_store.is_hourly(saved):  # the frames behind it may close now
        closed, frames = _walk_day(ddb, *_day_of(saved), masters, lost_on)
        out = {**out, "closed": closed, "next": keep_store.next_waiting(frames, audit_id)}
    return _json_response(200, out, event)
