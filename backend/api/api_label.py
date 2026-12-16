"""The label studio (spec docs/superpowers/specs/2026-12-02-label-studio-design.md): one frame, the day strip, the home page."""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timedelta
from typing import Any

import blind_labels
import keep
import keep_store
import label_checks
import label_home
import model_versions
from api_audits import (
    LABEL_RULE,
    _audit_view,
    _choices_of,
    _clean_missed,
    _day_following,
    _day_of,
    _find_my_audit,
    _in_my_queue,
    _keep_plan,
    _keep_switches,
    _labeller_view,
    _labels_errors,
    _look_alikes,
    _store_labels,
    _walk_day,
    _walk_waiting_days,
)
from api_core import AUDITS_TABLE, ICT, MODEL_VERSIONS_TABLE, SKU_MASTER_TABLE, _json_response, _parse_body
from api_reads import _purpose, _whole_audit
from boto3.dynamodb.conditions import Key
from common import from_dynamodb, query_all, scan_all

# --- Label studio, one frame (spec docs/superpowers/specs/2026-12-02-label-studio-design.md; keeping off) ----------
# The studio asks "what is this unit?" for each box (backend/keep.py) and stores the answers in the shape the audit
# route stores verdicts in, so every reader of the labels keeps working.


def _machine_answers_stay(audit: dict[str, Any]) -> bool:
    """A review or comparison frame nobody has labelled yet: an answer the machine stored there, where the browser may
    see it, is kept and not asked. A labelled frame and a check sheet are asked in full."""
    labelled = audit.get("status") == "done" or label_checks.is_sheet(audit)
    return _purpose(audit) in ("review", "compare") and not labelled


def _studio_boxes(audit: dict[str, Any], view: dict[str, Any]) -> tuple[list[dict], list[dict]]:
    """(studio.boxes, studio.prefill) of a frame. Answers are read from what _audit_view serves (`view`): a served
    verdict on its served box, so an answer the browser may not see (the machine's flavour of a look-alike) is never
    kept or prefilled. On a review or comparison frame nobody has labelled, a box with such an answer is kept by the
    machine and every other box is asked, "unsure" on a "?" box; on any other frame every box is asked and the answers
    are prefilled."""
    served = {b["box_id"]: b for b in view["ai_boxes"]}
    shown: dict[Any, str] = {}
    for verdict in view["verdicts"]:
        box = served.get(verdict.get("box_id"))
        answer = keep.answer_of(box, verdict) if box else None
        if answer is not None:
            shown[box["box_id"]] = answer
    stored = json.loads(audit.get("ai_boxes_json") or "[]")
    if not _machine_answers_stay(audit):
        prefill = [{"box_id": b["box_id"], "answer": shown[b["box_id"]]} for b in stored if b["box_id"] in shown]
        return [{"box_id": b["box_id"], "state": "ask", "reason": "ask"} for b in stored], prefill
    boxes = [
        {"box_id": b["box_id"], "state": "kept", "answer": shown[b["box_id"]], "from_time": None, "by": "machine"}
        if b["box_id"] in shown
        else {"box_id": b["box_id"], "state": "ask", "reason": "unsure" if b.get("needs_flavour") else "ask"}
        for b in stored
    ]
    return boxes, []


def _studio_day(audits: list[dict[str, Any]], audit: dict[str, Any], user: dict[str, Any]) -> list[dict]:
    """The frames of this frame's camera and day (capture_timestamp[:10]) in capture order, for the studio's day
    strip. A check sheet is never listed as itself, so nothing tells a frame is a check or puts its key's answers
    beside it: the user's own sheet of one of these frames (its `check_of`) takes that frame's place whatever the
    sheet's status, with the sheet's audit id and the sheet's own status (pending, done or skipped; a sheet is never
    `kept`), so the slot shows what the user did there and opens their own answers (Ruling R35). Of two sheets of one
    key the newest stands in (sampled_at, then audit id). Anyone else's sheet leaves the key as it is."""
    day = str(audit.get("capture_timestamp") or "")[:10]
    mine: dict[Any, dict[str, Any]] = {}
    for a in sorted(
        (a for a in audits if label_checks.is_sheet(a) and a.get("assigned_to") == user["email"]),
        key=lambda a: (str(a.get("sampled_at") or ""), str(a["audit_id"])),
    ):
        mine[a.get("check_of")] = a  # the newest last: it stands in
    frames = sorted(
        (
            a
            for a in audits
            if not label_checks.is_sheet(a)
            and a.get("camera_id") == audit.get("camera_id")
            and str(a.get("capture_timestamp") or "")[:10] == day
        ),
        key=lambda a: (str(a.get("capture_timestamp") or ""), str(a["audit_id"])),
    )
    out = []
    for a in frames:
        sheet = mine.get(a["audit_id"])
        out.append(
            {
                "audit_id": sheet["audit_id"] if sheet else a["audit_id"],
                "time": str(a.get("capture_timestamp") or "")[11:16],
                "purpose": _purpose(a),
                "status": sheet.get("status") if sheet else ("kept" if a.get("keep_closed") else a.get("status")),
            }
        )
    return out


