"""Owner-grant-v1 canonical scope and authenticated provenance checks.

This module never queries GitHub; authenticated snapshots and trusted owner
identity must come from an independent coordinator.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import hashlib
import json
import re
from typing import Any, Mapping

from .contract_verifier import VerificationError, strict_json

_FIELDS = (
    "grant_version", "grant_id", "grant_revision", "task_id", "repository",
    "commit_sha", "issue_number", "execution_mode", "environment",
    "allowed_paths", "allowed_commands", "command_registry_version",
    "agent_implementation", "model_provider", "model_id", "network",
    "credentials", "timeout_minutes", "cost_ceiling_cents", "issued_at",
    "expires_at", "state",
)
_BINDINGS = {
    "grant_version": ("authorization", "grant_version"),
    "grant_id": ("authorization", "grant_id"),
    "grant_revision": ("authorization", "grant_revision"),
    "task_id": ("identity", "task_id"),
    "repository": ("source", "repository"),
    "commit_sha": ("source", "commit_sha"),
    "issue_number": ("identity", "issue_number"),
    "execution_mode": ("execution", "mode"),
    "environment": ("execution", "environment"),
    "timeout_minutes": ("execution", "timeout_minutes"),
    "cost_ceiling_cents": ("execution", "cost_ceiling_cents"),
    "allowed_paths": ("security", "allowed_paths"),
    "allowed_commands": ("security", "allowed_commands"),
    "command_registry_version": ("security", "command_registry_version"),
    "agent_implementation": ("agent", "implementation"),
    "model_provider": ("agent", "model_provider"),
    "model_id": ("agent", "model_id"),
    "network": ("security", "network"),
    "credentials": ("security", "credentials"),
    "issued_at": ("authorization", "issued_at"),
    "expires_at": ("authorization", "expires_at"),
}
_COMMENT_URL = re.compile(
    r"^https://github\.com/samuel-santos-engineer/"
    r"AIQuantTradingResearch/issues/([1-9][0-9]*)#issuecomment-([1-9][0-9]*)$"
)
_UTC = re.compile(r"^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z$")

MAX_COMMENT_UTF8_BYTES = 65_536
MAX_GRANT_JSON_BYTES = 16_384


def _instant(value: Any) -> datetime:
    if type(value) is not str or not _UTC.fullmatch(value):
        raise VerificationError("timestamp is not canonical UTC")
    try:
        return datetime.strptime(value, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
    except ValueError as exc:
        raise VerificationError("invalid UTC timestamp") from exc


def _exact_json(a: Any, b: Any) -> bool:
    if type(a) is not type(b):
        return False
    if type(a) is dict:
        return a.keys() == b.keys() and all(_exact_json(v, b[k]) for k, v in a.items())
    if type(a) is list:
        return len(a) == len(b) and all(_exact_json(x, y) for x, y in zip(a, b))
    return a == b


def canonical_grant_bytes(value: Any) -> bytes:
    """RFC 8785 subset is intentionally NOT claimed as complete.

    For this v1 flat grant payload, restrict scalars to ASCII, canonical UTC
    strings, exact non-negative integers, lists of ASCII strings, and booleans
    only where governance permits. This avoids JS-number and Unicode ambiguity
    while still yielding RFC 8785-equivalent JSON for accepted data.
    Unproven cases fail closed, never replaced by loose json.dumps hashing.
    """
    if type(value) is not dict or set(value) != set(_FIELDS):
        raise VerificationError("grant keys missing or unexpected")
    for key, item in value.items():
        if type(item) is str:
            if not item.isascii() or any(ord(c) < 0x20 for c in item):
                raise VerificationError("unsupported canonical string")
        elif type(item) is int:
            if item < 0 or item > (2**53 - 1):
                raise VerificationError("noncanonical integer")
        elif type(item) is list:
            if any(type(s) is not str or not s.isascii() or any(
                ord(c) < 0x20 for c in s
            ) for s in item):
                raise VerificationError("unsupported canonical list")
        else:
            raise VerificationError("unsupported canonical grant value")
    return json.dumps(value, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=False, allow_nan=False).encode("utf-8")


def _extract_one_grant(body: Any) -> dict[str, Any]:
    if type(body) is not str:
        raise VerificationError("missing authenticated comment body")
    try:
        comment_size = len(body.encode("utf-8", errors="strict"))
    except UnicodeError as exc:
        raise VerificationError("non-UTF-8 grant comment") from exc
    if comment_size > MAX_COMMENT_UTF8_BYTES:
        raise VerificationError("owner comment exceeds static input limit")
    blocks = re.findall(r"```json\s*\n(.*?)\n```", body, flags=re.DOTALL)
    if len(blocks) != 1 or len(re.findall(r"```", body)) != 2:
        raise VerificationError("expected exactly one owner-grant-v1 JSON fence")
    grant = strict_json(blocks[0], max_bytes=MAX_GRANT_JSON_BYTES, max_depth=8)
    if type(grant) is not dict or set(grant) != set(_FIELDS):
        raise VerificationError("wrong owner-grant-v1 fields")
    return grant


def verify_grant(
    task: Mapping[str, Any],
    *,
    authenticated_comment: Mapping[str, Any] | None,
    pinned_owner_login: str | None,
    trusted_now: datetime | None,
    fixed_revocation_registry_ref: str | None,
) -> dict[str, Any]:
    """Verify owner provenance and exact grant-to-task binding without I/O.

    authenticated_comment must originate from an independently authenticated
    GitHub API retrieval, not from task input or a supplied comment URL.
    Caller is responsible for independently verified transport, owner identity,
    current revision, fresh authenticated GitHub snapshot and authoritative
    registry pin. This function only compares caller-supplied metadata; a
    successful return is PROVISIONAL, not independent proof of provenance.
    The source never rereads current GitHub state or checks revocation.
    """
    if not all((
        type(task) is dict,
        type(authenticated_comment) is dict,
        type(pinned_owner_login) is str,
        pinned_owner_login == "samuel-santos-engineer",
        type(fixed_revocation_registry_ref) is str,
        isinstance(trusted_now, datetime),
        trusted_now.tzinfo is not None,
    )):
        raise VerificationError("independent authority or trusted clock unavailable")
    identity, auth, source = task["identity"], task["authorization"], task["source"]
    comment = authenticated_comment
    locator = _COMMENT_URL.fullmatch(identity["authorization_ref"])
    if (
        locator is None or int(locator.group(1)) != identity["issue_number"]
        or int(locator.group(2)) != auth["comment_id"]
        or source["repository"] != "samuel-santos-engineer/AIQuantTradingResearch"
        or auth["owner_login"] != pinned_owner_login
        or auth["revocation_registry_ref"] != fixed_revocation_registry_ref
        or type(comment.get("id")) is not int or comment["id"] != auth["comment_id"]
        or comment.get("html_url") != identity["authorization_ref"]
        or comment.get("author_association") != "OWNER"
        or type(comment.get("user")) is not dict
        or comment["user"].get("login") != pinned_owner_login
        or comment.get("created_at") != auth["comment_created_at"]
        or comment.get("updated_at") != auth["comment_updated_at"]
        or comment.get("issue_url") != (
            "https://api.github.com/repos/"
            "samuel-santos-engineer/AIQuantTradingResearch/issues/"
            + str(identity["issue_number"])
        )
    ):
        raise VerificationError("unauthenticated or mismatched owner comment")
    issued, expires = _instant(auth["issued_at"]), _instant(auth["expires_at"])
    now = trusted_now.astimezone(timezone.utc)
    if not (issued <= now < expires and issued < expires and expires-issued <= timedelta(hours=24)):
        raise VerificationError("grant expired, premature or longer than 24 hours")
    if _instant(auth["comment_created_at"]) > issued:
        raise VerificationError("grant predates comment creation")
    if _instant(auth["comment_updated_at"]) > now:
        raise VerificationError("comment last edited in future")
    grant = _extract_one_grant(comment.get("body"))
    if grant.get("state") != "active" or grant.get("grant_version") != "1":
        raise VerificationError("grant inactive or wrong version")
    for key, (section, field) in _BINDINGS.items():
        if not _exact_json(grant[key], task[section][field]):
            raise VerificationError("grant-to-task scope mismatch: " + key)
    digest = hashlib.sha256(canonical_grant_bytes(grant)).hexdigest()
    if digest != auth["grant_sha256"]:
        raise VerificationError("owner grant digest mismatch")
    return grant
