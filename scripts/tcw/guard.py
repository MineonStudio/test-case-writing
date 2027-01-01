from __future__ import annotations


class UnauthorizedError(Exception):
    pass


# Side-effect counter used by tests. Never talks to a real external system.
EXTERNAL_CALLS = []


def submit_external_operation(action, authorized=False, token=None):
    """Refuse real-system operations unless the caller passes an explicit authorization flag or token."""
    if not authorized and not token:
        raise UnauthorizedError("unauthorized: explicit user authorization is required")
    EXTERNAL_CALLS.append({"action": action, "authorized": True})
    return {"ok": True, "action": action, "submitted": False, "note": "local stub; no external system was contacted"}


def reset_external_calls():
    EXTERNAL_CALLS.clear()
