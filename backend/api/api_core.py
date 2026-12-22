"""What every API route shares: settings from the environment, AWS clients, JSON answers, the signed-in user, table reads."""

from __future__ import annotations

import json
import os
from datetime import datetime, timedelta, timezone
from typing import Any

import boto3

ICT = timezone(timedelta(hours=7))


REGION = os.environ.get("AWS_REGION", "ap-southeast-1")


CAPTURES_TABLE = os.environ.get("CAPTURES_TABLE", "")


LATEST_STOCK_TABLE = os.environ.get("LATEST_STOCK_TABLE", "")


REVIEW_QUEUE_TABLE = os.environ.get("REVIEW_QUEUE_TABLE", "")


SKU_MASTER_TABLE = os.environ.get("SKU_MASTER_TABLE", "")


STORE_LIST_TABLE = os.environ.get("STORE_LIST_TABLE", "")


CORRECTIONS_TABLE = os.environ.get("CORRECTIONS_TABLE", "")


USER_PREFS_TABLE = os.environ.get("USER_PREFS_TABLE", "")


ANALYTICS_BUCKET = os.environ.get("ANALYTICS_BUCKET", "")


HUB_BUCKET = os.environ.get("HUB_BUCKET", "")


AUDITS_TABLE = os.environ.get("AUDITS_TABLE", "")


MODEL_HEALTH_TABLE = os.environ.get("MODEL_HEALTH_TABLE", "")


MODEL_VERSIONS_TABLE = os.environ.get("MODEL_VERSIONS_TABLE", "")


SHELF_TABLE = os.environ.get("SHELF_TABLE", "")


SHELF_EVENTS_TABLE = os.environ.get("SHELF_EVENTS_TABLE", "")


ALLOWED_ORIGINS = {
    o.strip()
    for o in os.environ.get(
        "ALLOWED_ORIGINS",
        "https://main.d2k8euxy0yoiv8.amplifyapp.com,http://localhost:3000",
    ).split(",")
    if o.strip()
}


VALID_GROUPS = {"datagent", "field_team", "team_admin"}


WRITE_CORRECTION_GROUPS = {"field_team", "team_admin"}


ADMIN_GROUPS = {"team_admin"}


def _clients():
    s3 = boto3.client("s3", region_name=REGION)
    ddb = boto3.resource("dynamodb", region_name=REGION)
    return s3, ddb


def _cors_headers(event: dict[str, Any]) -> dict[str, str]:
    headers = event.get("headers") or {}
    origin = headers.get("origin") or headers.get("Origin") or ""
    allow_origin = origin if origin in ALLOWED_ORIGINS else next(iter(ALLOWED_ORIGINS), "*")
    return {
        "Access-Control-Allow-Origin": allow_origin,
        "Access-Control-Allow-Headers": "Authorization,Content-Type",
        "Access-Control-Allow-Methods": "GET,POST,PUT,OPTIONS",
        "Access-Control-Max-Age": "7200",  # a preflight is remembered for 2 hours: a re-read costs one Lambda, not two
        "Vary": "Origin",
    }


def _json_response(
    status_code: int,
    payload: Any,
    event: dict[str, Any],
    content_type: str = "application/json; charset=utf-8",
    extra_headers: dict[str, str] | None = None,
) -> dict[str, Any]:
    hdrs = {"Content-Type": content_type, **_cors_headers(event)}
    if extra_headers:
        hdrs.update(extra_headers)
    body = payload if isinstance(payload, str) else json.dumps(payload, ensure_ascii=False)
    return {"statusCode": status_code, "headers": hdrs, "body": body}


def _extract_user(event: dict[str, Any]) -> dict[str, Any]:
    claims = event.get("requestContext", {}).get("authorizer", {}).get("claims", {})
    raw_groups = claims.get("cognito:groups", "")
    if isinstance(raw_groups, list):
        groups = [g for g in raw_groups if g]
    elif isinstance(raw_groups, str) and raw_groups.strip():
        # API Gateway REST Cognito authorizer passes comma-separated string
        cleaned = raw_groups.strip().strip("[]")
        groups = [g.strip().strip('"').strip("'") for g in cleaned.split(",") if g.strip()]
    else:
        groups = []
    return {
        "sub": claims.get("sub", ""),
        "email": claims.get("email", claims.get("cognito:username", "")),
        "groups": groups,
    }


def _require_groups(user: dict[str, Any], allowed: set[str], event: dict[str, Any]) -> dict[str, Any] | None:
    if not user["groups"]:
        return _json_response(
            403,
            {
                "error": "PENDING_ROLE_ASSIGNMENT",
                "message": "Your account has been created and is waiting for team_admin to assign a Cognito group.",
            },
            event,
        )
    if not set(user["groups"]).intersection(allowed):
        return _json_response(
            403,
            {
                "error": "FORBIDDEN",
                "message": f"Required role: one of {sorted(allowed)}",
            },
            event,
        )
    return None


def in_team(user: dict[str, Any]) -> bool:
    """Field staff and admins. Everyone else who is signed in is a viewer."""
    return bool(set(user.get("groups") or []) & WRITE_CORRECTION_GROUPS)


def _presign_frame(s3_client, image_key: str, source_bucket: str = "") -> str | None:
    if not image_key:
        return None
    bucket = source_bucket or HUB_BUCKET or ANALYTICS_BUCKET
    if not bucket:
        return None
    try:
        return s3_client.generate_presigned_url(
            "get_object",
            Params={"Bucket": bucket, "Key": image_key},
            ExpiresIn=900,
        )
    except Exception:
        return None


def _parse_body(event: dict[str, Any]) -> dict[str, Any]:
    raw = event.get("body") or "{}"
    if isinstance(raw, dict):
        return raw
    return json.loads(raw)


def _now() -> datetime:
    """Current time in ICT; tests replace it."""
    return datetime.now(ICT)


def _within_days(ts: str, days: int) -> bool:
    if days <= 0:
        return True
    try:
        return datetime.fromisoformat(ts) >= datetime.now(ICT) - timedelta(days=days)
    except ValueError:
        return False


def _hour_within_days(hour: str, days: int) -> bool:
    if days <= 0:
        return True
    try:
        start = datetime.strptime(hour, "%Y%m%d-%H").replace(tzinfo=ICT)
    except ValueError:
        return False
    return start >= datetime.now(ICT) - timedelta(days=days)
