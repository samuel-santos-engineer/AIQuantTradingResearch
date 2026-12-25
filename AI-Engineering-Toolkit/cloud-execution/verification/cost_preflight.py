"""P6-02 B3: zero-charge dispatch preflight requirements, not cost approval.

A zero requested task ceiling, free-tier claim, proposed runner or GitHub
Actions timeout cannot establish current zero-billable eligibility. Only a
separately approved external accounting/interlock mechanism could do so.
No billing API, network call or workflow operation is performed here.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Mapping


@dataclass(frozen=True)
class CostRequirements:
    """Future independently authenticated external evidence obligations."""

    checks: tuple[str, ...] = (
        "account_and_billing_owner_independently_verified",
        "eligible_entitlement_and_runner_exactly_verified",
        "current_quota_usage_and_remaining_balance_verified",
        "minute_and_startup_billing_exposure_verified",
        "artifact_storage_and_transfer_charges_verified",
        "runner_workflow_and_revision_billing_binding_verified",
        "rerun_and_direct_dispatch_bypass_prevented",
        "externally_enforced_atomic_no_charge_interlock_verified",
        "entitlements_and_prices_refreshed_before_any_dispatch",
    )


@dataclass(frozen=True)
class CostPreflight:
    status: str
    reasons: tuple[str, ...]
    zero_cost_qualified: bool = False
    dispatch_authorized: bool = False


def inspect_cost_requirements(
    evidence: Mapping[str, object] | None = None,
    *,
    requested_cost_ceiling_cents: object = None,
) -> CostPreflight:
    """Bound and classify request metadata; NEVER make cost guarantees.

    The value zero is a request, not an entitlement. No external pricing,
    quota, or billing evidence can be authenticated in this static module.
    """
    reasons = ["account billing, quota and no-charge interlock unverified"]
    if (
        type(requested_cost_ceiling_cents) is not int
        or requested_cost_ceiling_cents != 0
    ):
        reasons.append("cost ceiling must be exactly zero")
    return CostPreflight(
        status="BLOCKED",
        reasons=tuple(reasons),
        zero_cost_qualified=False,
        dispatch_authorized=False,
    )
