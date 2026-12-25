"""P6-02 B3: unconditional non-dispatching gate; never operational.

No GitHub Actions workflow, queue, runtime, shell, network or secret access.
Provisional input from unmerged B1+B2 is not imported or duplicated.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class DispatchGateDecision:
    status: str = "BLOCKED"
    dispatch_authorized: bool = False
    reason: str = "external authority and zero-cost enforcement unqualified"


def evaluate_dispatch_gate(
    authority: Any = None,
    cost: Any = None,
    *,
    source_revision: str | None = None,
    workflow_revision: str | None = None,
) -> DispatchGateDecision:
    """Return BLOCKED on all paths, even when supplied objects claim PASS.

    This static interface does NOT call, authenticate, inspect or dispatch a
    task; no success decision exists. Inputs are untrusted placeholders.
    """
    return DispatchGateDecision(
        status="BLOCKED",
        dispatch_authorized=False,
        reason="external authority and zero-cost enforcement unqualified",
    )
