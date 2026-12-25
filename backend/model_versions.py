"""Model versions on the website (operations-loop design 5.2): the names the job runner on the counting machine and
the website share, and which requests the Model page may make.

The model-versions table has, per camera, one row per release (version_id = the release's id, with kind, parent,
status, criteria, when its parallel run started, who decided) and one state row (version_id "#state": the live
release, the one before it, the candidate, the request the website made and what the runner answered).

A release goes live through one door only: it runs in parallel with the live one, people's answers on sampled frames
give a verdict, and a team admin asks for it. The runner does the switch; this module only says what may be asked.
"""

from __future__ import annotations

from datetime import datetime, timedelta

STATE_ID = "#state"
STATUSES = ("candidate", "parallel", "live", "replaced", "discarded", "stopped")
ACTIONS = ("put_live", "discard", "rollback")
# Verdicts of a parallel run that let a team admin put the candidate live
MAY_GO_LIVE = ("better", "no_difference")
MACHINE_OFF = "Off while the counting machine is off."
MACHINE_OFF_AFTER = timedelta(hours=24)  # the last photo older than this: the counting machine is off


def request_running(state: dict) -> bool:
    """A request the website wrote that the runner has not answered yet."""
    request = state.get("request")
    return bool(request) and (state.get("last_result") or {}).get("request_id") != request.get("id")


def switched_at(state: dict) -> str | None:
    """When the counting machine carried out the last request, if that request changed the live version. None for any
    other request, one it refused or has not answered, and when live.json was changed by hand."""
    request, result = state.get("request") or {}, state.get("last_result") or {}
    changed = (
        request.get("action") in ("put_live", "rollback") and bool(result.get("ok")) and not request_running(state)
    )
    return result.get("at") if changed else None


def machine_off(last_photo: str | None, now: datetime) -> bool:
    """Whether the counting machine counts as off: no photo at all, or none for more than MACHINE_OFF_AFTER."""
    return not last_photo or now - datetime.fromisoformat(last_photo) > MACHINE_OFF_AFTER


def can(
    action: str,
    state: dict,
    version: dict | None,
    verdict_state: str | None,
    *,
    last_photo: str | None,
    now: datetime,
) -> str | None:
    """Why `action` may not be asked now, in words for the Model page, or None when it may.

    Nothing may be asked of a counting machine that is off: the runner switches the release pointer before it
    restarts the worker, so a request it cannot finish would hang and the old release would run once the machine is
    back, while the page says nothing is changed. The lock comes only after a day without photos and no sooner: when
    a new release stops the machine from counting, rolling back is the way out."""
    if action not in ACTIONS:
        return f"Unknown action: {action}."
    if machine_off(last_photo, now):
        return MACHINE_OFF
    if request_running(state):
        return "Another request is still running."
    if action == "rollback":
        return None if state.get("previous") else "There is no earlier version to roll back to."
    status = (version or {}).get("status")
    if action == "discard":
        return None if status in ("candidate", "parallel") else "Only a waiting or running candidate can be discarded."
    if (version or {}).get("version_id") != state.get("candidate"):
        return "Only the candidate that is running now can be put live."
    if status != "parallel":
        return "Only a version that is running in parallel with the live one can be put live."
    if verdict_state not in MAY_GO_LIVE:
        return "The parallel run has not reached a result that allows this yet."
    return None
