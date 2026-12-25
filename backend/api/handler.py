"""Serverless REST API Lambda for Project A Shelf Analytics (Platform B, NHAT-P01): the router.

Serves all /v1/* endpoints behind AWS WAF + API Gateway REST API + Cognito Authorizer. Each route's code is in an
api_* module beside this file; the Lambda's zip holds them all at its root (scripts/package_lambdas.py).

Enforces Cognito group RBAC:
  - datagent:   read products/stores/reports/KPI + export CSV
  - field_team: datagent permissions + review queue + submit corrections + presigned uploads
  - team_admin: all permissions + import SKU Master / Store List + admin seed
  - no group:   403 PENDING_ROLE_ASSIGNMENT (for self-registered /register users)
"""

from __future__ import annotations

import json
import urllib.parse
from typing import Any

from api_admin import (
    _handle_get_settings,
    _handle_import_sku_master,
    _handle_import_store_list,
    _handle_presigned_upload,
    _handle_put_settings,
    _handle_seed_initial_data,
)
from api_answers import _handle_post_correction, _handle_review_queue
from api_audits import (
    _handle_model_answer_key,
    _handle_model_audit_get,
    _handle_model_audit_put,
    _handle_model_audit_skip,
    _handle_model_audits,
)
from api_core import (
    ADMIN_GROUPS,
    REGION,
    VALID_GROUPS,
    WRITE_CORRECTION_GROUPS,
    _clients,
    _extract_user,
    _json_response,
    _require_groups,
)
from api_exports import _handle_export_csv
from api_label import _handle_label_frame_get, _handle_label_frame_put, _handle_label_home
from api_model import (
    _handle_model_health,
    _handle_model_labellers,
    _handle_model_my_labels,
    _handle_model_summary,
    _handle_model_version_request,
    _handle_model_versions,
)
from api_model_page import _handle_model_page, _handle_model_photos
from api_products import (
    _handle_get_product_detail,
    _handle_get_products,
    _handle_get_stores,
    _handle_search,
)
from api_reports import (
    _handle_kpi,
    _handle_put_shelf_event_verdict,
    _handle_reports_series,
    _handle_reports_trends,
    _handle_shelf_event_photos,
    _handle_shelf_events,
)
from api_shelf_plan import _handle_get_shelf_plan, _handle_put_shelf_plan
from common import MILK_FLAG_THRESHOLD


def _route_model(method: str, route_path: str, event: dict[str, Any], user: dict[str, Any], s3, ddb):
    if method == "GET" and route_path == "/model/summary":
        return _handle_model_summary(event, ddb)
    if method == "GET" and route_path == "/model/health":
        return _handle_model_health(event, ddb)
    if method == "GET" and route_path == "/model/versions":
        return _handle_model_versions(event, ddb)
    if method == "POST" and route_path == "/model/versions/request":
        return _handle_model_version_request(event, user, ddb)
    if method == "GET" and route_path == "/model/page":
        return _handle_model_page(event, user, s3, ddb)
    if method == "GET" and route_path == "/model/photos":
        return _handle_model_photos(event, user, s3, ddb)
    if method == "GET" and route_path == "/model/labellers":
        return _handle_model_labellers(event, user, ddb)
    if method == "GET" and route_path == "/model/my-labels":
        return _handle_model_my_labels(event, user, ddb)
    parts = route_path.strip("/").split("/")  # model, audits, <id>, skip
    if parts[:2] == ["model", "audits"]:
        if len(parts) == 2 and method == "GET":
            return _handle_model_audits(event, user, ddb)
        if len(parts) == 3 and method == "GET":
            return _handle_model_audit_get(parts[2], event, user, s3, ddb)
        if len(parts) == 3 and method == "PUT":
            return _handle_model_audit_put(parts[2], event, user, ddb)
        if len(parts) == 4 and parts[3] == "answer-key" and method == "PUT":
            return _handle_model_answer_key(parts[2], event, user, ddb)
        if len(parts) == 4 and parts[3] == "skip" and method == "POST":
            return _handle_model_audit_skip(parts[2], event, user, ddb)
    return _json_response(404, {"error": "ROUTE_NOT_FOUND", "method": method, "path": route_path}, event)


def _route_label(method: str, route_path: str, event: dict[str, Any], user: dict[str, Any], s3, ddb):
    parts = route_path.strip("/").split("/")  # label, frames, <id> | label, home
    if parts == ["label", "home"] and method == "GET":
        return _handle_label_home(event, user, ddb)
    if len(parts) == 3 and parts[:2] == ["label", "frames"]:
        if method == "GET":
            return _handle_label_frame_get(parts[2], event, user, s3, ddb)
        if method == "PUT":
            return _handle_label_frame_put(parts[2], event, user, s3, ddb)
    return _json_response(404, {"error": "ROUTE_NOT_FOUND", "method": method, "path": route_path}, event)


