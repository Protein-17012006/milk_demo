"""The Model page's numbers: summary, live health, labellers, versions and the requests to change the live one."""

from __future__ import annotations

import json
import uuid
from collections import defaultdict
from typing import Any

import blind_labels
import compare
import keep
import label_agreement
import label_checks
import model_versions
import shelf
from api_audits import _before_current_rule, _choices_of, _label_tally, _look_alikes, _sku_choices
from api_core import (
    ADMIN_GROUPS,
    AUDITS_TABLE,
    CAPTURES_TABLE,
    MODEL_HEALTH_TABLE,
    MODEL_VERSIONS_TABLE,
    SHELF_TABLE,
    SKU_MASTER_TABLE,
    _hour_within_days,
    _json_response,
    _now,
    _parse_body,
    _require_groups,
    _within_days,
)
from api_reads import _display_of, _is_scoring, _purpose, _scored_view, _store_item, _whole_audit
from api_shelf_plan import _suggested_skus
from audit_scoring import check_level, display_agreement, summarize
from boto3.dynamodb.conditions import Key
from botocore.exceptions import ClientError
from common import from_dynamodb, query_all, scan_all


def _live_version_with_labels(ddb, camera_ids: list[str]) -> dict[str, Any] | None:
    """The live release of one of these cameras that was trained with people's labels (its row carries
    label_frames, written by the training run), or None: no live release has used a label yet."""
    if not MODEL_VERSIONS_TABLE:
        return None
    table = ddb.Table(MODEL_VERSIONS_TABLE)
    for camera_id in camera_ids:
        state = table.get_item(Key={"camera_id": camera_id, "version_id": model_versions.STATE_ID}).get("Item") or {}
        if not state.get("live"):
            continue
        row = from_dynamodb(table.get_item(Key={"camera_id": camera_id, "version_id": state["live"]}).get("Item"))
        if row and row.get("label_frames"):
            return {
                "version_id": row["version_id"],
                "live_since": row.get("decided_at") or row.get("created_at"),
                "label_frames": row["label_frames"],
            }
    return None


def _handle_model_my_labels(event: dict[str, Any], user: dict[str, Any], ddb) -> dict[str, Any]:
    """What the signed-in labeller has labelled, and whether a live release was trained with people's labels
    (operations-loop design 5.4: a labeller sees where their labels are). teaching counts training, review and
    comparison frames; scoring frames only measure the model and are never used to train it. Check sheets are not
    counted: they are not labels of the store's frames."""
    mine = [
        a
        for a in scan_all(ddb.Table(AUDITS_TABLE))
        if a.get("status") == "done"
        and a.get("labeled_by") == user["email"]
        and a.get("labeled_by") != keep.KEPT_BY  # the system is not a labeller
        and not label_checks.is_sheet(a)
    ]
    teaching = [a for a in mine if _purpose(a) in ("training", "review", "compare")]
    cameras = sorted({a["camera_id"] for a in teaching if a.get("camera_id")})
    return _json_response(
        200,
        {
            "teaching": _label_tally(teaching),
            "scoring": _label_tally([a for a in mine if _is_scoring(a)]),
            "in_live_version": _live_version_with_labels(ddb, cameras),
        },
        event,
    )


def _handle_model_labellers(event: dict[str, Any], user: dict[str, Any], ddb) -> dict[str, Any]:
    """For team admins only: each labeller's agreement with the answer keys on the check sheets they answered, by
    week, and the answer keys there are with how many sheets each has had. A sheet whose frame is no longer a key
    is left out: nobody vouches for those answers any more."""
    denied = _require_groups(user, ADMIN_GROUPS, event)
    if denied:
        return denied
    audits = scan_all(ddb.Table(AUDITS_TABLE))
    keys = {a["audit_id"]: a for a in audits if a.get("answer_key") is True and not label_checks.is_sheet(a)}
    sheets = [a for a in audits if label_checks.is_sheet(a) and a.get("check_of") in keys]
    pairs = [
        (
            {
                "key_verdicts": json.loads(keys[s["check_of"]].get("key_verdicts_json") or "[]"),
                "key_missed": json.loads(keys[s["check_of"]].get("key_missed_json") or "[]"),
            },
            _whole_audit(s),
        )
        for s in sheets
        if s.get("status") == "done"
    ]
    key_rows = [
        {
            "audit_id": k["audit_id"],
            "capture_timestamp": k.get("capture_timestamp"),
            "answer_key_by": k.get("answer_key_by"),
            "answer_key_at": k.get("answer_key_at"),
            "sheets_done": sum(1 for s in sheets if s["check_of"] == k["audit_id"] and s.get("status") == "done"),
            "sheets_pending": sum(1 for s in sheets if s["check_of"] == k["audit_id"] and s.get("status") == "pending"),
        }
        for k in sorted(keys.values(), key=lambda k: str(k.get("answer_key_at", "")), reverse=True)
    ]
    return _json_response(
        200,
        {
            "rows": label_agreement.weekly(pairs),
            "keys": key_rows,
            "check_every": label_checks.CHECK_EVERY,
            # labellers whose checks have stopped: no key is left that they did not label, mark or get already
            "without_key": label_checks.without_key(audits),
        },
        event,
    )