def _studio_products(masters: list[dict[str, Any]]) -> list[dict]:
    """What a box can be answered as: each product of the catalogue (_choices_of: label -> product name) with the photo
    of the SKU Master row of that name (the table's key), null when the row has none or there is no row."""
    rows = {m.get("sku_id"): m for m in masters}
    return sorted(
        (
            {"label": label, "name": name, "image_url": (rows.get(name) or {}).get("image_url")}
            for label, name in _choices_of(masters).items()
        ),
        key=lambda p: (p["name"], p["label"]),
    )


_STRIP_FRAME = ("purpose", "status", "keep_closed")  # what the day strip reads of a frame (and its camera and day)


_STRIP_SHEET = ("audit_id", "check_of", "assigned_to", "sampled_at", "status")  # and of a check sheet


def _strip_rows(ddb, audit: dict[str, Any], rows: list[dict] | None = None) -> list[dict[str, Any]]:
    """What the day strip (_studio_day) is built from: the rows of the frame's camera-day, read by the prefixes keeping
    reads a day by (keep_store.day_rows; `rows` when keeping read them already), and the store's check sheets (read by
    their own prefix), each with only what the strip reads."""
    table = ddb.Table(AUDITS_TABLE)
    store_id, camera_id, day = _day_of(audit)
    if rows is None:
        rows = keep_store.day_rows(table, store_id, camera_id, day, attributes=_STRIP_FRAME)
    sheets = query_all(
        table,
        KeyConditionExpression=Key("store_id").eq(store_id) & Key("audit_id").begins_with(label_checks.SHEET_PREFIX),
        ProjectionExpression=", ".join(f"#s{i}" for i in range(len(_STRIP_SHEET))),
        ExpressionAttributeNames={f"#s{i}": name for i, name in enumerate(_STRIP_SHEET)},
        ConsistentRead=True,
    )
    return from_dynamodb(rows) + sheets


def _answers_version(audit: dict[str, Any]) -> str:
    """A short hash of the frame's stored answer texts (verdicts_json, missed_json): it changes whenever they do, and
    tells nothing of them (Ruling R38)."""
    texts = json.dumps([audit.get("verdicts_json"), audit.get("missed_json")])
    return hashlib.sha256(texts.encode("utf-8")).hexdigest()[:16]


def _studio_view(audit: dict[str, Any], masters: list[dict[str, Any]], user: dict[str, Any], s3, ddb) -> dict:
    """GET /label/frames/{id}: the frame as the audit route serves it, the products, and the studio's part. With
    keeping on, a frame keeping has a plan for (_keep_plan) shows that plan's boxes, lost spots, kept marks and check
    (keep_store.studio_part); any other frame is served as with keeping off. A frame that is not waiting (done or
    skipped) carries `version` (_answers_version), which a save of it sends back."""
    view = _labeller_view(audit, masters, s3)
    boxes, prefill = _studio_boxes(audit, view)
    keeping, lost_on = _keep_switches()
    plan, frames, rows = _keep_plan(ddb, audit, masters, lost_on) if keeping else (None, [], None)
    view["products"] = _studio_products(masters)
    view["studio"] = {
        "keeping": keeping,
        "boxes": boxes,
        "lost": [],
        "marks": [],
        "check": None,
        "day": _studio_day(_strip_rows(ddb, audit, rows), audit, user),
        "prefill": prefill,
    }
    if keep_store.resolved(audit):
        view["studio"]["version"] = _answers_version(audit)
    if plan is not None:  # a planned frame is pending and untouched: nothing to prefill
        view["studio"].update(keep_store.studio_part(plan, frames), prefill=[])
    return view


