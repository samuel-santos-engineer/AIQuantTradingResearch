"""P6-02 B5-A static receipt and validation obligations; no execution.

Every outcome, command result, check and usage declaration is untrusted
until independently tied to the runner and verified. No success is inferred.
"""

from __future__ import annotations

from dataclasses import dataclass

EXECUTION_STATUSES = ("success", "failed", "timed-out", "cancelled", "blocked")
CHECK_OUTCOMES = ("passed", "failed", "skipped", "not-run", "incomplete")
REQUIRED_RECEIPT_FIELDS = (
    "receipt_version",
    "task_id",
    "grant_id",
    "grant_revision",
    "grant_sha256",
    "source_sha",
    "environment",
    "runner_identity",
    "started_at_utc",
    "ended_at_utc",
    "status",
    "attempted_commands_and_exit_codes_or_not_started_reasons",
    "checks_run_and_not_run",
    "resource_usage_and_cost_observations",
    "artifact_manifest_sha256",
    "incomplete",
    "missing_artifacts",
    "failure_or_timeout_reason",
)
REQUIRED_VALIDATION_FIELDS = (
    "checks",
    "outcomes",
    "failures",
    "skipped_checks",
    "not_run_checks",
    "incomplete",
)


@dataclass(frozen=True)
class CommandResultDeclaration:
    command_identifier: str
    attempted: bool
    exit_code: int | None
    not_started_reason: str | None


@dataclass(frozen=True)
class CheckResultDeclaration:
    check_identifier: str
    outcome: str
    detail: str


@dataclass(frozen=True)
class ReceiptObligations:
    receipt_version: str = "1"
    required_fields: tuple[str, ...] = REQUIRED_RECEIPT_FIELDS
    valid_statuses: tuple[str, ...] = EXECUTION_STATUSES
    failure_receipt_required: bool = True
    timeout_receipt_required: bool = True
    partial_evidence_marked_incomplete: bool = True
    externally_attributed_receipt_if_runner_cannot_report: bool = True


@dataclass(frozen=True)
class ValidationObligations:
    required_fields: tuple[str, ...] = REQUIRED_VALIDATION_FIELDS
    outcomes: tuple[str, ...] = CHECK_OUTCOMES
    skipped_and_not_run_explicit: bool = True
    failure_and_timeout_never_inferred_success: bool = True


@dataclass(frozen=True)
class ReceiptDecision:
    status: str = "BLOCKED"
    publication_authorized: bool = False
    receipt_authenticated: bool = False
    validation_authenticated: bool = False
    reason: str = "execution and validation evidence not independently verified"


def inspect_receipt(
    receipt: object = None,
    validation_results: object = None,
) -> ReceiptDecision:
    """Never turn self-reported success, skipped checks or partial data into PASS."""
    return ReceiptDecision()
