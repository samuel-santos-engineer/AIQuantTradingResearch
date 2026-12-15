"""P6-02 B4 declarative eligibility requirements, not a grant verifier.

No positive authority, zero-cost or revision qualification is derivable
from caller-created DTOs, grant locators, billing claims or snapshots.
This file does not import unmerged B1+B2 or B3 implementations.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class EligibilityRequirements:
    checks: tuple[str, ...] = (
        "schema_and_task_contract_independently_pinned",
        "current_owner_grant_authenticated_and_scope_matched",
        "source_and_workflow_revision_current_and_pinned",
        "owner_grant_fresh_not_revoked_and_replay_unclaimed",
        "protected_path_and_command_registries_verified",
        "runner_isolation_and_no_credentials_independently_verified",
        "exact_account_runner_quota_and_billability_verified",
        "external_atomic_zero_charge_interlock_enforced",
        "separate_owner_execution_authorization_current",
    )


@dataclass(frozen=True)
class EligibilityDecision:
    status: str = "BLOCKED"
    dispatch_authorized: bool = False
    authority_qualified: bool = False
    cost_qualified: bool = False
    revision_qualified: bool = False
    reason: str = "independent authority, revision and cost gates unavailable"


def assess_execution_eligibility(
    request: Any = None,
    authority_evidence: Any = None,
    cost_evidence: Any = None,
    revision_evidence: Any = None,
) -> EligibilityDecision:
    """Fail closed regardless of caller-provided objects or positive flags."""
    return EligibilityDecision()