def _studio_verdicts(
    audit: dict[str, Any],
    boxes: list[dict],
    answers: list[dict],
    catalog: set[str],
    look: blind_labels.LookAlikes,
    standing: dict[Any, dict] | None = None,
) -> tuple[list[dict], list[str]]:
    """(the verdicts a studio save stores, in box order; what is wrong with the answers). Each answer becomes the
    verdict a browser showing its box would send (keep.browser_verdict: a box shown without its name is a "?" box or
    a hidden look-alike, as serve_boxes decides) and is stored as the audit route stores it (normalise_answers). A box
    the studio kept (`boxes`) and the body leaves alone keeps its stored verdict, or with `standing` (box id -> verdict:
    the answers keeping fills in) the verdict given there. Refused: a box asked and not answered, a product not in the
    catalogue, "not goods" on any box but one drawn without a name."""
    stored = json.loads(audit.get("ai_boxes_json") or "[]")
    by_id = {b["box_id"]: b for b in stored}
    kept = {b["box_id"] for b in boxes if b["state"] == "kept"}
    errors: list[str] = []
    seen: set = set()
    sent: list[dict] = []
    for item in answers:
        box_id, answer = item.get("box_id"), item.get("answer")
        box = by_id.get(box_id) if isinstance(box_id, int) else None
        if box is None:
            errors.append(f"box {box_id} is not in this frame")
            continue
        if box_id in seen:
            errors.append(f"box {box_id} has more than one answer")
            continue
        seen.add(box_id)
        if not isinstance(answer, str) or not answer:
            errors.append(f"box {box_id} has no answer")
        elif keep.is_product(answer) and answer not in catalog:
            errors.append(f"box {box_id}: unknown product {answer!r}")
        elif answer == keep.NOT_GOODS and (box.get("sku_id") is not None or box.get("needs_flavour")):
            errors.append(f"box {box_id} cannot be not goods: only a box drawn without a name can")
        else:
            nameless = bool(box.get("needs_flavour")) or look.hidden(box.get("sku_id"))
            sent.append(keep.browser_verdict(box, answer, nameless))
    errors += [f"box {b['box_id']} has no answer" for b in stored if b["box_id"] not in seen | kept]
    answered = {v["box_id"]: v for v in blind_labels.normalise_answers(stored, sent, look)}
    if standing is None:  # the verdict stored on the row (the machine's, on a review or comparison frame)
        standing = {v.get("box_id"): v for v in json.loads(audit.get("verdicts_json") or "[]")}
    stays = answered.keys() | kept
    verdicts = [answered.get(b["box_id"]) or standing[b["box_id"]] for b in stored if b["box_id"] in stays]
    return verdicts, errors


def _handle_label_frame_get(audit_id: str, event: dict[str, Any], user: dict[str, Any], s3, ddb) -> dict[str, Any]:
    audit = _find_my_audit(ddb, audit_id, user)
    if not audit:
        return _json_response(404, {"error": "NOT_FOUND", "audit_id": audit_id}, event)
    return _json_response(200, _studio_view(audit, scan_all(ddb.Table(SKU_MASTER_TABLE)), user, s3, ddb), event)


def _planned_save(
    audit: dict[str, Any], body: dict[str, Any], plan: keep.FramePlan, masters: list[dict[str, Any]], look
) -> tuple[int, dict[str, Any]]:
    """A person's save of a frame keeping has a plan for (the plan read from the table now): (200, {"verdicts",
    "missed", "extra"} to store) or the refusal. 409 PLAN_CHANGED, nothing stored, when the body does not cover the
    plan: it was made for another one. 400 INVALID_ANSWERS for a wrong answer, lost result, check or mark. An answer
    the person gave (to an asked box, or again to a kept one) is stored as today, without `kept_from`; every kept box
    the body leaves alone gets its kept answer as the system's close stores it (keep_store.kept_verdict)."""
    answers, missed, lost, check = body["answers"], body["missed"], body["lost"], body.get("check")
    if not all(isinstance(item, dict) and isinstance(item.get("lost_id"), str) for item in lost):
        return 400, {"error": "INVALID_ANSWERS", "message": "each lost result must be an object with its lost_id"}
    gaps = keep_store.plan_changed(plan, answers, lost)
    if gaps:
        message = "the frame's questions changed since it was opened: " + "; ".join(gaps)
        return 409, {"error": "PLAN_CHANGED", "message": message}
    stored = json.loads(audit.get("ai_boxes_json") or "[]")
    catalog = set(_choices_of(masters))
    states = [{"box_id": b.box_id, "state": b.state} for b in plan.boxes]
    kept = keep_store.kept_verdicts(stored, plan, look)
    verdicts, errors = _studio_verdicts(audit, states, answers, catalog, look, kept)
    errors += keep_store.body_errors(lost, check, catalog)
    if errors:  # the missed points still say what is wrong with them
        errors += _labels_errors([], [], missed, masters, look)
    else:
        errors = _labels_errors(stored, verdicts, missed, masters, look)
    if errors:
        return 400, {"error": "INVALID_ANSWERS", "message": "; ".join(errors)}
    given = {item["box_id"]: item["answer"] for item in answers}
    marks = keep_store.saved_marks(plan, _clean_missed(missed, look), lost)
    return 200, {"verdicts": verdicts, "missed": marks, "extra": keep_store.save_fields(plan, given, lost, check)}


