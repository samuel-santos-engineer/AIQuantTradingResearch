"""P6-02 B4 static lifecycle obligations, not a lifecycle controller.

Timeout, termination and cleanup are requirements for future independent
qualification; no clock, process, runner, shell or cleanup operation exists.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class LifecycleRequirements:
    checks: tuple[str, ...] = (
        "trusted_deadline_and_monotonic_time_source",
        "bounded_preflight_and_dispatch_timeout",
        "runner_identity_bound_to_execution_receipt",
        "independent_watchdog_and_termination_confirmation",
        "credential_network_and_process_isolation",
        "cleanup_of_processes_temporary_data_and_artifacts",
        "post_termination_no_charge_and_resource_disposal_evidence",
        "failure_and_timeout_receipts_integrity_protected",
    )


@dataclass(frozen=True)
class LifecycleDecision:
    status: str = "BLOCKED"
    dispatch_authorized: bool = False
    lifecycle_started: bool = False
    termination_verified: bool = False
    cleanup_verified: bool = False
    reason: str = "lifecycle enforcement and cleanup are not implemented"


def describe_lifecycle(
    request: Any = None,
    deadline: Any = None,
    observed_state: Any = None,
) -> LifecycleDecision:
    """Return a non-operational blocked lifecycle for every input."""
    return LifecycleDecision()
