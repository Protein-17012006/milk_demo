"""Four labelled days of one camera, made anonymous (model_page_sample.json), as the Model page's tests read them: rows of the
audits table, and the same photos as the scoring code gets them."""

from __future__ import annotations

import json
from pathlib import Path

SAMPLE = json.loads(Path(__file__).with_name("model_page_sample.json").read_text(encoding="utf-8"))
STORE, CAMERA, VERSION = "STORE-T", "CAM-T", "live-1"
AGENT = "claude-agent@milk-ops"
DAYS = ("2026-03-02", "2026-03-06", "2026-03-07", "2026-03-08")
PLAN = {"p1", "p2", "p3", "p4", "p6"}  # p5 stands on the shelf without being on its plan


def lines() -> list[dict]:
    """The tray's edge and the back line of each of the four days."""
    return json.loads(json.dumps(SAMPLE["lines"]))


def photos() -> list[dict]:
    """The labelled photos in time order, in the shape api_reads._scored_view gives."""
    out = []
    for p in SAMPLE["photos"]:
        boxes = [{"box_id": i, "sku_id": b[4], "conf": b[5], "box": b[:4]} for i, b in enumerate(p["boxes"], start=1)]
        verdicts = [
            {"box_id": i, "verdict": b[6], **({"true_sku_id": b[7]} if b[6] == "wrong_sku" else {})}
            for i, b in enumerate(p["boxes"], start=1)
        ]
        missed = [
            {"sku_id": sku, "x": x, "y": y, **({} if sku else {"look_alikes": ["p1", "p2"]})}
            for x, y, sku in p["missed"]
        ]
        day = p["at"][:10]
        out.append(
            {
                "store_id": STORE,
                "audit_id": p["id"],
                "purpose": "scoring",
                "camera_id": CAMERA,
                "capture_id": f"CAP-T-{day.replace('-', '')}-{p['at'][11:19].replace(':', '')}",
                "capture_timestamp": p["at"],
                "image_key": f"audits/frames/{CAMERA}/{day}/{p['id']}.jpg",
                "model_version": VERSION,
                "status": "done",
                "label_rule": "B",
                "misses_checked": True,
                "labeled_by": AGENT if p["by"] == "agent" else f"{p['by']}@example.com",
                "labeled_at": "2026-03-20T04:41:00+07:00",
                "ai_boxes": boxes,
                "verdicts": verdicts,
                "missed": missed,
            }
        )
    return out


def rows() -> list[dict]:
    """The same photos as rows of the audits table."""
    out = []
    for photo in photos():
        row = {k: v for k, v in photo.items() if k not in ("ai_boxes", "verdicts", "missed")}
        for name in ("ai_boxes", "verdicts", "missed"):
            row[f"{name}_json"] = json.dumps(photo[name], separators=(",", ":"))
        out.append(row)
    return out