def _resaved(
    audit: dict[str, Any], answers: list[dict], verdicts: list[dict], marks: list[dict]
) -> tuple[list[dict], list[dict], list[tuple[str, str]], list]:
    """A person's save of a frame already done (a person's, or one the system closed), its answers checked: (the
    verdicts and marks to store, the corrected sources, the moved marks). What the person left alone of what was kept
    stays kept, `kept_from` included (keep_store.resaved_verdicts, resaved_marks); the rest is theirs. The corrected
    sources are (source, new answer) of each answer given on this frame that they changed (keep_store.corrected_sources),
    the moved marks (x, y, the product there now or None) each mark they had placed on it that they removed or named
    another product (keep_store.corrected_marks): what was kept from them follows. A check sheet gives nothing, so it
    has neither."""
    boxes = json.loads(audit.get("ai_boxes_json") or "[]")
    stored = json.loads(audit.get("verdicts_json") or "[]")
    stored_marks = json.loads(audit.get("missed_json") or "[]")
    given = {item["box_id"]: item["answer"] for item in answers}
    sheet = label_checks.is_sheet(audit)
    corrected = [] if sheet else keep_store.corrected_sources(audit["audit_id"], boxes, stored, given)
    moved = [] if sheet else keep_store.corrected_marks(stored_marks, marks)
    return (
        keep_store.resaved_verdicts(boxes, stored, given, verdicts),
        keep_store.resaved_marks(stored_marks, marks),
        corrected,
        moved,
    )


def _row_now(ddb, audit: dict[str, Any]) -> dict[str, Any] | None:
    """The frame's row read again by its key, strongly consistent (None when it is gone): found by a scan, which may
    return a row as it was before a save made just now, it is this read that a save decides on (M3)."""
    key = {"store_id": audit["store_id"], "audit_id": audit["audit_id"]}
    item = ddb.Table(AUDITS_TABLE).get_item(Key=key, ConsistentRead=True).get("Item")
    return from_dynamodb(item) if item else None


