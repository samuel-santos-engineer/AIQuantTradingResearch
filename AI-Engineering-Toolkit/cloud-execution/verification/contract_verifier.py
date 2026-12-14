"""Strict, non-authorizing P6-01 task-contract verification (Draft 2020-12)."""

from __future__ import annotations

import json
import math
import re
from typing import Any, Mapping

# Static resource bounds only; not a qualified runtime sandbox.
MAX_TASK_JSON_BYTES = 262_144
MAX_SCHEMA_JSON_BYTES = 262_144
MAX_JSON_DEPTH = 32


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


def _finite_float(token: str) -> float:
    """Reject exponent-overflow numbers that JSON's default float parser accepts."""
    try:
        number = float(token)
    except (OverflowError, ValueError) as exc:
        raise VerificationError("invalid JSON float") from exc
    if not math.isfinite(number):
        raise VerificationError("non-finite JSON float")
    return number


def _bounded_integer(token: str) -> int:
    # Reject numerically non-interoperable JSON integers before int conversion.
    if len(token.lstrip("-")) > 16:
        raise VerificationError("JSON integer exceeds bounded decimal digits")
    number = int(token)
    if abs(number) > 2**53 - 1:
        raise VerificationError("JSON integer exceeds exact interoperability range")
    return number


def _limit_depth(source: str, maximum: int) -> None:
    """Bound delimiter nesting before parsing, ignoring braces inside strings."""
    depth = 0
    quoted = False
    escaped = False
    for char in source:
        if quoted:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == '"':
                quoted = False
        elif char == '"':
            quoted = True
        elif char in "[{":
            depth += 1
            if depth > maximum:
                raise VerificationError("JSON nesting exceeds static limit")
        elif char in "]}":
            depth -= 1
            if depth < 0:
                raise VerificationError("invalid JSON delimiter nesting")


def strict_json(
    source: str | bytes, *, max_bytes: int = MAX_TASK_JSON_BYTES,
    max_depth: int = MAX_JSON_DEPTH,
) -> Any:
    """Bound input and reject duplicate keys, nonfinite numbers, BOM and UTF-8 errors.

    This preliminary parser is NOT a Draft 2020-12 schema validator.
    """
    if type(max_bytes) is not int or not 0 < max_bytes <= MAX_TASK_JSON_BYTES:
        raise VerificationError("invalid JSON byte limit")
    if type(max_depth) is not int or not 0 < max_depth <= MAX_JSON_DEPTH:
        raise VerificationError("invalid JSON nesting limit")
    if isinstance(source, bytes):
        if len(source) > max_bytes:
            raise VerificationError("JSON input exceeds static size limit")
        try:
            source = source.decode("utf-8", errors="strict")
        except UnicodeError as exc:
            raise VerificationError("non-UTF-8 JSON") from exc
    if type(source) is not str or source.startswith("\ufeff"):
        raise VerificationError("JSON must be UTF-8 without BOM")
    try:
        raw_size = len(source.encode("utf-8", errors="strict"))
    except UnicodeError as exc:
        raise VerificationError("non-UTF-8 JSON text") from exc
    if raw_size > max_bytes:
        raise VerificationError("JSON input exceeds static size limit")
    _limit_depth(source, max_depth)
    try:
        return json.loads(
            source, object_pairs_hook=_unique_pairs,
            parse_constant=_reject_constant, parse_float=_finite_float,
            parse_int=_bounded_integer,
        )
    except VerificationError:
        raise
    except (ValueError, TypeError, RecursionError, OverflowError) as exc:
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
    """Perform a PROVISIONAL precheck, never an attested schema verification.

    A caller-supplied `validate` method (including a no-op) cannot prove
    validator identity, Draft 2020-12 dialect/metaschema qualification or
    binding to the pinned schema. Even on return, the decision layer MUST
    leave `static_contract_checked=False`. A separately authorized future
    coordinator must independently attest schema SHA, validator identity,
    instantiated schema, dialect and metaschema before a verified claim.
    No package is installed or imported to supply that external proof.
    """
    import hashlib

    task = strict_json(raw_task, max_bytes=MAX_TASK_JSON_BYTES, max_depth=MAX_JSON_DEPTH)
    if type(task) is not dict:
        raise VerificationError("task must be a JSON object")
    if (
        type(pinned_schema_bytes) is not bytes
        or type(pinned_schema_sha256) is not str
        or not re.fullmatch(r"[0-9a-f]{64}", pinned_schema_sha256)
        or hashlib.sha256(pinned_schema_bytes).hexdigest() != pinned_schema_sha256
    ):
        raise VerificationError("independently pinned P6-01 schema unavailable")
    schema = strict_json(pinned_schema_bytes, max_bytes=MAX_SCHEMA_JSON_BYTES)
    if type(schema) is not dict or schema.get("$schema") != (
        "https://json-schema.org/draft/2020-12/schema"
    ) or schema.get("$id") != "https://schemas.aiqr.invalid/phase6/task/1.0":
        raise VerificationError("unexpected P6-01 schema")
    if draft202012_validator is None or not callable(
        getattr(draft202012_validator, "validate", None)
    ):
        raise VerificationError("Draft 2020-12 provisional validator unavailable")
    # Invoking an injected callable is NOT proof that it validated this pinned
    # schema, was qualified against the official metaschema, or is trustworthy.
    # Even a no-op callable cannot set any verified decision-stage flag.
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
