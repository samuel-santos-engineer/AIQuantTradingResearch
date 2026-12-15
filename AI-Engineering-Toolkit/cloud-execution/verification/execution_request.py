"""P6-02 B4 static request envelope; never an executable task contract.

An immutable request is a description, not authenticated authorization.
No raw contract, credentials, commands, paths, URLs or arbitrary payloads
are stored. Construction performs no filesystem or network operations.
"""

from __future__ import annotations

from dataclasses import dataclass

_REPOSITORY = "samuel-santos-engineer/AIQuantTradingResearch"
_HEX = frozenset("0123456789abcdef")
_TASK_CHARS = frozenset(
    "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789._-"
)


@dataclass(frozen=True)
class ExecutionRequest:
    task_id: str
    source_sha: str
    workflow_revision_sha: str
    timeout_minutes: int
    cost_ceiling_cents: int
    repository: str = _REPOSITORY
    execution_mode: str = "read-only"
    network: str = "disabled"
    credentials: str = "none"
    github_write: bool = False
    production_access: bool = False
    codex_allowed: bool = False


@dataclass(frozen=True)
class RequestInspection:
    status: str = "BLOCKED"
    dispatch_authorized: bool = False
    structurally_bounded: bool = False
    reason: str = "independent request and grant qualification unavailable"


def inspect_request(value: object) -> RequestInspection:
    """Check only bounded shape; shape is not authority or execution consent.

    A caller can construct or forge a DTO, so no field ever changes BLOCKED.
    """
    bounded = (
        type(value) is ExecutionRequest
        and type(value.task_id) is str
        and 3 <= len(value.task_id) <= 80
        and value.task_id[0].isalnum()
        and value.task_id[0].isascii()
        and all(char in _TASK_CHARS for char in value.task_id)
        and type(value.source_sha) is str
        and len(value.source_sha) == 40
        and all(char in _HEX for char in value.source_sha)
        and type(value.workflow_revision_sha) is str
        and len(value.workflow_revision_sha) == 40
        and all(char in _HEX for char in value.workflow_revision_sha)
        and type(value.timeout_minutes) is int
        and 1 <= value.timeout_minutes <= 60
        and type(value.cost_ceiling_cents) is int
        and value.cost_ceiling_cents == 0
        and value.repository == _REPOSITORY
        and value.execution_mode in ("read-only", "synthetic-patch")
        and value.network == "disabled"
        and value.credentials == "none"
        and value.github_write is False
        and value.production_access is False
        and value.codex_allowed is False
    )
    return RequestInspection(structurally_bounded=bounded)
