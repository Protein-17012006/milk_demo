"""CSV exports in Datagent's format: CV Output and Capture Log."""

from __future__ import annotations

import json
import uuid
from datetime import datetime, timedelta
from typing import Any

from api_core import ANALYTICS_BUCKET, CAPTURES_TABLE, _json_response
from boto3.dynamodb.conditions import Attr
from common import CAPTURE_LOG_COLUMNS, CV_OUTPUT_COLUMNS, csv_rows, scan_all, to_csv

EXPORT_MAX_DAYS = 7  # the ingest keeps a capture for 7 days (CAPTURE_TTL_DAYS), so a longer range has nothing more


EXPORT_LINK_SECONDS = 600


# kind -> (the capture attribute that holds its lines, the CSV columns)
EXPORT_SOURCES = {"cv-output": ("rows_json", CV_OUTPUT_COLUMNS), "capture-log": ("log_json", CAPTURE_LOG_COLUMNS)}


def _export_day(value: str) -> datetime | None:
    """A real day written exactly as YYYY-MM-DD, or None."""
    try:
        day = datetime.strptime(value, "%Y-%m-%d")
    except ValueError:
        return None
    return day if day.strftime("%Y-%m-%d") == value else None


def _handle_export_csv(kind: str, event: dict[str, Any], s3, ddb) -> dict[str, Any]:
    """The CV Output or the capture log as CSV, for the ICT days `from`..`to` (both included; `date` is one day).

    With `link=1` the file goes to S3 and the answer is a download link: an API answer over 6 MB is refused by
    Lambda, and a week of CV Output is larger than that. Without dates every capture is read, as before.
    """
    params = event.get("queryStringParameters") or {}
    camera = params.get("camera") or ""
    first = params.get("from") or params.get("to") or params.get("date") or ""
    last = params.get("to") or params.get("from") or params.get("date") or ""
    field, columns = EXPORT_SOURCES[kind]

    # only the attributes the file needs: whole items (boxes, detections) are several times larger and slower to read
    scan: dict[str, Any] = {"ProjectionExpression": f"camera_id, capture_timestamp, {field}"}
    if first:
        first_day, last_day = _export_day(first), _export_day(last)
        if first_day is None or last_day is None:
            return _json_response(400, {"error": "INVALID_DATE", "message": "Days are written YYYY-MM-DD."}, event)
        if first_day > last_day:
            return _json_response(400, {"error": "INVALID_RANGE", "message": "from is after to."}, event)
        if (last_day - first_day).days + 1 > EXPORT_MAX_DAYS:
            return _json_response(
                400,
                {
                    "error": "RANGE_TOO_LONG",
                    "max_days": EXPORT_MAX_DAYS,
                    "message": f"At most {EXPORT_MAX_DAYS} days per file.",
                },
                event,
            )
        # capture_timestamp is ISO in UTC+7, so the days compare as text
        day_after = (last_day + timedelta(days=1)).strftime("%Y-%m-%d")
        scan["FilterExpression"] = Attr("capture_timestamp").gte(first) & Attr("capture_timestamp").lt(day_after)

    captures = scan_all(ddb.Table(CAPTURES_TABLE), **scan)
    if camera:
        captures = [c for c in captures if c.get("camera_id") == camera]
    captures.sort(key=lambda c: str(c.get("capture_timestamp", "")))

    # one capture at a time: a list of every row of a week would not fit in the Lambda's memory
    parts = [to_csv([], columns, bom=True)]
    rows = 0
    for capture in captures:
        if not capture.get(field):
            continue
        loaded = json.loads(capture[field])
        records = loaded if isinstance(loaded, list) else [loaded]
        rows += len(records)
        parts.append(csv_rows(records, columns))
    csv_text = "".join(parts)

    span = "all" if not first else first if first == last else f"{first}_{last}"
    filename = f"{kind}_{span}.csv"
    if (params.get("link") or "") != "1":
        return _json_response(
            200,
            csv_text,
            event,
            content_type="text/csv; charset=utf-8",
            extra_headers={"Content-Disposition": f'attachment; filename="{filename}"'},
        )

    body = csv_text.encode("utf-8")
    key = f"exports/{kind}/{uuid.uuid4().hex}/{filename}"
    s3.put_object(Bucket=ANALYTICS_BUCKET, Key=key, Body=body, ContentType="text/csv; charset=utf-8")
    url = s3.generate_presigned_url(
        "get_object",
        Params={
            "Bucket": ANALYTICS_BUCKET,
            "Key": key,
            "ResponseContentDisposition": f'attachment; filename="{filename}"',
            "ResponseContentType": "text/csv; charset=utf-8",
        },
        ExpiresIn=EXPORT_LINK_SECONDS,
    )
    return _json_response(
        200,
        {
            "url": url,
            "filename": filename,
            "rows": rows,
            "bytes": len(body),
            "from": first or None,
            "to": last or None,
            "expires_in": EXPORT_LINK_SECONDS,
        },
        event,
    )