def _handle_label_frame_put(audit_id: str, event: dict[str, Any], user: dict[str, Any], s3, ddb) -> dict[str, Any]:
    """Saves a person's answers ({"answers": [{"box_id", "answer"}], "lost", "missed", "check", "version"}) in the shape
    the audit route saves verdicts in, the missed cans checked; answers {"saved": the GET view, "closed", "next"}. The
    frame's row is read again by its key, strongly consistent, and that row decides everything (_row_now). A frame
    that is not waiting (done or skipped) is saved only while its stored answers are those of the `version` the body
    sends back (the one its GET served): otherwise 409 FRAME_CHANGED, nothing stored (someone changed them, or a
    corrected source moved a kept answer, while it was open). A body without `version` is saved as before: the old
    website never calls this route, and a frame that was waiting when opened had none. With keeping on, a frame keeping
    has a plan for is saved under that plan (_planned_save). A frame already done (a person's, or one the system
    closed) is answered in full, as the studio asks it (with keeping on, a body that does not answer every box, or that
    gives a lost result, was made for an older state of the frame: 409 PLAN_CHANGED, nothing stored), keeps as kept
    what the person left alone of what was kept (_resaved), and becomes theirs; what was kept from each answer and mark
    of the frame the person changed then follows it (keep_store.follow), with keeping on or off. With keeping on, after
    the save of an hourly frame its day is walked: `closed` are the frames the system closed, `next` the first hourly
    frame after this one still waiting (null when none). The kept answers follow before the walk, so it closes nothing
    with an answer just changed. With keeping off nothing is planned, closed or walked, and the day is read only to
    follow a changed answer or mark."""
    found = _find_my_audit(ddb, audit_id, user)
    audit = _row_now(ddb, found) if found else None
    if not audit:
        return _json_response(404, {"error": "NOT_FOUND", "audit_id": audit_id}, event)
    body = _parse_body(event)
    answers, missed, lost = body.get("answers"), body.get("missed"), body.get("lost", [])
    if not all(isinstance(part, list) for part in (answers, missed, lost)) or not all(
        isinstance(item, dict) for item in answers + missed
    ):
        message = "answers, lost and missed must be lists; each answer and each missed point an object"
        return _json_response(400, {"error": "INVALID_ANSWERS", "message": message}, event)
    version = body.get("version")
    if keep_store.resolved(audit) and version is not None and version != _answers_version(audit):
        message = "the frame's answers changed since it was opened"
        return _json_response(409, {"error": "FRAME_CHANGED", "message": message}, event)
    masters = scan_all(ddb.Table(SKU_MASTER_TABLE))
    look = _look_alikes(masters)
    keeping, lost_on = _keep_switches()
    plan = _keep_plan(ddb, audit, masters, lost_on)[0] if keeping else None
    corrected: list[tuple[str, str]] = []
    moved: list = []
    if plan is not None:
        status, out = _planned_save(audit, {**body, "lost": lost}, plan, masters, look)
        if status != 200:
            return _json_response(status, out, event)
        saved = _store_labels(ddb, audit, user, out["verdicts"], out["missed"], out["extra"])
    else:
        stored = json.loads(audit.get("ai_boxes_json") or "[]")
        done = audit.get("status") == "done"
        gaps = keep_store.resave_gaps(stored, answers, lost) if keeping and done else []
        if gaps:
            message = "the frame's questions changed since it was opened: " + "; ".join(gaps)
            return _json_response(409, {"error": "PLAN_CHANGED", "message": message}, event)
        boxes, _ = _studio_boxes(audit, _audit_view(audit, look))
        verdicts, errors = _studio_verdicts(audit, boxes, answers, set(_choices_of(masters)), look)
        if lost:
            errors.append("no lost spot is asked on this frame")
        if errors:  # the missed points still say what is wrong with them
            errors += _labels_errors([], [], missed, masters, look)
        else:
            errors = _labels_errors(stored, verdicts, missed, masters, look)
        if errors:
            return _json_response(400, {"error": "INVALID_ANSWERS", "message": "; ".join(errors)}, event)
        marks = _clean_missed(missed, look)
        if done:
            verdicts, marks, corrected, moved = _resaved(audit, answers, verdicts, marks)
        saved = _store_labels(ddb, audit, user, verdicts, marks)
    closed, following = [], None  # keeping off, or a frame that is not hourly: nothing is walked
    if corrected or moved:  # saved, not yet followed: should the request die here, this says what to re-derive
        places = {"marks": [[x, y] for x, y, _ in moved]} if moved else {}
        print(json.dumps({"keep_corrected": audit_id, "sources": [source for source, _ in corrected], **places}))
    if keeping and keep_store.is_hourly(saved):
        closed, frames = _walk_day(ddb, *_day_of(saved), masters, lost_on, audit_id, corrected, moved)
        following = keep_store.next_waiting(frames, audit_id)
    elif corrected or moved:  # keeping off, or a review or comparison frame: what was kept from it follows; no walk
        _day_following(ddb, *_day_of(saved), masters, audit_id, corrected, moved)
    out = {"saved": _studio_view(saved, masters, user, s3, ddb), "closed": closed, "next": following}
    return _json_response(200, out, event)


LABEL_HOME_DAYS = label_home.DAYS


