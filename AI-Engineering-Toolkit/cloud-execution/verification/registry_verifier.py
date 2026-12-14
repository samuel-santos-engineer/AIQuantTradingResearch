"""Independently pinned B2 command/path registry validation; no I/O or execution."""

from __future__ import annotations

import hashlib
import re
from typing import Any, Mapping

from .contract_verifier import VerificationError, strict_json, _literal_path


def _require_digest(raw: Any, digest: Any) -> dict[str, Any]:
    if (
        type(raw) is not bytes or type(digest) is not str
        or not re.fullmatch(r"[0-9a-f]{64}", digest)
        or hashlib.sha256(raw).hexdigest() != digest
    ):
        raise VerificationError("trusted registry bytes or independent pin unavailable")
    doc = strict_json(raw)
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
    """Check authenticated pinned registry artifacts and exact key/path coverage.

    The external owner-reviewed registry protocol is not yet established.
    These deliberately narrow structural checks do not attest approved
    executables, argv types, filesystem paths, symlinks, isolation or safety.
    They must be followed by separately qualified B2/B3 enforcement.
    """
    commands = _require_digest(command_registry_bytes, independently_pinned_command_sha256)
    protected = _require_digest(protected_paths_bytes, independently_pinned_protected_sha256)
    if task["security"]["command_registry_version"] != independently_pinned_command_sha256:
        raise VerificationError("command registry version mismatch")
    # Do not invent official format: require future externally approved
    # exact objects and reject unknown schemas instead of trusting arbitrary
    # task-selected registry JSON.
    if set(commands) != {"registry_version", "entries"} or commands["registry_version"] != "1":
        raise VerificationError("unapproved command registry envelope")
    if type(commands["entries"]) is not dict:
        raise VerificationError("unapproved registry entries")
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
    if type(paths) is not list or any(not _literal_path(p) for p in paths):
        raise VerificationError("invalid protected-path registry")
    if len(set(paths)) != len(paths) or len({p.casefold() for p in paths}) != len(paths):
        raise VerificationError("ambiguous protected paths")
    forbidden = {p.casefold() for p in paths}
    if any(p.casefold() in forbidden for p in task["security"]["allowed_paths"]):
        raise VerificationError("requested path is protected")
    # No positive enforcement decision: these are necessary, not sufficient.