def _expected_labels(ddb, store_ids: set[str], label_of: dict[str, str]) -> dict[str, set[str]]:
    """Per store, the model labels of the SKUs it must carry: its saved shelf plan, else the suggestion, as the
    Dashboard counts them. Kept apart, so that a frame is never held to another store's SKUs. A suggestion that cannot
    be read gives none: the Model page must still answer."""
    plans: dict[str, set[str]] = {}
    for store_id in sorted(store_ids):
        names = list((_store_item(ddb, store_id) or {}).get("expected_skus") or [])
        if not names and SHELF_TABLE:
            try:
                names = [s["sku_id"] for s in _suggested_skus(ddb, store_id)]
            except ClientError as exc:
                print(json.dumps({"model_summary_plan_failed": store_id, "error": repr(exc)}))
        plans[store_id] = {label_of.get(name, name) for name in names}
    return plans


def _checks_of(ddb, audits: list[dict[str, Any]]) -> dict[tuple[str, str], dict[str, Any]]:
    """The check# items of the audits' 5-minute buckets, by (store_id, key): one Query per store over the range of
    its audits' buckets (the Lambda role may Query the shelf table, not BatchGetItem), projected to the fields the
    comparison reads. A store whose checks cannot be read has none: the Model page still answers."""
    wanted: dict[str, set[str]] = defaultdict(set)
    for a in audits:
        wanted[a["store_id"]].add(f"check#{shelf.bucket_of(a['capture_timestamp'])}")
    if not SHELF_TABLE:
        return {}
    names = {"#k": "key", "#c": "counts", "#m": "measurable", "#cam": "cameras"}
    found: dict[tuple[str, str], dict[str, Any]] = {}
    for store_id, keys in sorted(wanted.items()):
        cond = Key("store_id").eq(store_id) & Key("key").between(min(keys), max(keys))
        try:
            items = query_all(
                ddb.Table(SHELF_TABLE),
                KeyConditionExpression=cond,
                ProjectionExpression=", ".join(names),
                ExpressionAttributeNames=names,
            )
        except ClientError as exc:
            print(json.dumps({"model_summary_checks_failed": store_id, "error": repr(exc)}))
            continue
        found.update({(store_id, item["key"]): item for item in items if item["key"] in keys})
    return found


def _check_pairs(
    audits: list[dict[str, Any]], checks: dict[tuple[str, str], dict[str, Any]], label_of: dict[str, str]
) -> list[tuple[dict[str, Any], dict[str, int]]]:
    """Each audit with the counts, by model label, of the check that holds it. Left out: no check, a check that was
    not measurable (an old item without the field was), and a check counted from other cameras too (a store-wide sum
    is not one frame's truth)."""
    pairs = []
    for a in audits:
        check = checks.get((a["store_id"], f"check#{shelf.bucket_of(a['capture_timestamp'])}"))
        if not check or check.get("measurable", True) is False:
            continue
        if (check.get("cameras") or [a.get("camera_id")]) != [a.get("camera_id")]:
            continue
        counts: dict[str, int] = defaultdict(int)
        for name, units in (check.get("counts") or {}).items():
            counts[label_of.get(name, name)] += int(units)
        pairs.append((a, dict(counts)))
    return pairs


def _against_the_shelf(
    ddb, audits: list[dict[str, Any]]
) -> tuple[dict[str, set[str]], list[tuple[dict, dict[str, int]]]]:
    """Per store, the model labels it must carry, and the audits paired with their 5-minute checks."""
    label_of = {name: label for label, name in sorted(_sku_choices(ddb).items())}
    plans = _expected_labels(ddb, {a["store_id"] for a in audits}, label_of)
    return plans, _check_pairs(audits, _checks_of(ddb, audits), label_of)