def _handle_label_home(event: dict[str, Any], user: dict[str, Any], ddb) -> dict[str, Any]:
    """GET /label/home: the opening page's worklist of one camera (`camera_id`, else the first one with an audit) and
    what the user's answers did in the last days. A review or comparison frame asks the boxes its studio view asks;
    with keeping off every other pending frame asks all its boxes. With keeping on, the frames the system can close
    (every camera's) are closed first and the audits read again, and the ESTIMATE_DAYS newest job days of the camera
    get the exact estimate (keep_store.estimate_day); an older day costs every box and says "about" (Ruling R37). The
    SKU Master and the switches are read once; of the camera's rows only those the page reads are parsed: the waiting
    ones and those labelled in its last LABEL_HOME_DAYS days."""
    keeping, lost_on = _keep_switches()
    read: dict[str, Any] = {}

    def masters() -> list[dict[str, Any]]:  # the SKU Master, read at most once in this request
        if "masters" not in read:
            read["masters"] = scan_all(ddb.Table(SKU_MASTER_TABLE))
        return read["masters"]

    def look() -> blind_labels.LookAlikes:
        if "look" not in read:
            read["look"] = _look_alikes(masters())
        return read["look"]

    audits = [a for a in scan_all(ddb.Table(AUDITS_TABLE)) if _in_my_queue(a, user)]
    closed, walked = _walk_waiting_days(ddb, audits, masters, (keeping, lost_on))
    if closed:
        audits = [a for a in scan_all(ddb.Table(AUDITS_TABLE)) if _in_my_queue(a, user)]
    cameras = sorted({a["camera_id"] for a in audits if a.get("camera_id")})
    camera_id = (event.get("queryStringParameters") or {}).get("camera_id") or (cameras[0] if cameras else None)
    mine = [a for a in audits if a.get("camera_id") == camera_id] if camera_id else []
    state = {}
    if camera_id:
        key = {"camera_id": camera_id, "version_id": model_versions.STATE_ID}
        state = from_dynamodb(ddb.Table(MODEL_VERSIONS_TABLE).get_item(Key=key).get("Item")) or {}
    training = state.get("training") or {}
    raw = {a["audit_id"]: a for a in mine}

    def asks_of(frame: dict[str, Any]) -> int:
        item = raw[frame["audit_id"]]
        boxes, _ = _studio_boxes(item, _audit_view(item, look()))
        return sum(1 for b in boxes if b["state"] == "ask")

    def every_box(job_frames: list[dict[str, Any]], about: bool = False) -> dict[str, Any]:  # each box an ask
        boxes = sum(len(f["ai_boxes"]) for f in job_frames)
        return {"boxes": boxes, "kept": 0, "closed": 0, "asks": boxes, "about": about}

    def older(job_frames: list[dict[str, Any]]) -> dict[str, Any]:  # a day older than the newest few: not replanned
        return every_box(job_frames, about=True)

    def added(one: dict[str, Any], other: dict[str, Any]) -> dict[str, Any]:
        return {k: (one[k] or other[k]) if k == "about" else one[k] + other[k] for k in one}

    def estimate(job_frames: list[dict[str, Any]]) -> dict[str, Any]:
        """With keeping on, what a job will cost: its camera-day walked as the real walk will (keep_store.estimate_day),
        plus every box of its check sheets (they neither give nor receive kept answers) and of a frame its day did not
        read. A job whose day was not walked, and keeping off: every box."""
        total = every_box([f for f in job_frames if not keep_store.is_hourly(f)])
        by_day: dict[tuple[str, str, str], list[dict[str, Any]]] = {}
        for f in job_frames:
            if keep_store.is_hourly(f):
                by_day.setdefault(_day_of(raw[f["audit_id"]]), []).append(f)
        for key, group in by_day.items():
            day_frames = walked.get(key)
            seen = {f["audit_id"] for f in day_frames or []}
            total = added(total, every_box([f for f in group if f["audit_id"] not in seen]))
            if day_frames is not None:
                catalog = set(_choices_of(masters()))
                total = added(total, keep_store.estimate_day(day_frames, catalog, look(), LABEL_RULE, lost_on=lost_on))
        return total

    since = (datetime.now(ICT) - timedelta(days=LABEL_HOME_DAYS)).isoformat(timespec="seconds")
    frames = []
    for a in mine:
        if a.get("status") != "pending" and str(a.get("labeled_at") or "") < since:
            continue  # neither waiting nor labelled in the page's days: nothing on the page reads it (M9)
        whole = _whole_audit(a)
        whole["checks_json"] = a.get("checks_json")
        frames.append(whole)
    body = {
        "camera_id": camera_id,
        "cameras": cameras,
        "keeping": keeping,
        "jobs": label_home.jobs(frames, training, estimate, asks_of, user["email"], older=older if keeping else None),
        "did": label_home.did(frames, user["email"], training, since),
    }
    return _json_response(200, body, event)
