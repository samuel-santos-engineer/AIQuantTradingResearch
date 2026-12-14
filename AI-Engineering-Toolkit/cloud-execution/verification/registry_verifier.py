"""Independently pinned B2 command/path registry validation; no I/O or execution."""

from __future__ import annotations

import hashlib
import re
from typing import Any, Mapping

from .contract_verifier import VerificationError, strict_json, _literal_path

MAX_COMMAND_REGISTRY_BYTES = 131_072
MAX_PROTECTED_REGISTRY_BYTES = 32_768


def _require_digest(
    raw: Any, digest: Any, *, maximum_bytes: int,
) -> dict[str, Any]:
    if (
        type(raw) is not bytes or len(raw) > maximum_bytes
        or type(digest) is not str
        or not re.fullmatch(r"[0-9a-f]{64}", digest)
        or hashlib.sha256(raw).hexdigest() != digest
    ):
        raise VerificationError("registry bytes, size or supplied digest mismatch")
    doc = strict_json(raw, max_bytes=maximum_bytes, max_depth=12)
    if type(doc) is not dict:
        raise VerificationError("registry is not an object")
    return doc


def verify_registries(
    task: Mapping[str, Any],
    *,
    command_registry_bytes: bytes | None,
    independently_pinned_command_sha256: str | None,
    protected_paths_bytes: bytes | None,
    independently_pinned_protected_sha256: str | None,
) -> None:
    """Check supplied digest equality and shapes of REQUESTED entries only.

    Independently owner-approved registry formats, pin provenance and approved
    contents are NOT established here. Non-requested command entries are not
    validated; neither matching hashes nor shallow shape checks prove safe
    executable/argv semantics, filesystem isolation or command authorization.
    Any positive result is PROVISIONAL and must not authorize execution.
    """
    commands = _require_digest(
        command_registry_bytes, independently_pinned_command_sha256,
        maximum_bytes=MAX_COMMAND_REGISTRY_BYTES,
    )
    protected = _require_digest(
        protected_paths_bytes, independently_pinned_protected_sha256,
        maximum_bytes=MAX_PROTECTED_REGISTRY_BYTES,
    )
    if task["security"]["command_registry_version"] != independently_pinned_command_sha256:
        raise VerificationError("command registry version mismatch")
    # Do not invent official format: require future externally approved
    # exact objects and reject unknown schemas instead of trusting arbitrary
    # task-selected registry JSON.
    if set(commands) != {"registry_version", "entries"} or commands["registry_version"] != "1":
        raise VerificationError("unapproved command registry envelope")
    if type(commands["entries"]) is not dict or len(commands["entries"]) > 1024:
        raise VerificationError("unapproved or oversized registry entries")
    requested = task["security"]["allowed_commands"]
    if any(key not in commands["entries"] for key in requested):
        raise VerificationError("unapproved command identifier")
    for key in requested:
        entry = commands["entries"][key]
        if type(entry) is not dict or set(entry) != {
            "executable", "argv", "environment", "working_directory",
            "resource_limits", "argument_types", "allowed_values",
        }:
            raise VerificationError("incomplete command definition")
        if (
            type(entry["executable"]) is not str
            or not entry["executable"].startswith("/")
            or type(entry["argv"]) is not list
            or any(type(item) is not str for item in entry["argv"])
            or type(entry["environment"]) is not dict
            or type(entry["working_directory"]) is not str
            or type(entry["resource_limits"]) is not dict
            or type(entry["argument_types"]) is not dict
            or type(entry["allowed_values"]) is not dict
        ):
            raise VerificationError("malformed fixed command definition")
    if set(protected) != {"registry_version", "exact_paths"} or protected["registry_version"] != "1":
        raise VerificationError("unapproved protected-path envelope")
    paths = protected["exact_paths"]
    if type(paths) is not list or len(paths) > 1024 or any(
        not _literal_path(p) for p in paths
    ):
        raise VerificationError("invalid protected-path registry")
    if len(set(paths)) != len(paths) or len({p.casefold() for p in paths}) != len(paths):
        raise VerificationError("ambiguous protected paths")
    forbidden = {p.casefold() for p in paths}
    if any(p.casefold() in forbidden for p in task["security"]["allowed_paths"]):
        raise VerificationError("requested path is protected")
    # No positive enforcement decision: these are necessary, not sufficient.