def _handle_model_summary(event: dict[str, Any], ddb) -> dict[str, Any]:
    params = event.get("queryStringParameters") or {}
    days = int(params.get("days") or 7)
    version = params.get("model_version") or "all"
    scoring = [
        a
        for a in scan_all(ddb.Table(AUDITS_TABLE))
        if _is_scoring(a) and _within_days(str(a.get("capture_timestamp", "")), days)
    ]
    done = [a for a in scoring if a.get("status") == "done"]
    latest: dict[str, str] = {}
    for a in done:
        v = a.get("model_version") or "unknown"
        latest[v] = max(latest.get(v, ""), str(a.get("capture_timestamp", "")))
    in_version = [a for a in scoring if version == "all" or (a.get("model_version") or "unknown") == version]
    chosen = [_scored_view(a) for a in in_version if a.get("status") == "done"]
    health = [h for h in scan_all(ddb.Table(MODEL_HEALTH_TABLE)) if _hour_within_days(str(h.get("hour", "")), days)]
    processing = [
        float(h["processing_ms_median"])
        for h in health
        if "processing_ms_median" in h and (version == "all" or version in (h.get("model_versions") or []))
        for _ in range(int(h.get("captures", 0)))
    ]
    old_rule_frames = sum(1 for a in done if _before_current_rule(a))
    plans, pairs = _against_the_shelf(ddb, chosen)  # each frame is held to its own store's plan
    masters = scan_all(ddb.Table(SKU_MASTER_TABLE))
    look = _look_alikes(masters)
    result = summarize(chosen, processing, plans)
    result["missed_flavour_not_visible"] = [
        {**entry, "name": blind_labels.group_name(look, entry["look_alikes"])}
        for entry in result["missed_flavour_not_visible"]
    ]
    return _json_response(
        200,
        {
            **result,
            "check_level": check_level(pairs, plans),
            "display_check": display_agreement(in_version),
            "old_rule_frames": old_rule_frames,
            "model_versions": sorted(latest, key=lambda v: latest[v], reverse=True),
            "range": {"days": days, "model_version": version},
            # model label -> product name, also for labels whose own row no longer shows in the product list
            "sku_names": _choices_of(masters),
        },
        event,
    )


def _handle_model_health(event: dict[str, Any], ddb) -> dict[str, Any]:
    params = event.get("queryStringParameters") or {}
    days = int(params.get("days") or 7)
    items = sorted(
        (h for h in scan_all(ddb.Table(MODEL_HEALTH_TABLE)) if _hour_within_days(str(h.get("hour", "")), days)),
        key=lambda h: (str(h.get("hour", "")), str(h.get("camera_id", ""))),
    )
    return _json_response(200, {"items": items}, event)


def _run_audits(ddb, camera_id: str, version: dict[str, Any]) -> list[dict[str, Any]]:
    """The scoring and comparison frames of one camera from the day a release's parallel run started, read by
    key (ids are AUD-/CMP-<camera>-<YYYYMMDD>-…). The audits table keeps every frame for good and this is asked
    for by every open Model page, so it is never scanned here."""
    newest = (
        ddb.Table(CAPTURES_TABLE)
        .query(KeyConditionExpression=Key("camera_id").eq(camera_id), ScanIndexForward=False, Limit=1)
        .get("Items", [])
    )
    if not newest:
        return []
    store = Key("store_id").eq(newest[0]["store_id"])
    since = str(version.get("parallel_started_at") or version.get("created_at") or "")[:10].replace("-", "")
    table = ddb.Table(AUDITS_TABLE)
    items: list[dict[str, Any]] = []
    for kind in ("AUD", "CMP"):
        low, high = f"{kind}-{camera_id}-{since}", f"{kind}-{camera_id}-~"
        items.extend(query_all(table, KeyConditionExpression=store & Key("audit_id").between(low, high)))
    return items


def _candidate_report(ddb, camera_id: str, version: dict[str, Any]) -> dict[str, Any]:
    """How a candidate stands against the live release, from the frames people have labelled that show both."""
    version_id = version["version_id"]
    audits = [
        _whole_audit(a)
        for a in _run_audits(ddb, camera_id, version)
        if a.get("candidate_version") == version_id and a.get("camera_id") == camera_id
    ]
    counted = compare.tally(audits, version_id)
    criteria = version.get("criteria")
    return {
        "version": version_id,
        "status": version.get("status"),
        "tally": counted,
        "verdict": compare.verdict(counted, criteria),
        "criteria": criteria,
    }