def lambda_handler(event: dict[str, Any], _context: Any = None) -> dict[str, Any]:
    method = (event.get("httpMethod") or "GET").upper()
    path = event.get("path") or "/"
    # Strip optional stage prefix (/v1) if present
    if path.startswith("/v1/"):
        route_path = path[3:]
    elif path == "/v1":
        route_path = "/"
    else:
        route_path = path

    if method == "OPTIONS":
        return _json_response(204, "", event)

    # Public health endpoint
    if method == "GET" and route_path == "/health":
        return _json_response(
            200,
            {
                "status": "ok",
                "service": "milk-backend-api",
                "region": REGION,
                "flag_threshold": MILK_FLAG_THRESHOLD,
            },
            event,
        )

    user = _extract_user(event)

    # /me allows checking current Cognito group status (even if pending assignment)
    if method == "GET" and route_path == "/me":
        return _json_response(
            200,
            {
                "sub": user["sub"],
                "email": user["email"],
                "groups": user["groups"],
                "approved": bool(user["groups"]),
            },
            event,
        )

    # All other endpoints require an assigned Cognito group
    denied = _require_groups(user, VALID_GROUPS, event)
    if denied:
        return denied

    s3, ddb = _clients()

    try:
        if route_path.startswith(("/model/", "/label/")):  # the team's pages: the Model page and the label studio
            err = _require_groups(user, WRITE_CORRECTION_GROUPS, event)
            if err:
                return err
            route = _route_label if route_path.startswith("/label/") else _route_model
            return route(method, route_path, event, user, s3, ddb)

        if method == "GET" and route_path == "/products":
            return _handle_get_products(event, user, s3, ddb)

        if method == "GET" and route_path.startswith("/products/"):
            sku_param = route_path[len("/products/") :]
            return _handle_get_product_detail(sku_param, event, user, s3, ddb)

        if method == "GET" and route_path == "/stores":
            return _handle_get_stores(event, ddb)

        if route_path.startswith("/stores/") and route_path.endswith("/shelf-plan"):
            store_id = urllib.parse.unquote(route_path[len("/stores/") : -len("/shelf-plan")])
            if method == "GET":
                return _handle_get_shelf_plan(store_id, event, user, ddb)
            if method == "PUT":
                err = _require_groups(user, ADMIN_GROUPS, event)
                if err:
                    return err
                return _handle_put_shelf_plan(store_id, event, user, ddb)

        if method == "GET" and route_path == "/search":
            return _handle_search(event, user, ddb)

        if method == "GET" and route_path == "/review-queue":
            err = _require_groups(user, WRITE_CORRECTION_GROUPS, event)
            if err:
                return err
            return _handle_review_queue(event, s3, ddb)

        if method == "POST" and route_path == "/corrections":
            err = _require_groups(user, WRITE_CORRECTION_GROUPS, event)
            if err:
                return err
            return _handle_post_correction(event, user, ddb)

        if method == "POST" and route_path == "/uploads":
            err = _require_groups(user, WRITE_CORRECTION_GROUPS, event)
            if err:
                return err
            return _handle_presigned_upload(event, user, s3)

        if method == "POST" and route_path == "/imports/sku-master":
            err = _require_groups(user, ADMIN_GROUPS, event)
            if err:
                return err
            return _handle_import_sku_master(event, ddb)

        if method == "POST" and route_path == "/imports/store-list":
            err = _require_groups(user, ADMIN_GROUPS, event)
            if err:
                return err
            return _handle_import_store_list(event, ddb)

        if method == "POST" and route_path == "/admin/seed":
            err = _require_groups(user, ADMIN_GROUPS, event)
            if err:
                return err
            return _handle_seed_initial_data(event, ddb)

        if method == "GET" and route_path == "/exports/cv-output.csv":
            return _handle_export_csv("cv-output", event, s3, ddb)

        if method == "GET" and route_path == "/exports/capture-log.csv":
            return _handle_export_csv("capture-log", event, s3, ddb)

        if method == "GET" and route_path == "/kpi":
            return _handle_kpi(event, user, ddb)

        if method == "GET" and route_path == "/reports/series":
            return _handle_reports_series(event, ddb)

        if method == "GET" and route_path == "/reports/trends":
            return _handle_reports_trends(event, ddb)

        if method == "GET" and route_path == "/shelf-events":
            return _handle_shelf_events(event, user, ddb)

        if method == "GET" and route_path == "/shelf-events/photos":
            return _handle_shelf_event_photos(event, s3, ddb)

        if method == "PUT" and route_path == "/shelf-events/verdict":
            err = _require_groups(user, WRITE_CORRECTION_GROUPS, event)
            if err:
                return err
            return _handle_put_shelf_event_verdict(event, user, ddb)

        if method == "GET" and route_path == "/settings":
            return _handle_get_settings(event, user, ddb)

        if method == "PUT" and route_path == "/settings":
            return _handle_put_settings(event, user, ddb)

        return _json_response(404, {"error": "ROUTE_NOT_FOUND", "method": method, "path": route_path}, event)

    except json.JSONDecodeError:
        return _json_response(400, {"error": "INVALID_JSON"}, event)
    except Exception as exc:  # noqa: BLE001
        return _json_response(500, {"error": "INTERNAL_ERROR", "detail": str(exc)}, event)
