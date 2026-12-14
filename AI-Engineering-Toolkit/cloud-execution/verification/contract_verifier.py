"""Strict, non-authorizing P6-01 task-contract verification (Draft 2020-12)."""

from __future__ import annotations

import json
import re
from typing import Any, Mapping


class VerificationError(ValueError):
    """Invalid, ambiguous, or unverifiable static verification input."""


def _unique_pairs(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise VerificationError("duplicate JSON member")
        result[key] = value
    return result


def _reject_constant(value: str) -> None:
    raise VerificationError("non-finite JSON number")


def strict_json(source: str | bytes) -> Any:
    """Reject duplicate keys, non-JSON constants, BOMs and non-UTF-8 bytes.

    Strict JSON parsing alone is not a Draft 2020-12 schema validation.
    """
    if isinstance(source, bytes):
        try:
            source = source.decode("utf-8", errors="strict")
        except UnicodeError as exc:
            raise VerificationError("non-UTF-8 JSON") from exc
    if not isinstance(source, str) or source.startswith("\ufeff"):
        raise VerificationError("JSON must be UTF-8 without BOM")
    try:
        return json.loads(
            source, object_pairs_hook=_unique_pairs,
            parse_constant=_reject_constant,
        )
    except (ValueError, TypeError, RecursionError) as exc:
        raise VerificationError("invalid or ambiguous JSON") from exc


def _object_keys(value: Any, keys: set[str], required: set[str] | None = None) -> bool:
    return type(value) is dict and set(value) <= keys and (
        required is None or required <= set(value)
    )


def _literal_path(path: Any) -> bool:
    if type(path) is not str or len(path) > 240:
        return False
    segments = path.split("/")
    if not segments or any(
        not re.fullmatch(r"[A-Za-z0-9_-][A-Za-z0-9._-]*", part, flags=re.ASCII)
        or part in (".", "..") for part in segments
    ):
        return False
    protected = re.compile(
        r"^(?:\.git|\.github|AGENTS\.md|secrets\.txt|\.env(?:\..+)?|"
        r"credentials(?:\..+)?|id_rsa|id_ed25519)$", re.ASCII
    )
    if any(protected.fullmatch(part) for part in segments):
        return False
    return True


def validate_task(
    raw_task: str | bytes,
    *,
    pinned_schema_bytes: bytes | None,
    pinned_schema_sha256: str | None,
    draft202012_validator: Any = None,
) -> dict[str, Any]:
    """Require independently pinned official schema and trusted dialect validator.

    The caller supplies the exact P6-01 schema bytes and digest from a trusted
    source, *not* from the task. The caller must also provide an independently
    qualified Draft 2020-12 validator. No package is imported or installed here.
    Without those inputs this method BLOCKS instead of approximating validation.
    """
    import hashlib

    task = strict_json(raw_task)
    if type(task) is not dict:
        raise VerificationError("task must be a JSON object")
    if (
        type(pinned_schema_bytes) is not bytes
        or type(pinned_schema_sha256) is not str
        or not re.fullmatch(r"[0-9a-f]{64}", pinned_schema_sha256)
        or hashlib.sha256(pinned_schema_bytes).hexdigest() != pinned_schema_sha256
    ):
        raise VerificationError("independently pinned P6-01 schema unavailable")
    schema = strict_json(pinned_schema_bytes)
    if type(schema) is not dict or schema.get("$schema") != (
        "https://json-schema.org/draft/2020-12/schema"
    ) or schema.get("$id") != "https://schemas.aiqr.invalid/phase6/task/1.0":
        raise VerificationError("unexpected P6-01 schema")
    if draft202012_validator is None:
        raise VerificationError("independently qualified Draft 2020-12 validator unavailable")
    # A validator object is trusted only when instantiated and qualified by the
    # separate coordinator; arbitrary task-supplied validator objects are denied.
    if not callable(getattr(draft202012_validator, "validate", None)):
        raise VerificationError("Draft 2020-12 validator unavailable")
    try:
        draft202012_validator.validate(task)
    except Exception as exc:
        raise VerificationError("task violates pinned Draft 2020-12 schema") from exc
    if task.get("schema_version") != "1.0":
        raise VerificationError("unsupported task version")
    security = task.get("security")
    if type(security) is not dict:
        raise VerificationError("missing security policy")
    paths, commands = security.get("allowed_paths"), security.get("allowed_commands")
    if (
        type(paths) is not list or not paths
        or any(not _literal_path(path) for path in paths)
        or len(set(paths)) != len(paths)
        or len({path.casefold() for path in paths}) != len(paths)
    ):
        raise VerificationError("invalid, protected, or ambiguous literal path")
    if (
        type(commands) is not list or not commands
        or any(type(c) is not str or not re.fullmatch(
            r"[a-z][a-z0-9-]{1,39}@[1-9][0-9]*", c, flags=re.ASCII
        ) for c in commands)
        or len(set(commands)) != len(commands)
    ):
        raise VerificationError("invalid or duplicate command key")
    if not (
        task.get("agent", {}).get("implementation") == "none"
        and task["agent"].get("codex_allowed") is False
        and task["agent"].get("model_provider") == "none"
        and task["agent"].get("model_id") == "none"
        and security.get("network") == "disabled"
        and security.get("credentials") == "none"
        and security.get("github_write") is False
        and security.get("production_access") is False
        and type(task.get("execution", {}).get("cost_ceiling_cents")) is int
        and task["execution"]["cost_ceiling_cents"] == 0
    ):
        raise VerificationError("offline/no-inference security invariants missing")
    return task