def _handle_model_versions(event: dict[str, Any], ddb) -> dict[str, Any]:
    """Per camera: the live release, the one before it, the candidate and how its parallel run stands, the request
    in hand, and every release there has been (newest first). No box and no frame is in this answer."""
    wanted = (event.get("queryStringParameters") or {}).get("camera_id")
    by_camera: dict[str, dict[str, dict[str, Any]]] = defaultdict(dict)
    for row in scan_all(ddb.Table(MODEL_VERSIONS_TABLE)):
        by_camera[row["camera_id"]][row["version_id"]] = row
    cameras = []
    for camera_id in sorted(by_camera):
        if wanted and camera_id != wanted:
            continue
        rows = by_camera[camera_id]
        state = {k: v for k, v in rows.get(model_versions.STATE_ID, {}).items() if k not in ("camera_id", "version_id")}
        versions = sorted(
            (r for version_id, r in rows.items() if version_id != model_versions.STATE_ID),
            key=lambda r: (str(r.get("created_at", "")), r["version_id"]),
            reverse=True,
        )
        candidate = rows.get(state.get("candidate") or "")
        cameras.append(
            {
                "camera_id": camera_id,
                "state": state,
                "versions": versions,
                "candidate": _candidate_report(ddb, camera_id, candidate) if candidate else None,
            }
        )
    return _json_response(200, {"cameras": cameras}, event)


def _handle_model_version_request(event: dict[str, Any], user: dict[str, Any], ddb) -> dict[str, Any]:
    """A team admin asks for a candidate to be put live or discarded, or for a roll-back. The request is written on
    the camera's state row; the job runner on the counting machine carries it out and writes last_result. Whether
    it may be asked is model_versions.can's call (nothing while the counting machine is off: no photo of the camera
    for a day), and one request is in hand at a time.

    version_id names the version to put live or to discard, and for a roll back the one it goes back to. Rolling back
    swaps the live version and the one before it, so a second one, from a page read before the first, would bring back
    the version just left: it is refused when it would not go to the version it names. A website older than this sends
    none for a roll back, and is answered as before."""
    denied = _require_groups(user, ADMIN_GROUPS, event)
    if denied:
        return denied
    body = _parse_body(event)
    camera_id, action, version_id = body.get("camera_id"), body.get("action"), body.get("version_id")
    if action not in model_versions.ACTIONS:
        return _json_response(400, {"error": "UNKNOWN_ACTION", "message": f"Unknown action: {action}."}, event)
    table = ddb.Table(MODEL_VERSIONS_TABLE)
    key = {"camera_id": str(camera_id or ""), "version_id": model_versions.STATE_ID}
    state = from_dynamodb(table.get_item(Key=key).get("Item")) if camera_id else None
    if not state:
        return _json_response(404, {"error": "NOT_FOUND", "message": "No model versions for this camera."}, event)
    version, verdict_state = None, None
    if action != "rollback":
        found = table.get_item(Key={"camera_id": camera_id, "version_id": str(version_id or "")}) if version_id else {}
        version = from_dynamodb(found.get("Item"))
        if not version:
            return _json_response(404, {"error": "NOT_FOUND", "message": "No such version on this camera."}, event)
        if action == "put_live":
            verdict_state = _candidate_report(ddb, camera_id, version)["verdict"]["state"]
    back_to = version_id if action == "rollback" else None
    changed = {"error": "LIVE_CHANGED", "message": "The live version had changed before this was asked."}
    if back_to and back_to != state.get("previous"):
        return _json_response(409, changed, event)
    display = _display_of(ddb, camera_id)[1]
    now = _now()
    last_photo = (display or {}).get("updated_at")
    reason = model_versions.can(action, state, version, verdict_state, last_photo=last_photo, now=now)
    if reason:
        return _json_response(409, {"error": "NOT_ALLOWED", "message": reason}, event)
    request = {
        "id": f"REQ-{now.strftime('%Y%m%d%H%M%S')}-{uuid.uuid4().hex[:6]}",
        "action": action,
        **({"version_id": version_id} if action != "rollback" else {}),
        "by": user["email"],
        "at": now.isoformat(timespec="seconds"),
    }
    # no request yet, or the runner has answered the one that is there
    free = "(attribute_not_exists(#r) OR attribute_type(#r, :null) OR #l.#rid = #r.#id)"
    names = {"#r": "request", "#l": "last_result", "#rid": "request_id", "#id": "id"}
    values = {":r": request, ":null": "NULL"}
    if back_to:
        free += " AND #p = :p"
        names["#p"], values[":p"] = "previous", back_to
    try:
        table.update_item(
            Key=key,
            UpdateExpression="SET #r = :r",
            ConditionExpression=free,
            ExpressionAttributeNames=names,
            ExpressionAttributeValues=values,
        )
    except ClientError as exc:
        if exc.response.get("Error", {}).get("Code") != "ConditionalCheckFailedException":
            raise
        if back_to and back_to != (table.get_item(Key=key, ConsistentRead=True).get("Item") or {}).get("previous"):
            return _json_response(409, changed, event)
        return _json_response(409, {"error": "NOT_ALLOWED", "message": "Another request is still running."}, event)
    return _json_response(202, {"request": request}, event)
