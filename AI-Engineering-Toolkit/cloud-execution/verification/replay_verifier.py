"""B2 fail-closed interfaces for independently authenticated revocation/replay.

No in-memory replay substitute, fabricated ledger result, or network access.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Mapping, Protocol

from .contract_verifier import VerificationError


@dataclass(frozen=True)
class ExternalStateAttestation:
    """External coordinator's assertion; not self-authenticating.

    A future independently approved state verification layer must bind
    issuer, authoritative source, grant revision, freshness and exact tuple
    cryptographically or via an equivalent independently verified channel.
    """
    trusted: bool
    grant_id: str
    grant_revision: int
    task_id: str
    registry_revision: str
    revoked: bool
    replay_claimed: bool


class RevocationReader(Protocol):
    def current_state(self, grant_id: str, grant_revision: int, task_id: str) -> ExternalStateAttestation:
        """Must independently fetch and authenticate current authoritative state."""
        ...


class AtomicReplayLedger(Protocol):
    def atomic_claim(self, grant_id: str, grant_revision: int, task_id: str) -> bool:
        """Must atomically durably claim tuple or fail closed (external service)."""
        ...


def require_external_state(
    grant: Mapping[str, Any], task: Mapping[str, Any],
    *, revocation_reader: RevocationReader | None,
    replay_ledger: AtomicReplayLedger | None,
    independently_pinned_registry_revision: str | None,
) -> None:
    """No default success; state interfaces are insufficient absent qualification.

    B2 intentionally provides no implementation of revocation authentication
    or atomic durable replay. This function must never authorize dispatch.
    """
    if (
        revocation_reader is None or replay_ledger is None
        or type(independently_pinned_registry_revision) is not str
        or not independently_pinned_registry_revision
    ):
        raise VerificationError("revocation/replay external controls missing")
    # Interfaces do not establish trusted implementations or secure transport.
    # A positive return from caller-supplied objects cannot qualify those
    # independent controls; refuse all here until a separately reviewed B3
    # coordinator implements and authenticates them.
    raise VerificationError("external revocation/replay enforcement not qualified")
