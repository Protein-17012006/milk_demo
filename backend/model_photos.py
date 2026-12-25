"""Which labelled frames the Model page may open, and what it is told about each (model-page design 5.2).

A frame opens when it is a scoring frame (AUD-) that is labelled and nothing holds it back: a day with a frame still
to be labelled, an answer key (team admins excepted), a candidate still running on the frame, or the share of the
agent's labels kept unseen for a person to check again.

Nothing here touches AWS.
"""

from __future__ import annotations

import hashlib

import label_checks
from audit_scoring import _day_of, _ict, _verdicts_by_box
from model_score import AGENT, labeller_kind, real_units

RECHECK_ONE_IN = 6


def kept_for_recheck(audit: dict) -> bool:
    """Whether the frame is kept unseen, so that a person can label it again without having seen the agent's answers.
    It follows from the frame's id alone: new frames change nothing about old ones, and a person's labels open it."""
    if audit.get("labeled_by") != AGENT:
        return False
    return int(hashlib.sha1(str(audit["audit_id"]).encode()).hexdigest()[:8], 16) % RECHECK_ONE_IN == 0


def waiting_days(rows: list[dict]) -> set[str]:
    """The days (ICT) with a frame of any kind still to be labelled. Check sheets are not frames."""
    return {_day_of(row) for row in rows if row.get("status") == "pending" and not label_checks.is_sheet(row)}


def may_open(audit: dict, waiting: set[str], running: set[str], is_admin: bool) -> bool:
    """`waiting` is waiting_days of the camera's rows; `running` the candidate versions that run now."""
    return (
        str(audit.get("audit_id", "")).startswith("AUD-")
        and audit.get("status") == "done"
        and _day_of(audit) not in waiting
        and (is_admin or not audit.get("answer_key"))
        and audit.get("candidate_version") not in running
        and not kept_for_recheck(audit)
    )


def _centre(box: dict) -> list[int]:
    x, y, w, h = box["box"]
    return [round(x + w / 2), round(y + h / 2)]


def photo_view(audit: dict, located: list[dict] | None, url: str) -> dict:
    """One entry of `photos` in GET /model/photos. `audit` is the frame as it is scored (one release's boxes).
    `located` is this photo's units from model_score.locate, or None when the photo is not in the count of missed
    units: its marks then have no group and no place. Every field is named here, so nothing else of the audit reaches
    the page."""
    marks = [
        {
            "x": round(u["x"]),
            "y": round(u["y"]),
            "result": u["result"],
            "sku": u["sku"],
            "said": u["said"],
            "group": u.get("group"),
            "place": u.get("place"),
        }
        for u in (real_units([audit]) if located is None else located)
    ]
    verdicts = _verdicts_by_box(audit)

    def centres(verdict: str) -> list[list[int]]:
        boxes = audit.get("ai_boxes", [])
        return [_centre(b) for b in boxes if verdicts.get(b["box_id"], {}).get("verdict") == verdict]

    labelled_at = audit.get("labeled_at")
    return {
        "id": audit["audit_id"],
        "day": _day_of(audit),
        "taken_at": audit["capture_timestamp"],
        "url": url,
        "labelled_by": labeller_kind(audit),
        "labelled_on": _ict(labelled_at).date().isoformat() if labelled_at else None,
        "missed_marked": located is not None,
        "marks": marks,
        "not_judged": centres("out_of_scope"),
        "other_goods": centres("not_product"),
    }
